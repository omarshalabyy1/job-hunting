"""find_contacts: the address a posting names and the person who posted it, added to data/contacts.csv. Without the
network or the warehouse; every name here is made up."""

import csv
from pathlib import Path

import pytest

from job_hunting import contacts, outreach, outreach_send

JOBS = [("Data Engineer", "Acme, Ltd.", "Cairo", "https://acme.example/jobs/1", "jobs@acme.test"),
        ("BI Developer", "Globex", "Remote", "https://globex.example/jobs/2", "privacy@globex.test"),
        ("Data Analyst", "Initech", "Remote", "https://initech.example/jobs/3", None)]
POSTERS = [("data engineer", "ACME Ltd", "Mona Sample", "https://linkedin.example/in/mona")]


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_rows_are_the_posting_address_and_the_poster():
    rows = contacts.found(JOBS, POSTERS)
    assert [(r["company"], r["side"], r.get("email"), r.get("name")) for r in rows] == [
        ("Acme, Ltd.", "Email", "jobs@acme.test", None), ("Acme, Ltd.", "Recruiting", None, "Mona Sample")]


def test_no_found_row_is_one_the_outreach_sender_writes_to(tmp_path, monkeypatch):
    monkeypatch.setattr(outreach, "CONTACTS", tmp_path / "contacts.csv")
    contacts.add(tmp_path / "contacts.csv", contacts.found(JOBS, POSTERS))
    assert outreach.contacts() == {}
    assert not any(outreach_send.verified(r) for r in read(tmp_path / "contacts.csv"))


def test_add_keeps_the_file_and_adds_each_address_and_person_once(tmp_path):
    path = tmp_path / "contacts.csv"
    mine = "company,side,name,title,location,linkedin,email,why\nInitech,Hiring,Sam Sample,Lead,Cairo,,,by hand"  # no newline at the end
    path.write_text(mine, encoding="utf-8")
    rows = contacts.found(JOBS, POSTERS)
    assert contacts.add(path, rows) == 2
    once = path.read_bytes()
    assert path.read_text(encoding="utf-8").startswith(mine + "\n")
    assert [r["name"] for r in read(path)] == ["Sam Sample", "", "Mona Sample"]
    assert contacts.add(path, rows) == 0
    assert path.read_bytes() == once


def test_add_makes_the_file_with_its_header(tmp_path):
    path = tmp_path / "data" / "contacts.csv"
    assert contacts.add(path, contacts.found(JOBS, [])) == 1
    assert list(read(path)[0]) == contacts.COLUMNS


class Answer:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise contacts.requests.HTTPError(str(self.status_code))


def hunter_says(email):
    return Answer(200, {"data": {"email": email, "score": 90, "verification": {"status": "valid"}}})


def enrow_says(email):
    """The shape a real call returned on 2026-12-24: a miss has no email, and records is a count."""
    data = {"info": {"fullname": "Mona Sample"}, "qualification": "valid" if email else "invalid"}
    if email:
        data["email"] = email
    item = {"provider": "enrow", "capability": "people/email-find", "data": data, "records": 1 if email else 0}
    return Answer(200, {"success": True, "data": {"alexandria": [item]}})


def account(left):
    return Answer(200, {"data": {"requests": {"searches": {"remaining": left}}}})


def finders(monkeypatch, hunter, enrow, left=None):
    """Each a {key: Answer}; returns the lookups made. left: the credits each Hunter key has (50 unless given)."""
    calls = []
    monkeypatch.setenv("HUNTER_API_KEYS", ",".join(hunter))
    monkeypatch.setenv("FIRECRAWL_API_KEYS", ",".join(enrow))

    def get(url, headers, **kwargs):
        if url.endswith("/account"):
            return account((left or {}).get(headers["X-API-KEY"], 50))
        calls.append(headers["X-API-KEY"])
        return hunter[headers["X-API-KEY"]]

    def post(url, headers, **kwargs):
        key = headers["Authorization"].split()[1]
        calls.append(key)
        return enrow[key]

    monkeypatch.setattr(contacts.requests, "get", get)
    monkeypatch.setattr(contacts.requests, "post", post)
    return calls


def test_a_used_up_key_hands_over_to_the_next_and_a_miss_to_the_next_finder(monkeypatch):
    calls = finders(monkeypatch, {"h1": Answer(429), "h2": hunter_says(None)}, {"f1": enrow_says("mona@acme.test")})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) == ("mona@acme.test", "Enrow (valid)")
    assert calls == ["h1", "h2", "f1"]


def test_no_key_left_is_not_an_answer(monkeypatch):
    finders(monkeypatch, {"h1": Answer(429)}, {"f1": Answer(402)})
    pool = contacts.usable()
    assert contacts.look_up("Mona Sample", "Acme", pool) is None
    assert not any(pool.values())


def test_each_poster_is_looked_up_once_and_stays_out_of_the_sender(tmp_path, monkeypatch):
    path = tmp_path / "contacts.csv"
    contacts.add(path, contacts.found(JOBS, POSTERS))
    calls = finders(monkeypatch, {"h1": hunter_says("mona@acme.test")}, {})
    assert contacts.fill(path) == (1, 1)
    row = read(path)[1]
    assert row["email"] == "mona@acme.test" and "Looked up: Hunter (valid, score 90)." in row["why"]
    assert contacts.fill(path) == (0, 0) and calls == ["h1"]
    monkeypatch.setattr(outreach, "CONTACTS", path)
    assert outreach.contacts() == {} and not outreach_send.verified(row)


def test_without_a_key_nothing_is_asked_or_written(tmp_path, monkeypatch):
    path = tmp_path / "contacts.csv"
    contacts.add(path, contacts.found(JOBS, POSTERS))
    before = path.read_bytes()
    calls = finders(monkeypatch, {}, {})
    assert contacts.fill(path) == (0, 0) and calls == [] and path.read_bytes() == before


def test_a_miss_everywhere_is_noted_and_a_broken_reply_is_asked_again(monkeypatch):
    finders(monkeypatch, {}, {"f1": enrow_says(None)})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) == ("", "none found by Enrow")
    finders(monkeypatch, {"h1": Answer(500)}, {"f1": Answer(200, {"data": None})})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) is None


def test_the_hunter_key_with_the_most_left_goes_first_and_a_spent_one_is_not_used(monkeypatch):
    finders(monkeypatch, {"h1": None, "h2": None, "h3": None}, {}, left={"h1": 0, "h2": 10, "h3": 40})
    assert contacts.usable()["HUNTER_API_KEYS"] == ["h3", "h2"]


def test_a_person_who_asked_hunter_to_stop_is_asked_nowhere_else(monkeypatch):
    calls = finders(monkeypatch, {"h1": Answer(451)}, {"f1": enrow_says("mona@acme.test")})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) == ("", "Hunter: this person asked not to be looked up")
    assert calls == ["h1"]


def test_an_enrow_miss_is_not_final_while_hunter_has_not_answered(monkeypatch):
    finders(monkeypatch, {"h1": None}, {"f1": enrow_says(None)}, left={"h1": 0})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) is None


def test_only_a_name_hunter_cannot_search_is_a_miss_among_its_400s(monkeypatch):
    finders(monkeypatch, {"h1": Answer(400, {"errors": [{"id": "invalid_full_name"}]})}, {})
    assert contacts.look_up("M", "Acme", contacts.usable()) == ("", "none found by Hunter")
    finders(monkeypatch, {"h1": Answer(400, {"errors": [{"id": "wrong_params"}]})}, {})
    assert contacts.look_up("Mona Sample", "Acme", contacts.usable()) is None


def test_an_answer_is_kept_when_the_run_is_stopped_on_the_next_person(tmp_path, monkeypatch):
    path = tmp_path / "contacts.csv"
    contacts.add(path, contacts.found(JOBS, POSTERS))
    contacts.add(path, [{"company": "Globex", "side": "Recruiting", "name": "Omar Sample", "why": "Posted the job. x"}])
    finders(monkeypatch, {"h1": hunter_says(None)}, {})
    answers = iter([("mona@acme.test", "Hunter")])

    def look_up(*args):
        if answer := next(answers, None):
            return answer
        raise KeyboardInterrupt  # Airflow's task timeout ends the run in the middle

    monkeypatch.setattr(contacts, "look_up", look_up)
    with pytest.raises(KeyboardInterrupt):
        contacts.fill(path)
    assert [r["email"] for r in read(path) if r["name"] == "Mona Sample"] == ["mona@acme.test"]


def test_the_daily_run_looks_for_contacts_after_grading():
    from job_hunting import steps
    from job_hunting.__main__ import STEPS

    dag = (Path(__file__).resolve().parent.parent / "dags" / "job_hunting.py").read_text(encoding="utf-8")
    assert 'ranked >> step("find_contacts", trigger_rule="all_done"' in dag
    assert "find_contacts" in STEPS and steps.find_contacts is contacts.find_contacts
