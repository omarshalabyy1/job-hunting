# Run policy

How job-hunting is run, by whom, and the rules that keep every run the same. Design:
[specs/2026-11-22-haiku-runbook-design.md](superpowers/specs/2026-11-22-haiku-runbook-design.md).

## Who runs what

| What | Who | When |
|---|---|---|
| The daily collect, grade, tailor, emails, publish (`dags/job_hunting.py`) | Airflow | 12:00 Cairo, on its own |
| Flagging emails that need Omar (task, assessment, interview, offer) by plain rules, `output/reviews/inbox-<day>.md` (step `review_inbox`, after `collect_inbox`) | Airflow | in the daily run |
| Checking, starting and watching a run; reading the inbox flags (`radar inbox`, read-only, overdue first); review; tailor one job; adding jobs found by hand; the apply preview | a Claude Code session on **Haiku 5.5** with skill `radar-haiku` | when Omar asks, or `bash scripts/haiku_run.sh` |
| The whole run day: ETA, failures, mail, the tracker sheet, contacts, the Duet message (`.claude/skills/job-hunting/references/daily.md`) | a Claude Code session on a larger model, with the `job-hunting` skill | when Omar says "run the radar" |
| Repairing a source, new code, a failure the runbook cannot explain | a Claude Code session on a larger model, with the `job-hunting` skill | when `radar` says `tell Omar` |
| Logins, CAPTCHAs, the apply and outreach switches in `settings.yaml`, answers in `apply-answers.yaml`, Task Scheduler, merge to `main` | Omar | himself |

Haiku is the operator because the subscription has a usage limit: the judgment lives in `job_hunting/radar.py`
(tested), so the session only runs a command and follows its `NEXT` line.

## End to end run

"An end to end run" is one run that does everything with no input from Omar: the Airflow DAG (collect, mail ingestion
`collect_inbox`, `review_inbox`, transform, grade, tailor, emails, publish) against the warehouse, then the reads. A Haiku
session does it as one `NEXT` chain: `radar run` -> `radar wait` -> `radar inbox` -> `radar review`, ending `RESULT: PASS`
with a `tell Omar` summary. It stops early only on a failed step (`FAIL`), a container or warehouse down (`FAIL`), a run
already going (`STOP`, then `wait`), or an overdue inbox item (`STOP`). A step that ends `warn` (unread or overdue mail in
`review_inbox`, a slow board) is listed but is not a failure. Omar's only gates: logins, CAPTCHAs, the apply and send
switches.

## Models inside the pipeline

Unchanged by this policy (API spend, not subscription use): free models first (`job_hunting/llm.py`), then Claude
(`settings.yaml` `claude.model`); eligibility uses Haiku.

## Stop rules

- `RESULT: FAIL` or `STOP`, or a `NEXT: tell Omar` line: the session stops and reports the output word for word.
- The same failure twice: stop and write what was tried in `docs/state-log.md` (`AGENTS.md`).
- Watch runs through the warehouse with a statement timeout (`radar wait`), never by looping the `airflow` CLI.

## Determinism

Same inputs give the same rows, in the same order, and the same files. Enforced by `tests/test_determinism.py`
and `scripts/idempotency_check.py` (both in `bash check.sh`).

1. Every query that picks rows (`LIMIT`, `DISTINCT ON`) ends its `ORDER BY` with a unique key, normally the id.
2. Free-model calls run at temperature 0 and answer in JSON checked by a pydantic schema; an invalid answer is a
   failure, never a guess.
3. Claude calls use `messages.parse` with a pydantic schema. The one free-text call (outreach web research) is listed
   in the test with its reason; its text is reviewed by Omar before any send.
4. Time is read once per decision and passed down as `now` (see `apply/queue.pick`, `radar.main`); days are Cairo days.
5. No set or unordered dict decides the order of output.
6. A rerun changes nothing (`scripts/idempotency_check.py`).
7. `radar` never writes settings and never calls `apply.runner.tick`: a tick records an attempt even in dry run, and a
   recorded job is never picked again.
