r"""Sources that a rate limit stops: no false "board changed" alarm, a 429 keeps what was found, and the catch-up window reaches
Workable. No network, no warehouse. Run: .venv\Scripts\python -m pytest tests/test_source_holds.py"""
import threading
from datetime import date

import pytest

from job_hunting import steps
from job_hunting.sources import base, boards


class Json:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_jooble_keeps_what_it_found_before_a_429_and_says_it_was_held(monkeypatch, capsys):
    monkeypatch.setenv("JOOBLE_API_KEY", "k")
    monkeypatch.setattr(boards, "KEYWORDS", ["data engineer", "bi developer", "data analyst"])
    monkeypatch.setattr(boards, "PLACES", [("Egypt", "Egypt", "")])
    monkeypatch.setattr(boards, "time_left", lambda budget: 1000)
    base.HELD_NOW.clear()
    lock, calls = threading.Lock(), []

    def fetch(method, url, **kw):
        with lock:
            calls.append(kw["json"]["keywords"])
            first = len(calls) == 1
        if first:
            return Json({"jobs": [{"title": "Data Engineer", "company": "Acme", "location": "Cairo", "link": "https://j/1",
                                   "updated": str(date.today()), "snippet": "x"}]})
        raise base.Held("jooble.org answered 429: held for 10.6 hours")
    monkeypatch.setattr(boards, "fetch", fetch)
    rows = boards.jooble()
    assert [r["job_url"] for r in rows] == ["https://j/1"]
    assert "WARNING jooble: jooble.org answered 429" in capsys.readouterr().out and "jooble" in base.HELD_NOW


@pytest.mark.parametrize("hours_old, day_range", [(24, 1), (168, 7)])
def test_workable_searches_the_window_of_the_run(monkeypatch, hours_old, day_range):
    seen = []
    monkeypatch.setattr(boards, "HOURS_OLD", hours_old)
    monkeypatch.setattr(boards, "waiting", lambda host: 0)
    monkeypatch.setattr(boards, "hold", lambda host, seconds: None)
    monkeypatch.setattr(boards, "KEYWORDS", ["data engineer"])
    monkeypatch.setattr(boards, "PLACES", [("Egypt", "Cairo", "")])
    monkeypatch.setattr(boards, "get", lambda url, **kw: seen.append(kw["day_range"]) or Json({"jobs": []}))
    boards.workable_jobs()
    assert seen == [day_range]


def test_a_held_workable_is_remembered_so_it_is_not_called_silent(monkeypatch):
    base.HELD_NOW.clear()
    monkeypatch.setattr(boards, "waiting", lambda host: 3600)
    assert boards.workable_jobs() == [] and "workable" in base.HELD_NOW


class Conn:
    def execute(self, sql, params=None):
        return type("R", (), {"fetchone": lambda s: (5, 0)})()

    def commit(self):
        pass


def test_no_changed_board_warning_for_a_board_a_hold_skipped():
    base.HELD_NOW.clear()
    assert "0 postings today" in steps.drop_warning(Conn(), "remotive", 0, 0, judged=False)
    base.HELD_NOW.add("remotive")
    assert steps.drop_warning(Conn(), "remotive", 0, 0, judged=False) is None
    base.HELD_NOW.clear()
