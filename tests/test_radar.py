"""job_hunting/radar.py: one command per task for a Haiku session; every verdict decided here, in code."""
from datetime import date, datetime, timedelta, timezone

from pypdf import PdfWriter

from job_hunting import radar
from test_apply_queue import CFG, NOW, conn, job  # noqa: F401  (conn is the warehouse fixture)
from test_steps import RolledBack  # steps.load commits: RolledBack turns that into nothing, the fixture rolls back

UP = ["job-hunting-warehouse-1", "job-hunting-airflow-db-1", "job-hunting-airflow-1", "job-hunting-tracker-1"]
R = radar.R


def test_emit_exit_codes(capsys):
    assert radar.emit(radar.Verdict("PASS", f"{R} review", ["a"])) == 0
    assert capsys.readouterr().out.splitlines()[-2:] == ["RESULT: PASS", f"NEXT: {R} review"]
    assert radar.emit(radar.Verdict("FAIL", "x", [])) == 1
    assert radar.emit(radar.Verdict("STOP", "x", [])) == 2


def test_cairo_today():
    assert radar.cairo_today(datetime(2026, 11, 22, 23, 30, tzinfo=timezone.utc)) == date(2026, 11, 23)


def test_status_pass():
    v = radar.status_verdict(UP, True, [("extract_boards", "ok"), ("grade_claude", "warn")])
    assert (v.result, v.next) == ("PASS", f"{R} inbox")


def test_status_missing_container():
    v = radar.status_verdict(UP[:3], True, [])
    assert (v.result, v.next) == ("FAIL", "docker compose up -d")
    assert any("job-hunting-tracker-1" in line for line in v.lines)


def test_status_warehouse_down():
    assert (radar.status_verdict(UP, False, []).result, radar.status_verdict(UP, False, []).next) == ("FAIL", "docker compose up -d")


def test_status_failed_step():
    v = radar.status_verdict(UP, True, [("grade_claude", "failed"), ("transform", "ok")])
    assert v.result == "FAIL" and v.next.startswith("tell Omar:") and "grade_claude" in v.next


def test_run_refuses_when_running():
    assert (radar.run_verdict(True, False, "").result, radar.run_verdict(True, False, "").next) == ("STOP", f"{R} wait")


def test_run_pass():
    assert (radar.run_verdict(False, True, "Created").result, radar.run_verdict(False, True, "Created").next) == ("PASS", f"{R} wait")


def test_run_trigger_failed():
    v = radar.run_verdict(False, False, "boom")
    assert v.result == "FAIL" and "boom" in v.lines[-1]


def test_wait_done():
    v = radar.wait_verdict([("run_report", "ok"), ("transform", "warn")], False)
    assert (v.result, v.next) == ("PASS", f"{R} inbox")


def test_wait_review_inbox_warn_is_not_a_failure():
    v = radar.wait_verdict([("review_inbox", "warn"), ("run_report", "ok")], False)
    assert (v.result, v.next) == ("PASS", f"{R} inbox") and "review_inbox: warn" in v.lines


def test_wait_failed_step():
    v = radar.wait_verdict([("run_report", "ok"), ("tailor", "failed")], False)
    assert v.result == "FAIL" and "tailor" in v.next


def test_wait_still_running():
    assert radar.wait_verdict([("transform", "running")], False) is None


def test_wait_verdict_timeout():
    v = radar.wait_verdict([("grade_claude", "running")], True)
    assert v.result == "FAIL" and "grade_claude" in v.next


def test_review_order(conn):
    a, b, c = job(conn, "zr-a", score=8), job(conn, "zr-b", score=9), job(conn, "zr-c", score=9)
    rows = [r for r in radar.review_rows(conn, radar.cairo_today(datetime.now(timezone.utc)), 50) if r[0] in (a, b, c)]
    assert [r[0] for r in rows] == [b, c, a]


def test_review_empty_ends_the_run():
    v = radar.review_verdict([])
    assert v.result == "PASS" and v.next.startswith("tell Omar:") and "no new graded jobs" in v.next


def test_review_names_top_job_and_ends_the_run():
    v = radar.review_verdict([(7, 9, "Data Engineer", "Acme", "cv"), (3, 8, "BI", "B", "cv")])
    assert v.result == "PASS" and v.next.startswith("tell Omar:") and "2 new graded jobs" in v.next and "tailor 7" in v.next


def pdf(path, pages):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(100, 100)
    with open(path, "wb") as f:
        w.write(f)


def draft(tmp_path, pages=1, letter=True, forms=True):
    pdf(tmp_path / "Omar Shalaby Acme DE.pdf", pages)
    if letter:
        (tmp_path / "Omar Shalaby Acme DE Cover Letter.pdf").write_bytes(b"%PDF")
    if forms:
        (tmp_path / "forms.md").write_text("x")
    return tmp_path


def test_tailor_ok(tmp_path):
    assert radar.tailor_verdict(draft(tmp_path), None).result == "PASS"


def test_tailor_missing_file(tmp_path):
    v = radar.tailor_verdict(draft(tmp_path, forms=False), None)
    assert v.result == "FAIL" and "forms.md" in v.next


def test_tailor_two_pages(tmp_path):
    assert radar.tailor_verdict(draft(tmp_path, pages=2), None).result == "FAIL"


def test_tailor_error():
    v = radar.tailor_verdict(None, "no draft")
    assert v.result == "FAIL" and "no draft" in v.next


GOOD = {"title": "Data Engineer", "job_url": "https://zz.test/1", "company": "Acme"}


def test_validate_postings():
    rows, errors = radar.validate_postings([GOOD, {"title": "x"}, {**GOOD, "salary": 1}])
    assert rows == [GOOD] and len(errors) == 2 and errors[0].startswith("posting 1:") and errors[1].startswith("posting 2:")


def test_add_not_a_list(conn):
    assert radar.add_verdict(RolledBack(conn), "zzradar", {"title": "x"}, post=()).result == "FAIL"


def count(conn):
    return conn.execute("SELECT count(*) FROM raw.job_posting WHERE source = 'manual:zzradar'").fetchone()[0]


def test_add_rejects_bad_posting_stores_nothing(conn):
    v = radar.add_verdict(RolledBack(conn), "zzradar", [GOOD, {"title": "no link"}], post=())
    assert v.result == "FAIL" and "posting 1" in " ".join(v.lines) and count(conn) == 0


def test_add_valid(conn):
    v = radar.add_verdict(RolledBack(conn), "zzradar", [GOOD], post=())
    assert (v.result, v.next) == ("PASS", f"{R} review") and count(conn) == 1


def counts(conn):
    return conn.execute("SELECT (SELECT count(*) FROM core.apply_attempt), (SELECT count(*) FROM core.apply_question)").fetchone()


def test_apply_preview_writes_nothing(conn):
    job(conn, "zr-apply")
    before = counts(conn)
    radar.apply_preview(conn, NOW, {**CFG, "enabled": False})
    assert counts(conn) == before


def test_apply_waiting_questions():
    v = radar.apply_verdict(True, [1], [(5, "Salary?")])
    assert v.result == "STOP" and "1 question" in v.next


def test_apply_switch_off():
    v = radar.apply_verdict(False, [1, 2], [])
    assert v.result == "STOP" and "apply.enabled" in v.next and "2 jobs" in v.next


def test_apply_on_no_questions():
    assert radar.apply_verdict(True, [1], []).result == "PASS"


def test_status_run_in_progress_waits():
    v = radar.status_verdict(UP, True, [("extract_bayt", "running"), ("schema", "ok")])
    assert (v.result, v.next) == ("PASS", f"{R} wait")


def test_apply_nothing_picked():
    v = radar.apply_verdict(True, [], [])
    assert v.result == "STOP" and "no job" in v.next


TODAY = date(2026, 11, 22)


def test_inbox_nothing_open():
    v = radar.inbox_verdict([], TODAY, None)
    assert (v.result, v.next) == ("PASS", f"{R} review")


def test_inbox_open_but_nothing_overdue_goes_on():
    v = radar.inbox_verdict([(date(2026, 11, 21), "hr@c", "Offer: C", "high", None)], TODAY, None)
    assert (v.result, v.next) == ("PASS", f"{R} review") and any("Offer: C" in line for line in v.lines)


def test_inbox_overdue_first(tmp_path):
    rows = [(date(2026, 11, 20), "hr@a", "Do: case", "this week", date(2026, 11, 25)),
            (date(2026, 11, 18), "hr@b", "Interview: B", "today", date(2026, 11, 21)),
            (date(2026, 11, 21), "hr@c", "Offer: C", "high", None)]
    report = tmp_path / "inbox-2026-11-22.md"
    report.write_text("# x")
    v = radar.inbox_verdict(rows, TODAY, report)
    assert v.result == "STOP" and "1 overdue" in v.next and "Interview: B" in v.next
    assert v.lines[0] == f"report: {report}" and v.lines[1].startswith("OVERDUE")


def test_inbox_reader_writes_nothing(conn):
    conn.execute("INSERT INTO core.mail (mailbox, message_id, folder, received_at, sender, subject, body, action, urgency, due)"
                 " VALUES ('m', 'zz-radar-1', 'INBOX', now(), 'hr@x', 'Task', 'b', 'Do: Task', 'today', current_date)")
    before = conn.execute("SELECT md5(string_agg(t::text, ',' ORDER BY mailbox, message_id)) FROM core.mail t").fetchone()
    rows = radar.inbox_rows(conn)
    assert any(r[2] == "Do: Task" for r in rows)
    assert conn.execute("SELECT md5(string_agg(t::text, ',' ORDER BY mailbox, message_id)) FROM core.mail t").fetchone() == before


def test_radar_loads_env_itself(conn):
    """A Haiku shell has no environment: radar must read .env on its own (conn: skips without a warehouse)."""
    import os
    import subprocess
    import sys
    import pytest
    from job_hunting.config import ROOT
    if not (ROOT / ".env").exists():
        pytest.skip("no .env in this checkout (a worktree): nothing for radar to load")
    env = {k: v for k, v in os.environ.items() if k not in ("WAREHOUSE_PASSWORD", "WAREHOUSE_DB")}
    out = subprocess.run([sys.executable, "-m", "job_hunting.radar", "review", "1"], capture_output=True, text=True, env=env,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).stdout
    assert "warehouse unreachable" not in out and "KeyError" not in out and out.splitlines()[-2] in ("RESULT: PASS", "RESULT: STOP")


T0 = datetime(2026, 12, 25, 11, 0, tzinfo=timezone.utc)  # 13:00 in Cairo


def test_eta_adds_up_the_steps_left_in_each_past_run():
    now = [("schema", "ok", T0, T0), ("transform", "running", T0 - timedelta(minutes=1), None)]
    past = [{"schema": 60, "transform": 120, "tailor": 240}, {"schema": 60, "transform": 180, "tailor": 600}]
    v = radar.eta_verdict(T0, now, past)  # left: 1 + 4 minutes, or 2 + 10
    assert v.result == "PASS" and v.next == "tell Omar: the run should end between 13:05 and 13:12 (measured at 13:00 from the last 2 runs)"
    assert "left: tailor, transform" in v.lines and "done: 1 step, failed: none" in v.lines


def test_eta_adds_this_runs_own_wait_between_steps():
    start = T0 - timedelta(minutes=4)  # two steps of 1 minute in 4 minutes: 1 minute of waiting for each
    now = [("schema", "ok", start, start + timedelta(minutes=1)), ("transform", "ok", T0 - timedelta(minutes=1), T0)]
    v = radar.eta_verdict(T0, now, [{"schema": 60, "transform": 60, "tailor": 240}])
    assert "between 13:05 and 13:05" in v.next


def test_eta_names_failed_steps_and_never_goes_below_now():
    now = [("schema", "failed", T0, T0), ("tailor", "running", T0 - timedelta(hours=1), None)]
    v = radar.eta_verdict(T0, now, [{"schema": 60, "tailor": 240}])
    assert "done: 1 step, failed: schema" in v.lines and "between 13:00 and 13:00" in v.next


def test_eta_when_the_run_is_over():
    v = radar.eta_verdict(T0, [("schema", "ok", T0, T0), ("run_report", "ok", T0, T0)], [{"schema": 60}])
    assert v.next == "tell Omar: no run is going; the last one ended 25 Dec at 13:00"


def test_eta_without_a_past_run_gives_no_time():
    v = radar.eta_verdict(T0, [("schema", "running", T0, None)], [])
    assert v.result == "PASS" and v.next == "tell Omar: the run is going, but no finished run is recorded to measure an ETA from"


def test_eta_reads_the_run_and_the_finished_runs_before_it(conn):
    conn.execute("DELETE FROM core.step_run")
    def step(name, start, end, status="ok"):
        conn.execute("INSERT INTO core.step_run (step, started_at, finished_at, status) VALUES (%s, %s, %s, %s)", (name, start, end, status))
    day = timedelta(days=1)
    step("schema", T0 - day, T0 - day + timedelta(seconds=30))
    step("track_applications", T0 - day, T0 - day + timedelta(seconds=90))  # hourly, not a step of this run
    step("tailor", T0 - day, T0 - day + timedelta(seconds=500), "failed")
    step("tailor", T0 - day + timedelta(hours=3), T0 - day + timedelta(hours=3, seconds=40))  # tried again later: the last try counts
    step("run_report", T0 - day + timedelta(hours=4), T0 - day + timedelta(hours=4, seconds=30))
    step("schema", T0, None, "running")
    current, past = radar.eta_rows(conn)
    assert [(s, st) for s, st, _, _ in current] == [("schema", "running")]
    assert past == [{"schema": 30, "tailor": 40, "run_report": 30}]


def test_new_lists_only_the_runs_open_jobs_best_first(conn):
    conn.execute("DELETE FROM core.step_run")
    old, a, b = job(conn, "zn-old", score=9), job(conn, "zn-a", score=5), job(conn, "zn-b", score=8)
    conn.execute("UPDATE core.job SET first_seen = now() - interval '2 days' WHERE job_id = %s", (old,))
    conn.execute("UPDATE core.job SET first_seen = now() WHERE job_id = ANY(%s)", ([a, b],))
    conn.execute("INSERT INTO core.step_run (step, started_at, status) VALUES ('schema', now() - interval '1 hour', 'ok')")
    assert [r[0] for r in radar.new_rows(conn) if r[0] in (old, a, b)] == [b, a]


def test_new_ends_with_the_count():
    v = radar.new_verdict([(7, 8, "Egypt", "Acme", "Data Engineer", "https://x.test/7"), (9, None, "Remote", "", "BI", "https://x.test/9")])
    assert v.lines == ["7 | score 8 | Egypt | Acme | Data Engineer | https://x.test/7", "9 | score - | Remote | not named | BI | https://x.test/9"]
    assert v.result == "PASS" and v.next == "tell Omar: 2 new open jobs since the day of the last run; the tracker sheet needs the ones it does not have"
    assert radar.new_verdict([]).next == "tell Omar: no new open job since the day of the last run"


def test_wait_looks_at_the_latest_run_not_at_an_earlier_one_of_the_day(conn):
    conn.execute("DELETE FROM core.step_run")
    for name, minutes in (("schema", 60), ("run_report", 30), ("schema", 5)):  # one run is over, a second one has begun
        conn.execute("INSERT INTO core.step_run (step, started_at, finished_at, status) VALUES (%s, now() - make_interval(mins => %s), now(), 'ok')", (name, minutes))
    day = radar.cairo_today(datetime.now(timezone.utc) - timedelta(minutes=5))
    assert radar._run_steps(conn, day) == [("schema", "ok")]
    assert radar.wait_verdict(radar._run_steps(conn, day), False) is None


def test_run_answers_only_once_the_run_it_started_has_begun(monkeypatch):
    begun = iter([False, False, True])
    monkeypatch.setattr(radar, "_begun", lambda now: next(begun))
    monkeypatch.setattr(radar.time, "sleep", lambda s: None)
    assert radar.wait_begun(T0) is True
    monkeypatch.setattr(radar, "_begun", lambda now: False)
    assert radar.wait_begun(T0, seconds=0) is False


def test_run_that_never_begins_is_a_failure():
    v = radar.run_verdict(False, True, "", begun=False)
    assert v.result == "FAIL" and "did not begin" in v.next
