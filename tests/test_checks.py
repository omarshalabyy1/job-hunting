r"""The checks after each task (job_hunting/checks.py), with a fake connection: no warehouse. Run on the laptop:

    .venv\Scripts\python -m pytest tests/test_checks.py
"""
from contextlib import nullcontext
from datetime import date

import pytest

from job_hunting import checks, runlog


class Conn:
    """Answers each query by a word in its SQL; counts rollbacks."""
    def __init__(self, **answers):
        self.answers, self.rolled_back = answers, 0

    def execute(self, sql, params=None):
        for word, rows in self.answers.items():
            if word in sql:
                if isinstance(rows, Exception):
                    raise rows
                return Result(rows)
        raise AssertionError(f"unexpected query: {sql}")

    def rollback(self):
        self.rolled_back += 1


class Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


def test_a_mailbox_with_no_recent_mail_is_a_warning(monkeypatch):
    monkeypatch.setattr(checks, "accounts", lambda: {"a@gmail.com": "x", "b@gmail.com": "x"})
    assert checks.mailboxes_current(Conn(**{"DISTINCT mailbox": [("a@gmail.com",)]})) == [
        "b@gmail.com: no mail stored from the last 14 days (is its app password still valid?)"]
    assert checks.mailboxes_current(Conn(**{"DISTINCT mailbox": [("a@gmail.com",), ("b@gmail.com",)]})) == []


def test_overdue_tasks_are_listed_with_their_due_day():
    rows = [("Do: IBM Coding Assessment", date(2026, 11, 21)), ("Henkel technical test", date(2026, 11, 22))]
    assert checks.overdue_tasks(Conn(**{"core.mail": rows})) == ["Do: IBM Coding Assessment (due 21 Nov)", "Henkel technical test (due 22 Nov)"]
    assert checks.overdue_tasks(Conn(**{"core.mail": []})) == []


@pytest.mark.parametrize("row, problems", [
    ((0, 0), ["core.job is empty after transform"]),
    ((120, 0), ["no new job today: every extract found nothing new, or transform dropped them all"]),
    ((120, 9), []),
])
def test_transform_must_leave_jobs_and_today_must_add_some(row, problems):
    assert checks.jobs_today(Conn(**{"core.job": [row]})) == problems


def test_a_problem_prints_a_warning_line(capsys):
    checks.CHECKS["demo"] = lambda conn: ["first", "second"]
    try:
        checks.verify(None, "demo")
    finally:
        del checks.CHECKS["demo"]
    assert capsys.readouterr().out.splitlines() == ["WARNING check demo: first", "WARNING check demo: second"]


def test_a_step_without_a_check_prints_nothing(capsys):
    checks.verify(None, "no_such_step")
    assert capsys.readouterr().out == ""


def test_a_check_that_breaks_warns_rolls_back_and_never_raises(capsys):
    conn = Conn(**{"core.job": RuntimeError("relation does not exist")})
    checks.verify(conn, "transform")
    assert "WARNING check transform: could not run (RuntimeError: relation does not exist)" in capsys.readouterr().out
    assert conn.rolled_back == 1


def test_every_registered_check_names_a_real_step():
    from job_hunting.__main__ import STEPS
    assert set(checks.CHECKS) <= set(STEPS)


def test_run_records_the_step_as_warn_when_its_check_found_a_problem(monkeypatch):
    saved = []
    monkeypatch.setattr(runlog, "save", saved.append)
    monkeypatch.setattr(runlog, "connect", lambda: nullcontext())
    monkeypatch.setattr(runlog, "close_stale", lambda log, step: [])
    monkeypatch.setitem(checks.CHECKS, "transform", lambda conn: ["no new job today"])
    runlog.run(None, "transform", lambda conn: print("transform: 12 jobs"))
    row = [r for r in saved if r["finished_at"]][-1]
    assert row["status"] == "warn" and "WARNING check transform: no new job today" in row["summary"]


def test_run_stays_ok_when_the_check_finds_nothing(monkeypatch):
    saved = []
    monkeypatch.setattr(runlog, "save", saved.append)
    monkeypatch.setattr(runlog, "connect", lambda: nullcontext())
    monkeypatch.setattr(runlog, "close_stale", lambda log, step: [])
    monkeypatch.setitem(checks.CHECKS, "transform", lambda conn: [])
    runlog.run(None, "transform", lambda conn: print("transform: 12 jobs"))
    assert [r for r in saved if r["finished_at"]][-1]["status"] == "ok"
