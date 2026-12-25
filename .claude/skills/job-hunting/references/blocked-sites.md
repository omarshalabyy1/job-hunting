# Sites that need Omar, or that the runs cannot read

The sites that need him (the scheduled runs read them with his saved sessions, but a session
expires):

```sql
SELECT company, careers_url, note FROM core.company WHERE platform = 'blocked' ORDER BY company;
```

If any (or he names a site he wants to stay logged in to), start the script in his Terminal panel
with `mcp__terminal__run_in_terminal` - the Bash tool has no stdin, and the script waits for his
Enter after each site:
`cd C:\Users\DELL\GitHub\job-hunting; .venv\Scripts\python scripts\open_blocked.py` (or with the
page URLs as arguments). Tell him a Chromium window opens: he gets past the check, accepts the
cookies or logs in himself, then presses Enter in the terminal. Claude never types a password and
never solves a CAPTCHA. The script saves the session to `output/sessions/<host>.json` (gitignored)
and lifts the site's hold; the next run (scheduled or a Trigger) reads the site with it. Read the
terminal (`mcp__terminal__read_terminal`) to confirm "saved ...". Never LinkedIn.

## 1b. When Claude is open: use the scraping skills

This is the time his own token limit pays for, and the scheduled runs never get. For a site the
runs still cannot read (blocked even with his session, a `read failed` note, or a careers page
giving 0 jobs while it lists data jobs), start with the `scraping-orchestrator` skill (also in the
repo's `.claude/skills`): find the site's API or feed, or fix its reader in `job_hunting/sources/`,
the module of its group (a company site's new platform goes in `companies.py`: `detect()` and
`READERS`). Add a saved sample and a test in `tests/test_sources.py`, run
`.venv\Scripts\python -m pytest tests`, test it once outside the Airflow container
(`docker compose run --rm --no-deps ...`), and tell him. The fix then runs in Airflow every day.
Every request still goes through `fetch()` in `sources/base.py` (its pace and holds), never past a CAPTCHA,
never LinkedIn. Commit only when he asks.
