"""One command per task, so a small model (a Haiku session, skill radar-haiku) can run job-hunting without judgment calls.

    python -m job_hunting.radar status | run | wait [MINUTES] | eta | review [LIMIT] | new | tailor JOB_ID
                                 | add SITE FILE.json | apply | inbox

Every command ends with two lines, `RESULT: PASS|FAIL|STOP` and `NEXT: <command>` or `NEXT: tell Omar: <sentence>`, and
exits 0, 1 or 2. Every verdict is a pure function below (tests/test_radar.py); the wrappers only gather facts. Nothing here
writes settings, sends email, applies to a job or calls apply.runner.tick (a tick records an attempt even in dry run, and a
recorded job is never picked again). Rules: docs/run-policy.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from pydantic import BaseModel, ConfigDict, ValidationError

R = ".venv/Scripts/python -m job_hunting.radar"  # the exact command to paste: PowerShell and Git Bash both take it
CONTAINERS = ("job-hunting-warehouse-1", "job-hunting-airflow-db-1", "job-hunting-airflow-1", "job-hunting-tracker-1")
UP = "docker compose up -d"
CAIRO = ZoneInfo("Africa/Cairo")
CODES = {"PASS": 0, "FAIL": 1, "STOP": 2}
# steps of the other DAGs: they run between a collect's steps but are not part of it
OTHER_DAGS = ["track_applications", "check_applications", "publish_applications", "outreach_send", "outreach_replies",
              "email_egypt", "email_abroad"]


@dataclass(frozen=True)
class Verdict:
    result: str  # PASS, FAIL or STOP (a human is needed)
    next: str
    lines: list[str] = field(default_factory=list)


def emit(v: Verdict) -> int:
    for line in v.lines:
        print(line)
    print(f"RESULT: {v.result}")
    print(f"NEXT: {v.next}")
    return CODES[v.result]


def cairo_today(now: datetime) -> date:
    return now.astimezone(CAIRO).date()


def _failed(steps: list[tuple[str, str]]) -> list[str]:
    return sorted(s for s, st in steps if st == "failed")


def _table(steps: list[tuple[str, str]]) -> list[str]:
    return [f"{s}: {st}" for s, st in sorted(steps)]


# ---- verdicts (pure) ----

def status_verdict(containers: list[str], warehouse_ok: bool, steps: list[tuple[str, str]]) -> Verdict:
    missing = [c for c in CONTAINERS if c not in containers]
    if missing:
        return Verdict("FAIL", UP, [f"container down: {c}" for c in missing])
    if not warehouse_ok:
        return Verdict("FAIL", UP, ["warehouse unreachable on 127.0.0.1:5433"])
    lines = _table(steps) or ["no step ran today yet"]
    if failed := _failed(steps):
        return Verdict("FAIL", f"tell Omar: step {', '.join(failed)} failed today; see core.step_run summary", lines)
    if any(st == "running" for _, st in steps):
        return Verdict("PASS", f"{R} wait", lines)
    return Verdict("PASS", f"{R} inbox", lines)


def run_verdict(running: bool, trigger_ok: bool, trigger_out: str, begun: bool = True) -> Verdict:
    if running:
        return Verdict("STOP", f"{R} wait", ["a run is already running: not triggering a second one"])
    if not trigger_ok:
        return Verdict("FAIL", "tell Omar: the DAG trigger failed", [f"trigger output: {trigger_out.strip()[:500]}"])
    if not begun:
        return Verdict("FAIL", "tell Omar: the run was triggered but did not begin in 10 minutes; Airflow is busy or stuck")
    return Verdict("PASS", f"{R} wait", ["DAG job_hunting triggered"])


def wait_verdict(steps: list[tuple[str, str]], timed_out: bool) -> Verdict | None:
    lines = _table(steps)
    if failed := _failed(steps):
        return Verdict("FAIL", f"tell Omar: step {', '.join(failed)} failed in today's run", lines)
    if dict(steps).get("run_report") in ("ok", "warn"):  # warn (review_inbox's unread or overdue mail, a slow board) is not a failure
        return Verdict("PASS", f"{R} inbox", lines)
    if timed_out:
        running = sorted(s for s, st in steps if st == "running") or ["nothing recorded"]
        return Verdict("FAIL", f"tell Omar: the run did not finish in time; still running: {', '.join(running)}", lines)
    return None


def eta_verdict(now: datetime, current: list[tuple], past: list[dict[str, float]]) -> Verdict:
    """When the run going now should end: the steps it has left, timed in each finished run before it (the fastest and the
    slowest of those sums) plus the usual wait before each. current: (step, status, started_at, finished_at); past: step -> seconds, one dict per run."""
    ended = [end for step, _, _, end in current if step == "run_report" and end]
    if ended or not current:
        last = f"; the last one ended {ended[-1].astimezone(CAIRO):%d %b at %H:%M}" if ended else ""
        return Verdict("PASS", f"tell Omar: no run is going{last}")
    done = {step for step, status, _, _ in current if status != "running"}
    spent = {step: (now - start).total_seconds() for step, status, start, _ in current if status == "running"}
    left = sorted(({step for run in past for step in run} | set(spent)) - done)
    failed = _failed([(step, status) for step, status, _, _ in current])
    lines = [f"done: {len(done)} step{'s' * (len(done) != 1)}, failed: {', '.join(failed) or 'none'}", f"left: {', '.join(left)}"]
    if not past:
        return Verdict("PASS", "tell Omar: the run is going, but no finished run is recorded to measure an ETA from", lines)
    # the wait between two steps, as this run has had it so far: Airflow starts them one by one, other DAGs' tasks in between
    worked = sum(((end or now) - start).total_seconds() for _, _, start, end in current)
    wait = max((now - current[0][2]).total_seconds() - worked, 0) / len(current)
    sums = [sum(max(run.get(step, 0) - spent.get(step, 0), 0) for step in left) + wait * len(set(left) - set(spent)) for run in past]
    first, last = (f"{(now + timedelta(seconds=x)).astimezone(CAIRO):%H:%M}" for x in (min(sums), max(sums)))
    return Verdict("PASS", f"tell Omar: the run should end between {first} and {last} (measured at {now.astimezone(CAIRO):%H:%M}"
                           f" from the last {len(past)} runs)", lines)


def new_verdict(rows: list[tuple]) -> Verdict:
    if not rows:
        return Verdict("PASS", "tell Omar: no new open job since the day of the last run")
    lines = [f"{job_id} | score {'-' if score is None else score} | {place} | {company or 'not named'} | {title} | {url}"
             for job_id, score, place, company, title, url in rows]
    return Verdict("PASS", f"tell Omar: {len(rows)} new open job{'s' * (len(rows) != 1)} since the day of the last run; the tracker sheet needs"
                           " the ones it does not have", lines)


def review_verdict(rows: list[tuple]) -> Verdict:
    """The end of the end to end run: PASS either way, Omar reads it when he likes."""
    if not rows:
        return Verdict("PASS", "tell Omar: the run is done; no new graded jobs today", [])
    lines = [f"{job_id} | score {score} | {title} | {company} | cv {cv}" for job_id, score, title, company, cv in rows]
    top = rows[0]
    return Verdict("PASS", f"tell Omar: the run is done; {len(rows)} new graded jobs, top {top[2]} at {top[3]} (score {top[1]});"
                           f" for a draft: {R} tailor {top[0]}", lines)


def tailor_verdict(folder: Path | None, error: str | None) -> Verdict:
    from .tailor import pages_of

    if error or folder is None:
        return Verdict("FAIL", f"tell Omar: tailor failed: {(error or 'no folder')[:300]}", [])
    # tailor.write_drafts: "<name> <Company> <TAG>.pdf" and "<same> Cover Letter.pdf", plus forms.md
    letters = sorted(folder.glob("* Cover Letter.pdf"))
    cvs = sorted(p for p in folder.glob("*.pdf") if p not in letters)
    need = {"the CV PDF": cvs, "the cover letter PDF": letters, "forms.md": [folder / "forms.md"] if (folder / "forms.md").exists() else []}
    if missing := [name for name, found in need.items() if not found]:
        return Verdict("FAIL", f"tell Omar: the draft in {folder} has no {', '.join(missing)}", [])
    if (pages := pages_of(cvs[0].read_bytes())) != 1:
        return Verdict("FAIL", f"tell Omar: the CV in {folder} is {pages} pages, not 1", [])
    return Verdict("PASS", f"tell Omar: the draft is ready in {folder}; he reviews it before any apply", [f"folder: {folder}"])


class Posting(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    job_url: str
    company: str | None = None
    location: str | None = None
    date_posted: str | None = None
    description: str | None = None
    searched_for: str | None = None


def validate_postings(raw: object) -> tuple[list[dict], list[str]]:
    if not isinstance(raw, list):
        return [], ["the file must hold a JSON list of postings"]
    rows, errors = [], []
    for i, item in enumerate(raw):
        try:
            p = Posting.model_validate(item)
        except ValidationError as e:
            errors.append(f"posting {i}: {e.errors()[0]['loc']} {e.errors()[0]['msg']}")
            continue
        if not p.title.strip() or not p.job_url.startswith(("http://", "https://")):
            errors.append(f"posting {i}: title must be non-empty and job_url a http(s) link")
            continue
        rows.append(p.model_dump(exclude_none=True))
    return rows, errors


def apply_verdict(enabled: bool, picked: list, waiting: list[tuple[int, str]]) -> Verdict:
    lines = [f"would pick: {p}" for p in picked] + [f"waiting question (job {j}): {q}" for j, q in waiting]
    if waiting:
        n = len(waiting)
        return Verdict("STOP", f"tell Omar: {n} question{'s' if n != 1 else ''} wait for his answer in output/applications/apply-answers.yaml", lines)
    if not enabled:
        return Verdict("STOP", f"tell Omar: apply.enabled is false; {len(picked)} jobs would be picked under the guardrails", lines)
    if not picked:
        return Verdict("STOP", "tell Omar: no job passes the apply guardrails right now", lines)
    return Verdict("PASS", "tell Omar: the apply queue is ready; live applying runs only under the guardrails", lines)


def inbox_verdict(rows: list[tuple], today: date, report: Path | None) -> Verdict:
    """rows: (received, sender, action, urgency, due) of open emails review_inbox flagged; overdue ones first."""
    rows = sorted(rows, key=lambda r: (not (r[4] and r[4] < today),))  # stable: keeps the query's order within each group
    lines = [f"report: {report}"] if report else []
    lines += [f"{'OVERDUE' if due and due < today else (urgency or '-')} | {action} | due {due or 'no date'} | {sender}, {received}"
              for received, sender, action, urgency, due in rows]
    overdue = [r for r in rows if r[4] and r[4] < today]
    if not overdue:  # open items are listed and the run goes on; only an overdue one stops it
        return Verdict("PASS", f"{R} review", lines)
    return Verdict("STOP", f"tell Omar: {len(overdue)} overdue in the inbox ({len(rows)} open); first: {overdue[0][2]}", lines)


# ---- facts (I/O) ----

def _today_steps(conn, day: date) -> list[tuple[str, str]]:
    conn.execute("SET statement_timeout = '10s'")
    return conn.execute("SELECT DISTINCT ON (step) step, status FROM core.step_run"
                        " WHERE (started_at AT TIME ZONE 'Africa/Cairo')::date = %s ORDER BY step, started_at DESC", (day,)).fetchall()


def _run_steps(conn, day: date) -> list[tuple[str, str]]:
    """The steps of the day's latest run: an earlier run of the day is over, and its run_report must not end this one's wait."""
    conn.execute("SET statement_timeout = '10s'")
    return conn.execute("SELECT DISTINCT ON (step) step, status FROM core.step_run WHERE (started_at AT TIME ZONE 'Africa/Cairo')::date = %s"
                        " AND started_at >= (SELECT max(started_at) FROM core.step_run WHERE step = 'schema')"
                        " ORDER BY step, started_at DESC", (day,)).fetchall()


def _begun(now: datetime) -> bool:
    with _connect() as conn:
        return conn.execute("SELECT EXISTS (SELECT 1 FROM core.step_run WHERE step = 'schema' AND started_at >= %s)", (now,)).fetchone()[0]


def wait_begun(now: datetime, seconds: int = 600) -> bool:
    """True once a run has begun since now: until then `wait` would still see the run before it."""
    deadline = time.monotonic() + seconds
    while not _begun(now):
        if time.monotonic() >= deadline:
            return False
        time.sleep(5)
    return True


def _docker(*args: str, timeout: int = 60) -> tuple[bool, str]:
    try:
        p = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, repr(e)
    return p.returncode == 0, p.stdout + p.stderr


def _connect():
    from . import config  # noqa: F401  (loads .env: the warehouse password; a Haiku shell has no environment of its own)
    from .db import connect
    return connect()


def status(now: datetime) -> Verdict:
    ok, out = _docker("ps", "--filter", "name=job-hunting", "--format", "{{.Names}}")
    containers = out.split() if ok else []
    try:
        with _connect() as conn:
            steps = _today_steps(conn, cairo_today(now))
        return status_verdict(containers, True, steps)
    except (psycopg.OperationalError, KeyError):
        return status_verdict(containers, False, [])


def run(now: datetime) -> Verdict:
    pre = status(now)
    if pre.result == "FAIL" and pre.next == UP:
        return pre
    with _connect() as conn:
        conn.execute("SET statement_timeout = '10s'")
        running = conn.execute("SELECT EXISTS (SELECT 1 FROM core.step_run WHERE status = 'running' AND started_at > now() - interval '3 hours')").fetchone()[0]
    if running:
        return run_verdict(True, False, "")
    ok, out = _docker("exec", "job-hunting-airflow-1", "airflow", "dags", "trigger", "job_hunting")
    return run_verdict(False, ok, out, begun=ok and wait_begun(now))


def wait(now: datetime, minutes: int = 90) -> Verdict:
    deadline = time.monotonic() + minutes * 60
    while True:
        with _connect() as conn:
            steps = _run_steps(conn, cairo_today(now))
        if (v := wait_verdict(steps, time.monotonic() >= deadline)) is not None:
            return v
        time.sleep(60)


def eta_rows(conn, runs: int = 3) -> tuple[list[tuple], list[dict[str, float]]]:
    """(the latest run's steps, the finished runs before it as step -> seconds). A run goes from its schema step to the next
    one's; a step tried again counts once, with its last try (a rerun hours later is not time the run needs)."""
    rows = conn.execute("SELECT step, status, started_at, finished_at FROM core.step_run WHERE step <> ALL(%s)"
                        " AND started_at >= coalesce((SELECT min(started_at) FROM (SELECT started_at FROM core.step_run WHERE step = 'schema'"
                        " ORDER BY started_at DESC LIMIT 12) s), now()) ORDER BY started_at, step", (OTHER_DAGS,)).fetchall()
    windows: list[list[tuple]] = []
    for row in rows:
        if row[0] == "schema" or not windows:
            windows.append([])
        windows[-1].append(row)
    past = []
    for window in windows[:-1][::-1]:
        if len(past) == runs or not any(step == "run_report" and end for step, _, _, end in window):
            continue
        past.append({step: (end - start).total_seconds() for step, _, start, end in window if end})
    return (windows[-1] if windows else []), past


def new_rows(conn) -> list[tuple]:
    """The open jobs first seen since the day the latest run began (first_seen is a date), best score first."""
    return conn.execute("SELECT job_id, score, place, company, title, job_url FROM mart.job_status WHERE status = 'new'"
                        " AND restriction IS NULL AND first_seen >= (SELECT max(started_at)::date FROM core.step_run WHERE step = 'schema')"
                        " ORDER BY score DESC NULLS LAST, job_id").fetchall()


def review_rows(conn, day: date, limit: int) -> list[tuple]:
    return conn.execute(
        "SELECT g.job_id, g.score, j.title, j.company, g.cv FROM core.claude_grade g JOIN core.job j USING (job_id)"
        " WHERE (g.graded_at AT TIME ZONE 'Africa/Cairo')::date = %s"
        " AND NOT EXISTS (SELECT 1 FROM core.application a WHERE a.job_id = g.job_id AND a.status <> 'new')"
        " ORDER BY g.score DESC, g.job_id LIMIT %s", (day, limit)).fetchall()


def tailor(job_id: int) -> Verdict:
    from .config import OUTPUT

    code = ("from job_hunting.db import connect; from job_hunting.tailor import tailor_job; "
            f"c = connect(); print(tailor_job(c, {int(job_id)}))")
    ok, out = _docker("exec", "-w", "/opt/job-hunting", "job-hunting-airflow-1", "/opt/job-hunting-venv/bin/python", "-c", code, timeout=600)
    if not ok:
        return tailor_verdict(None, out.strip().splitlines()[-1] if out.strip() else "no output")
    printed = Path(out.strip().splitlines()[-1].replace("\\", "/"))
    parts = printed.parts
    rel = Path(*parts[parts.index("applications"):]) if "applications" in parts else Path(printed.name)
    return tailor_verdict(OUTPUT / rel, None)


def add_verdict(conn, site: str, raw: object, post=None) -> Verdict:
    from . import manual_jobs, steps

    rows, errors = validate_postings(raw)
    if errors or not rows:
        return Verdict("FAIL", "fix the JSON file and run add again", errors or ["no postings in the file"])
    stored, dropped = manual_jobs.add(conn, site, rows)
    for step in (steps.transform, steps.match_skills) if post is None else post:
        step(conn)
    return Verdict("PASS", f"{R} review", [f"postings: {stored}, dropped: {dropped}"])


def apply_preview(conn, now: datetime, cfg: dict) -> Verdict:
    from .apply import queue

    picked = queue.pick(conn, now, {**cfg, "enabled": True})  # SELECTs only
    waiting = conn.execute("SELECT job_id, question FROM core.apply_question WHERE answer IS NULL ORDER BY id").fetchall()
    return apply_verdict(bool(cfg["enabled"]), [f"{j.job_id} {j.company} ({j.board}, score {j.score})" for j in picked], waiting)


def inbox_rows(conn) -> list[tuple]:
    """Read-only: the open emails step review_inbox flagged in the last 14 days, the same rows as its report."""
    return conn.execute("SELECT received_at::date, sender, action, urgency, due FROM core.mail WHERE action IS NOT NULL AND NOT done"
                        " AND topic = 'job' AND received_at >= now() - interval '14 days'"
                        " ORDER BY due NULLS LAST, received_at DESC, mailbox, message_id").fetchall()


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # the Windows console is cp1252: an Arabic or emoji subject must not crash the output
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    now = datetime.now(timezone.utc)
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    try:
        if cmd == "status":
            return emit(status(now))
        if cmd == "run":
            return emit(run(now))
        if cmd == "wait":
            return emit(wait(now, int(args[0]) if args else 90))
        if cmd == "eta":
            with _connect() as conn:
                return emit(eta_verdict(now, *eta_rows(conn)))
        if cmd == "new":
            with _connect() as conn:
                return emit(new_verdict(new_rows(conn)))
        if cmd == "review":
            with _connect() as conn:
                return emit(review_verdict(review_rows(conn, cairo_today(now), int(args[0]) if args else 10)))
        if cmd == "tailor" and len(args) == 1:
            return emit(tailor(int(args[0])))
        if cmd == "add" and len(args) == 2:
            with _connect() as conn:
                return emit(add_verdict(conn, args[0], json.loads(Path(args[1]).read_text(encoding="utf-8"))))
        if cmd == "apply":
            from .config import SETTINGS
            with _connect() as conn:
                v = apply_preview(conn, now, SETTINGS["apply"])
                conn.rollback()  # a preview leaves nothing behind
                return emit(v)
        if cmd == "inbox":
            from .config import OUTPUT
            report = OUTPUT / "reviews" / f"inbox-{cairo_today(now)}.md"
            with _connect() as conn:
                return emit(inbox_verdict(inbox_rows(conn), cairo_today(now), report if report.exists() else None))
    except (psycopg.OperationalError, KeyError) as e:
        return emit(Verdict("FAIL", f"{R} status", [f"error: {e!r}"[:300]]))
    except (ValueError, OSError) as e:
        return emit(Verdict("FAIL", "check the command and its arguments", [f"error: {e!r}"[:300]]))
    return emit(Verdict("FAIL", f"{R} status", [__doc__.strip().splitlines()[2].strip()]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
