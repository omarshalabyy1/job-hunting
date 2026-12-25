# Haiku runs the radar: design

Date: 2026-11-22. Status: draft for Omar's approval.

## Intent

Omar's Claude subscription has a usage limit. He wants a Claude Code session on **Haiku 5.5** (medium or high effort) to
drive job-hunting end to end, with no errors, no hallucinations and no bad actions: run and check the daily collect,
review matches, tailor CVs and letters, add jobs Claude found by hand, and run the apply queue. Haiku must be able to do
this reliably, so the judgment lives in tested code and Haiku only follows it.

## Goals

- One command per task, each ending in a machine-readable verdict and the single next step.
- A short skill (about 50 lines) that a Haiku session can follow without reading anything else.
- A headless way to run it (`claude -p --model claude-haiku-5-5`) for a hands-off check.
- A written run policy, and deterministic code: same inputs give the same output and the same order.

## Non-goals

- No change to what the Airflow DAG collects, grades or tailors, or to the models the pipeline calls through the API
  (that is API spend, not subscription use).
- No new apply adapters (LinkedIn, Indeed) and no hourly apply DAG: separate plan tasks.
- No change to the apply guardrails or switches.

## Anti-goals (a failure even if it runs)

- Haiku writes SQL, reads Airflow logs or picks jobs by its own judgment.
- Anything applies, sends email or loosens a guardrail because Haiku ran a command.
- The runbook grows into a second copy of the `job-hunting` skill.

## Constraints

- `CLAUDE.md` and `AGENTS.md` rules hold: TDD, `bash check.sh` must print `GATE: PASS`, no `.env` edits, no Neon DROP,
  applying only inside `docs/superpowers/plans/2026-11-08-auto-apply.md`, watch runs through the warehouse, never by
  looping the `airflow` CLI.
- Runs on Omar's Windows laptop: Git Bash and PowerShell, Docker containers `job-hunting-*`, warehouse on `127.0.0.1:5433`.

## Approaches

1. **One command plus a short runbook skill (picked).** Judgment in tested Python, Haiku follows printed `NEXT` lines.
   Most upfront work, least tokens per run, errors caught by tests.
2. **Shorter skills only.** Cheap, but Haiku still writes SQL and reads logs: the error source stays.
3. **Headless scheduled Haiku runs.** Hands-off, but duplicates the DAG and needs 1 underneath.

Omar picked "all" (2026-11-22): 1 is the core; 2 is the runbook skill on top of it; 3 is a thin headless wrapper on
top of 1, for an on-demand check, not a second scheduler.

## Design

### 1. `python -m job_hunting.radar <command>` (new `job_hunting/radar.py`)

Every command prints its findings, then exactly two last lines:

```
RESULT: PASS | FAIL | STOP
NEXT: <one command to run>  |  NEXT: tell Omar: <one sentence>
```

Exit code 0 for PASS, 1 for FAIL, 2 for STOP (a human is needed). Each check is a plain function returning a verdict,
so tests cover the logic without Docker.

| Command | Does | PASS when |
|---|---|---|
| `status` | containers up (`docker ps`), warehouse reachable, today's `core.step_run` rows per step | 4 containers up, warehouse answers, no step `failed` today |
| `run` | `status` preflight, then triggers DAG `job_hunting` once (`docker exec ... airflow dags trigger`); refuses if a run is already `running` | trigger accepted; NEXT: `radar wait` |
| `wait [--minutes 90]` | polls `core.step_run` through the warehouse every 60 s with a statement timeout, until `run_report` ends or the time runs out | `run_report` ok and no step `failed` |
| `review [--limit 10]` | today's new graded jobs, ordered `score DESC, job_id ASC` | prints the table; NEXT names the top job for `tailor` |
| `tailor <job_id>` | calls `tailor.tailor_job` inside the airflow container; checks the folder has the CV PDF (1 page), the letter and `forms.md` | all three files exist and the PDF is one page |
| `add <site> <file.json>` | validates every posting against a strict schema (title, job_url, company, location, date_posted, description, searched_for), then `manual_jobs.add` | valid file, postings stored; prints counts |
| `apply` | read-only preview: what `queue.pick` would take with the guardrails as set (score floor, places, caps, allow-list), as if `apply.enabled` were on, plus unanswered `core.apply_question` rows; opens no browser and writes nothing | preview printed; STOP when questions wait for Omar or the switch is off |

`radar` never sets `apply.enabled` or `mode: live`, and never calls `runner.tick`: a tick records a `core.apply_attempt` even in dry run, and a recorded job is never picked again, so a preview must not consume jobs. Live applying stays with the guardrails.

### 2. Runbook skill `.claude/skills/radar-haiku/SKILL.md`

About 50 lines, no "System skills (MUST)" banner. Content: the command table above; the loop "run the command, read
the last two lines, run NEXT; on FAIL or STOP stop and tell Omar what the output said"; the never list (no SQL, no
`.env`, no submit, no email, no editing code); the manual-scrape recipe (find postings with the built-in browser or
WebFetch, write them to a JSON file in the scratchpad in the schema above, run `radar add`). Triggers: "radar haiku",
"/radar-haiku", "run the radar on haiku".

### 3. Headless wrapper `scripts/haiku_run.sh`

`claude -p --model claude-haiku-5-5 --allowedTools "Bash(python -m job_hunting.radar:*)" "<runbook prompt for: status, run, wait, review>"`,
writing the answer to `output/haiku-runs/<date>.md`. It runs only when Omar starts it; putting it in Task Scheduler is a
host setting, so the plan gives him the command instead of doing it.

### 4. Run policy `docs/run-policy.md`

One page: what runs where (Airflow daily 12:00 Cairo; Haiku session on demand; Omar for logins, CAPTCHAs, the live
switch), which model for which job (Haiku session for running; pipeline models unchanged), the stop rules, and the
determinism rules below. Linked from `CLAUDE.md`'s map and `AGENTS.md`.

### 5. Deterministic code

Rules written in the run policy and enforced by tests:

- Every query that picks or lists rows has a total order (a unique tie key, normally the id last).
- LLM calls use temperature 0 and a pydantic schema; an invalid answer is a failure, never a guess.
- Time comes from one injected `now`, never read twice in one decision.
- No iteration over a set or an unordered dict where order reaches output.
- Reruns are idempotent (already gated by `scripts/idempotency_check.py`).

Work: audit `job_hunting/` for selection queries without a total order and set iteration that reaches output; fix each
with a failing test first. `radar.py` follows the rules from the start.

### 6. Global `CLAUDE.md` (Omar's file, approved 2026-11-22 under "apply all")

Add one line: the `radar-haiku` skill is exempt from the superpowers chain and `orchestrate`, so a Haiku session goes
straight to the runbook.

## Left to the builder

The exact SQL inside `status`, `wait` and `review`; how far `status` looks back (today in Cairo time); the poll
interval; the wording of NEXT messages; which audit findings are real order bugs versus harmless.
