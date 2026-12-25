"""The scam restriction through transform and eligibility, against the throwaway warehouse (skipped without one)."""

import psycopg
import pytest

from job_hunting import db, eligibility, steps
from job_hunting.config import HOME


class RolledBack:
    """The connection with commit turned into nothing: the steps commit, the fixture then rolls everything back."""

    def __init__(self, conn):
        self.conn = conn

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def commit(self):
        pass


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.setitem(steps.FEATURES, "scam_check", True)
    monkeypatch.setitem(steps.FEATURES, "eligibility", True)
    try:
        connection = db.connect()
    except (KeyError, psycopg.OperationalError) as e:
        pytest.skip(f"no warehouse: {e!r}"[:120])
    yield RolledBack(connection)
    connection.rollback()
    connection.close()


def add_posting(conn, key: str, description: str) -> None:
    conn.execute(
        "INSERT INTO raw.job_posting (run_date, last_seen, source, searched_for, title, company, location, job_url, description, payload)"
        " VALUES (current_date, current_date, 'test', %s, 'Data Engineer', %s, %s, %s, %s, '{}')",
        (HOME, f"ZZ {key} Co", HOME, f"https://test.example/{key}", description))


def restriction(conn, key: str):
    return conn.execute("SELECT restriction FROM core.job WHERE job_url = %s", (f"https://test.example/{key}",)).fetchone()


def test_transform_stores_the_scam_restriction_and_eligibility_keeps_it(conn, monkeypatch):
    add_posting(conn, "scam1", "Pay a 500 EGP registration fee to apply")
    steps.transform(conn)
    assert restriction(conn, "scam1")[0].startswith("scam:")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    eligibility.eligibility(conn)
    assert restriction(conn, "scam1")[0].startswith("scam:")


def test_eligibility_flags_a_description_that_came_after_transform_without_calling_claude(conn, monkeypatch):
    add_posting(conn, "late1", "Build pipelines")
    steps.transform(conn)
    assert restriction(conn, "late1")[0] is None
    conn.execute("UPDATE core.job SET description = 'Network marketing, be your own boss' WHERE job_url = %s",
                 ("https://test.example/late1",))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(eligibility.claude, "client", lambda: pytest.fail("Claude was called for a scam job"))
    eligibility.eligibility(conn)
    assert restriction(conn, "late1")[0].startswith("scam:")


def set_restriction(conn, key: str, value) -> None:
    conn.execute("UPDATE core.job SET restriction = %s WHERE job_url = %s", (value, f"https://test.example/{key}"))


def test_a_scam_restriction_that_no_longer_matches_clears_on_the_next_transform(conn):
    add_posting(conn, "stale1", "Build pipelines")
    steps.transform(conn)
    set_restriction(conn, "stale1", "scam: training fees")
    steps.transform(conn)
    assert restriction(conn, "stale1")[0] is None
    steps.transform(conn)  # a rerun is stable
    assert restriction(conn, "stale1")[0] is None


def test_a_scam_restriction_that_still_matches_stays_and_a_rerun_is_stable(conn):
    add_posting(conn, "live1", "Pay a 500 EGP registration fee to apply")
    steps.transform(conn)
    first = restriction(conn, "live1")[0]
    steps.transform(conn)
    assert first.startswith("scam:") and restriction(conn, "live1")[0] == first


def test_a_restriction_that_is_not_a_scam_is_kept(conn):
    add_posting(conn, "other1", "Build pipelines")
    steps.transform(conn)
    set_restriction(conn, "other1", "open to Dubai only")
    steps.transform(conn)
    assert restriction(conn, "other1")[0] == "open to Dubai only"


def test_a_forwarded_post_with_no_place_and_an_unlisted_role_is_in_scope(conn):
    conn.execute(
        "INSERT INTO raw.job_posting (run_date, last_seen, source, searched_for, title, company, location, job_url, description, payload)"
        " VALUES (current_date, current_date, 'forwarded', '', 'Marketing Intern', 'ZZ fwd Co', '', 'https://test.example/fwd1',"
        " 'Hiring a marketing intern', '{}')")
    steps.transform(conn)
    in_scope, role = conn.execute("SELECT in_scope, role_rank FROM core.job WHERE job_url = 'https://test.example/fwd1'").fetchone()
    assert in_scope is True and role > 0


def test_the_published_restriction_hides_a_scam_and_keeps_the_rest(conn):
    from job_hunting import publish
    expression = publish.WIDE_SQL["restriction"].replace("%%", "%")
    rows = conn.execute(f"SELECT {expression} FROM (VALUES ('scam: x'), ('no longer open: y'), (NULL)) AS t(restriction)").fetchall()
    assert [r[0] for r in rows] == [None, "no longer open: y", None]


def test_a_scam_flag_from_a_late_description_survives_the_next_transform(conn, monkeypatch):
    add_posting(conn, "late2", "Build pipelines")
    steps.transform(conn)
    conn.execute("UPDATE core.job SET description = 'Network marketing, be your own boss' WHERE job_url = %s",
                 ("https://test.example/late2",))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(eligibility.claude, "client", lambda: pytest.fail("Claude was called for a scam job"))
    eligibility.eligibility(conn)
    assert restriction(conn, "late2")[0].startswith("scam:")
    steps.transform(conn)
    assert restriction(conn, "late2")[0].startswith("scam:")
