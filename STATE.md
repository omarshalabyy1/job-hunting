# STATE.md: where job-hunting stands

The current picture only, checked against the code on 2026-12-25. When a fact changes, edit its line here and add a dated line
to the private log. Keep this file under 8,000 bytes.

## Now

- Daily run: 12:00 Cairo in Airflow. Last logged run, 2026-12-25: `success`, 12:32 to 13:11 (it starts when Docker does).
- Gate: `bash check.sh` printed `GATE: PASS` on 2026-12-25. Run it from Git Bash: from PowerShell the pre-push test calls WSL `bash` and hangs. It needs the warehouse container up.
- Apply: `settings.yaml` says `enabled: true`, `mode: live`, 1000 a day, no limit per company (Omar, 2026-11-13). Nothing submits on its own: no DAG or script calls `apply.runner.tick`. The plan's caps are 40 a day, 20 per board, one per company per 14 days.
- Form adapters: Greenhouse, Lever, Ashby, Recruitee, tested on saved real forms. SmartRecruiters and Workable are tested on stand-ins only, so keep them out of `apply.boards` until a dry run has seen a real form. LinkedIn and Indeed are in `apply.boards` but have no adapter.
- Outreach: `enabled: true`, `mode: dry_run`. It writes `.eml` files and sends nothing. The `job_hunting_outreach_replies` DAG reads replies and bounces hourly into `core.suppression`; it has not been proven on a real reply yet.
- Jobs are kept 30 days here (`config.KEEP_DAYS`) and 7 on Neon (`publish.KEEP_DAYS`). `features.embeddings`, `market` and `market_harvest` are off.
- Mail: Gmail filters archive job alerts, so `extract_email` also reads All Mail. Do not drop that.
- Tanqeeb is in `sources_off`: it is only readable by passing its bot check.
- The application tracker is Omar's Google Sheet, and it knows more applications than the warehouse: match against it before listing jobs to apply. Other sessions edit it by cell position, so read it again before writing. Its layout notes are in the log.

## Open

- Auto-apply plan, not built: Task 6 (hourly DAG, a circuit breaker that survives a restart, ntfy), Task 7 (tracker page), Task 8 (triage report). LinkedIn and Indeed adapters would also need their own closed-page check.
- A network drop still fails `collect_inbox` and `run_report` (no retries): locked tests pin their lines in `dags/job_hunting.py`, so retries need Omar's OK to change those tests.
- `HUNTER_API_KEYS` and `FIRECRAWL_API_KEYS` are not in `.env.example`.
- LinkedIn post search is not in the daily run: `docs/linkedin-post-search.md`.
- X and Reddit: if `apify x:` keeps 0 posts for days, read its dropped counts before changing a query.
