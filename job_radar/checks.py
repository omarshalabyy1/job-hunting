"""A check after a task: when a step has ended, plain SQL asks whether its result is believable, and each problem is printed as a
'WARNING check <step>: ...' line, so runlog records the step as warn and run_report puts it in the alert. A check never fails the
step and never writes: one that cannot run says so in its own warning.

    CHECKS = {step name: function(conn) -> list of problems}     (tests/test_checks.py)
"""
from __future__ import annotations

from .applications import accounts, cairo_today


def mailboxes_current(conn) -> list[str]:
    """collect_inbox: every mailbox in MAILBOXES has stored mail from the last 14 days; one with none is a dead app password
    or a mailbox the step skipped (its summary line keeps only the last mailbox, so this is the only place that notices)."""
    got = {mailbox for (mailbox,) in conn.execute(
        "SELECT DISTINCT mailbox FROM core.mail WHERE received_at > now() - interval '14 days'").fetchall()}
    return [f"{m}: no mail stored from the last 14 days (is its app password still valid?)" for m in sorted(set(accounts()) - got)]


def overdue_tasks(conn) -> list[str]:
    """review_inbox: a task, interview or offer from your mail whose due day is today or past and that is not marked done."""
    rows = conn.execute(
        "SELECT action, due FROM core.mail WHERE topic = 'job' AND NOT done AND action IS NOT NULL AND due IS NOT NULL"
        " AND due <= %s AND received_at >= now() - interval '30 days' ORDER BY due, message_id LIMIT 10", (cairo_today(),)).fetchall()
    return [f"{action[:110]} (due {due:%d %b})" for action, due in rows]


def jobs_today(conn) -> list[str]:
    """transform: the jobs table holds jobs, and today's collect added some."""
    total, new = conn.execute("SELECT count(*), count(*) FILTER (WHERE first_seen >= %s) FROM core.job", (cairo_today(),)).fetchone()
    if total == 0:
        return ["core.job is empty after transform"]
    return [] if new else ["no new job today: every extract found nothing new, or transform dropped them all"]


CHECKS = {"collect_inbox": mailboxes_current, "review_inbox": overdue_tasks, "transform": jobs_today}


def verify(conn, name: str) -> None:
    check = CHECKS.get(name)
    if check is None:
        return
    try:
        problems = check(conn)
    except Exception as e:  # a check is never the reason a step fails
        print(f"WARNING check {name}: could not run ({type(e).__name__}: {e})"[:300])
        try:
            conn.rollback()  # a failed query leaves the step's connection aborted
        except Exception:
            pass
        return
    for problem in problems:
        print(f"WARNING check {name}: {problem}"[:300])
