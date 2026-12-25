# Haiku runbook Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Haiku 5.5 Claude Code session can run job-hunting end to end through one CLI that decides in code and prints the next step.

**Architecture:** `job_hunting/radar.py` holds pure verdict functions (tested without Docker) plus thin I/O wrappers (warehouse via `db.connect`, Docker via `subprocess`). A 50-line skill tells Haiku to run a command and follow its `NEXT` line. A run policy documents what runs where and the determinism rules, which a test enforces.

**Tech Stack:** Python 3.10, psycopg 3, pydantic, pytest; Docker containers `job-hunting-*`.

**Spec:** `docs/superpowers/specs/2026-11-22-haiku-runbook-design.md`

## Global Constraints

- Last two lines of every command: `RESULT: PASS|FAIL|STOP` then `NEXT: <command>` or `NEXT: tell Omar: <sentence>`. Exit 0 / 1 / 2.
- `radar` never writes settings, never calls `runner.tick`, never sends email, never edits `.env`.
- Watch runs through the warehouse with `SET statement_timeout`, never by looping the `airflow` CLI.
- Days are Cairo days (`Africa/Cairo`).
- `bash check.sh` prints `GATE: PASS` at the end.

## Review Focus

- Warehouse down: `status` must say FAIL with `NEXT: docker compose up -d`, not a traceback. (Task 1 test `test_status_warehouse_down`.)
- A run already running: `run` must not trigger a second one. (Task 2 `test_run_refuses_when_running`.)
- `wait` past its minutes: FAIL with what is still running, not a hang. (Task 2 `test_wait_verdict_timeout`.)
- `add` file with one bad posting: nothing stored, the bad index named. (Task 4 `test_add_rejects_bad_posting_stores_nothing`.)
- `apply` must write nothing: row counts of `core.apply_attempt` unchanged. (Task 5 `test_apply_preview_writes_nothing`.)

---

### Task 1: `radar.py` skeleton, `Verdict`, `status`

**Files:** Create `job_hunting/radar.py`, `tests/test_radar.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class Verdict: result: str; next: str; lines: list[str]` (`result` in PASS/FAIL/STOP)
- `def emit(v: Verdict) -> int` prints `lines`, then `RESULT: ...`, `NEXT: ...`; returns 0/1/2.
- `def cairo_today(now: datetime) -> date`
- `def status_verdict(containers: list[str], warehouse_ok: bool, steps: list[tuple[str, str]]) -> Verdict` — steps = today's `(step, status)` latest per step, sorted by step.
- `def main(argv: list[str]) -> int` dispatching subcommands; `python -m job_hunting.radar` calls it via `if __name__ == "__main__": raise SystemExit(main(sys.argv[1:]))`.

- [ ] Tests: `test_emit_exit_codes` (PASS→0, FAIL→1, STOP→2, last two printed lines exact); `test_status_pass` (4 containers, ok, no failed → PASS, NEXT `python -m job_hunting.radar review`); `test_status_missing_container` (3 → FAIL, NEXT `docker compose up -d`); `test_status_warehouse_down` (False → FAIL, NEXT `docker compose up -d`); `test_status_failed_step` (`("grade_claude","failed")` → FAIL, NEXT `tell Omar: step grade_claude failed today ...`).
- [ ] Run, see them fail; implement; pass. Wrapper `status()` reads `docker ps --filter name=job-hunting --format {{.Names}}`, catches `psycopg.OperationalError` as warehouse down, queries `SELECT DISTINCT ON (step) step, status FROM core.step_run WHERE (started_at AT TIME ZONE 'Africa/Cairo')::date = %s ORDER BY step, started_at DESC`.
- [ ] Commit.

### Task 2: `run` and `wait`

**Interfaces — Produces:** `def run_verdict(running: bool, trigger_ok: bool, trigger_out: str) -> Verdict`; `def wait_verdict(steps: list[tuple[str, str]], timed_out: bool) -> Verdict | None` (None = keep waiting).

- [ ] Tests: `test_run_refuses_when_running` (running → STOP, NEXT `python -m job_hunting.radar wait`); `test_run_pass` (NEXT `... wait`); `test_run_trigger_failed` (FAIL, output in lines); `test_wait_done` (`run_report` ok, none failed → PASS, NEXT `... review`); `test_wait_failed_step` (FAIL); `test_wait_still_running` (None); `test_wait_verdict_timeout` (FAIL naming running steps).
- [ ] Implement. `run()`: `status` preflight must PASS; `running` = any today `core.step_run` row with status `running` in the last 3 h; trigger `docker exec job-hunting-airflow-1 airflow dags trigger job_hunting` with `MSYS_NO_PATHCONV=1` in env. `wait(minutes=90)`: loop every 60 s, each query under `SET statement_timeout = '10s'`, until `wait_verdict` returns.
- [ ] Commit.

### Task 3: `review` and `tailor`

**Interfaces — Produces:** `def review_rows(conn, day: date, limit: int) -> list[tuple]` (job_id, score, title, company, cv) from `core.claude_grade` graded on `day` (Cairo) with `mart.job_status.status = 'new'`, `ORDER BY score DESC, job_id`; `def tailor_verdict(folder: Path | None, error: str | None) -> Verdict`.

- [ ] Tests: `test_review_order` (DB test: three grades, ties broken by job_id); `test_review_empty` (STOP, NEXT `tell Omar: no new graded jobs today`); `test_tailor_ok` (tmp folder with `cv*.pdf` of 1 page, `letter*`, `forms.md` → PASS); `test_tailor_missing_file` (FAIL naming it); `test_tailor_two_pages` (FAIL).
- [ ] Implement. `tailor(job_id)` runs `docker exec -w /opt/job-hunting job-hunting-airflow-1 /opt/job-hunting-venv/bin/python -c "...print(tailor_job(c, <id>))"`, maps the printed container path to the host output folder (`JOB_HUNTING_OUTPUT`, default `output/`) and checks pages with `tailor.pages_of`.
- [ ] Commit.

### Task 4: `add`

**Interfaces — Produces:** `class Posting(BaseModel)` (title, job_url: str required non-empty; company, location, date_posted, description, searched_for: str | None; `model_config = ConfigDict(extra="forbid")`); `def validate_postings(raw: object) -> tuple[list[dict], list[str]]` (valid rows, errors as `"posting <i>: <msg>"`).

- [ ] Tests: `test_add_valid` (DB: stored via `manual_jobs.add`, counts in lines, PASS, NEXT `... review`); `test_add_rejects_bad_posting_stores_nothing` (one missing `job_url` → FAIL, error names index 1, zero rows for the source); `test_add_not_a_list` (FAIL).
- [ ] Implement; after storing, run `steps.transform` and `steps.match_skills` the way `manual_jobs.main` does.
- [ ] Commit.

### Task 5: `apply` preview

**Interfaces — Consumes:** `queue.pick(conn, now, cfg)`. **Produces:** `def apply_verdict(enabled: bool, picked: list, waiting: list[tuple[int, str]]) -> Verdict`.

- [ ] Tests: `test_apply_preview_writes_nothing` (DB: counts of `core.apply_attempt` and `core.apply_question` equal before/after); `test_apply_waiting_questions` (STOP, NEXT `tell Omar: N questions wait in output/applications/apply-answers.yaml`); `test_apply_switch_off` (STOP, NEXT `tell Omar: apply.enabled is false; N jobs would be picked`); `test_apply_on_no_questions` (PASS).
- [ ] Implement: `pick(conn, now, {**SETTINGS["apply"], "enabled": True})`; waiting = `SELECT job_id, question FROM core.apply_question WHERE answer IS NULL ORDER BY id`.
- [ ] Commit.

### Task 6: determinism audit

**Files:** Create `tests/test_determinism.py`; modify the `job_hunting/` files it flags.

- [ ] Test `test_llm_temperature_zero`: every chat-completions payload in `llm.py` and every Claude call site sets temperature 0 or is listed with a reason in `run-policy.md`.
- [ ] Test `test_order_by_has_tiebreak`: scan `job_hunting/**/*.py` SQL strings with `LIMIT` or `DISTINCT ON`; each `ORDER BY` must end in a key named in an allow-list of unique keys (`job_id`, `id`, `posting_id`, `started_at`, ...). Fix each real hit with the tie key; list harmless ones in the test's allow-list with a reason.
- [ ] Commit.

### Task 7: runbook skill, headless wrapper, run policy, docs

**Files:** Create `.claude/skills/radar-haiku/SKILL.md`, `scripts/haiku_run.sh`, `docs/run-policy.md`. Modify `CLAUDE.md` (map + rule link), `AGENTS.md` (Run it), `STATE.md` (Now + Log), `README.md`, `GUIDE.md`, `docs/architecture.md`, `.claude/skills/job-hunting/SKILL.md` and `.claude/skills/apply-autopilot/SKILL.md` (one pointer each), `~/.claude/skills/career/SKILL.md` (pointer), `~/.claude/CLAUDE.md` (exemption line).

- [ ] Skill: no banner; command table; the loop; never list; manual scrape recipe with the `Posting` schema.
- [ ] `haiku_run.sh`: `claude -p --model claude-haiku-5-5 --allowedTools "Bash(python -m job_hunting.radar:*)"` with the prompt "Follow .claude/skills/radar-haiku/SKILL.md: status, run, wait, review. Report the last RESULT and NEXT." Output to `output/haiku-runs/$(date +%F).md`.
- [ ] Run policy per spec section 4 and 5.
- [ ] `bash check.sh` → `GATE: PASS`; commit.
