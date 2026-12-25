---
name: job-hunting
description: Runs Omar's job-hunting (E:\GitHub\job-hunting) with him from start to end - starts or checks the daily run, gives a measured ETA, finds and fixes failed steps, reads the job mail, adds new jobs and contacts to his Google tracker sheet, prepares the Duet hand-off, grades matches against his CV, tailors CVs and cover letters, and helps him apply. Use for /job-hunting, "run the radar", "end to end run", "eta?", "any new jobs?", "fix the failures", "why did the run fail", "update the sheet", "sync with Duet", "review my matches", "tailor my CV for this job", "apply to the best ones", "send the job emails now", or when he asks whether the last run worked - even if he never names the skill. Not for the Argus project.
---

# job-hunting, with Claude

On Haiku, or to save the subscription limit: use the `radar-haiku` skill instead (`.venv/Scripts/python -m job_hunting.radar <command>`, follow `NEXT`). This skill is for a larger model doing repairs and judgment work. Rules: `docs/run-policy.md`.

This skill is the Claude side: run a collect
on demand, judge the matches against his CV the way a recruiter would, and prepare and send
applications with him.

There are two ways to run it (docs/architecture.md draws them):
1. **Docker + Airflow, on its own:** the 12pm collect and the two emails right after it; he can also press
   Trigger in Airflow any time.
2. **Claude Code + Docker, by hand, when he calls /job-hunting:** this skill. It is where his own
   token limit pays for what the schedule never gets: bot checks and logins passed with him and
   persisted for Airflow, the scraping skills on sites that stopped reading, the review and the
   applications.

## Which file to read

| Task | Read |
|---|---|
| Run the radar end to end, an ETA, a failed step, the tracker sheet, contacts, Duet | [references/daily.md](references/daily.md) |
| Tailor a CV, or write any letter, email, DM or form answer | [references/tailor.md](references/tailor.md) |
| Apply to a job, answer a salary question, prepare an interview | [references/apply.md](references/apply.md), after tailor.md |
| A site that needs his login, or that the runs cannot read | [references/blocked-sites.md](references/blocked-sites.md) |
| Why a job is hidden, scored, matched, drafted or emailed the way it is; what a step writes | [references/pipeline.md](references/pipeline.md) |

These hold for every task:
- Nothing is sent or submitted without his yes for that one message or application.
- A CV, letter or answer uses only facts his CV backs.
- He does logins, passwords and CAPTCHAs himself.

## The setup, in brief

- Repo: `E:\GitHub\job-hunting` (`C:\Users\DELL\GitHub\job-hunting` is a link to it; `origin` is the private omarshalabyy1/job-hunting-private; the public omarshalabyy1/job-hunting is a cleaned copy of `main`). Its README and
  `settings.yaml` are the truth; if this skill disagrees with them, they win - fix this file.
- This skill lives in the repo, at `.claude/skills/job-hunting/`, one copy. Any change to the repo that this file describes
  (containers, DAGs, steps, schedule, sources, tables, rules) updates this file in the same commit,
  and a session that finds them out of step fixes this file first. It is copied to the public repo: no secrets here.
- `output/`: in Docker it is a bind mount of the folder `JOB_HUNTING_OUTPUT` in `.env` names when set (Omar sets `E:/job-hunting/output`),
  else the repo's own `output/`, into the airflow and tracker containers, and the tracker reads it. Everything Claude Code writes there (drafts, CVs, reviews) goes to that same
  folder, by its full path. With `JOB_HUNTING_OUTPUT` set in `.env`, the
  laptop's own runs (`python -m job_hunting`, the scripts) use the same folder.
- Containers: `job-hunting-warehouse-1` (Postgres, localhost:5433; database `jobhunting`, user
  `jobhunting`), `job-hunting-airflow-db-1` (Airflow's own records: database and user `airflow`, no
  port outside Docker), `job-hunting-airflow-1` (Airflow, http://127.0.0.1:8081, no login; one task
  at a time), `job-hunting-tracker-1` (tracker, http://127.0.0.1:8501).
- His rules (settings.yaml and README): onsite or hybrid jobs only in Cairo or Giza, anywhere else
  remote only; above senior is out; every public page is scraped whatever robots.txt or terms say
  (he takes the risk), but Claude never opens LinkedIn - its jobs come from his alert emails (every job in one is kept)
  and from the Apify searches in settings.yaml; rate limits come first, to avoid bans: `request()` in `job_hunting/sources/base.py`
  paces one request a second per site, a 429 holds the site for its Retry-After and a 403 (after
  the real-Chrome retry) for 6 hours, in `output/waits/<host>` - never delete a hold to force a
  source. The code never logs in and never solves a bot check: he does, in
  `scripts/open_blocked.py`, and his session is saved for Airflow.
- Commits only when he asks, as omarshalabyy1 (the repo's own git identity), with no co-author line.
- The containers mount the repo itself (`.:/opt/job-hunting`), so a code edit is live in the next Airflow task, even
  one already running. A change to `steps.job_key` re-keys jobs: rewrite core.job and core.job_seen in the same
  sitting, before the next transform (dry run on a copy of the database first: `pg_dump | psql` into a scratch
  database), or every job already emailed comes back as new and is emailed again (it happened on 2026-10-13). A bulk
  DELETE on the warehouse needs his allow: ask for the exact command.

Run SQL with `docker exec job-hunting-warehouse-1 psql -U jobhunting -d jobhunting -At -c "..."`; for
Airflow's tables, `docker exec job-hunting-airflow-db-1 psql -U airflow -d airflow -At -c "..."`. In Git Bash, put `MSYS_NO_PATHCONV=1` before a `docker exec`
whose command contains a path like `/opt/...`, and `PYTHONIOENCODING=utf-8` before local Python
that prints job titles (many are Arabic).

## What he can ask

| He types | Do |
|---|---|
| `/job-hunting`, "run the radar" | [references/daily.md](references/daily.md) from start to end, then steps 3-4: review, tailor what he picks |
| `/job-hunting review` | steps 1, 3, 4: no collect, review what is there |
| `/job-hunting apply <job_id or link>` | steps 4-5 for that one job |
| `/job-hunting emails` | send both emails now (see the end) |
| `/job-hunting weekly` | run `python -m job_hunting.review weekly`, read the file it prints (`output/reviews/weekly-<day>.md`), propose at most one rule change; Omar approves before `CLAUDE.md` or `AGENTS.md` changes |

## 1. Make sure it runs

`.venv/Scripts/python -m job_hunting.radar status` checks the four containers, the warehouse and today's steps; do what its `NEXT`
line says. If tasks time out, the Docker VM is starved: `docker stats --no-stream` shows what eats the CPU (often his other
Airflow stack, Argus, which you never touch). Tell him, and let him decide.

Then check the sites that need him, whose saved sessions expire: [references/blocked-sites.md](references/blocked-sites.md).

## 2. Collect now

`radar run` starts a run (never a second one), `radar eta` gives the measured finish time, `radar wait` in the background
returns when it ends. Do not poll with the `airflow` command: each call loads all of Airflow, and a loop of them once starved a
run until every task failed. The tasks run one by one, and both emails follow grade_claude on their own, red or green (the
`ranked` task carries the Airflow Asset); a manual run's only with features.manual_collect_emails true (false, as shipped: its
jobs go out with the next 12pm emails). A run red at its last task, `check_extracts`, means `schema` or an extract did not
succeed (`schema` retries twice).

Report each task with its result lines, from its log
`/opt/airflow/logs/dag_id=job_hunting/run_id=<run id>/task_id=<task>/attempt=1.log`: grep the
`"event":"<source>: ...` lines ("wuzzuf: ...", "freehire: 178 postings, 91 new", "transform: ...")
and any `WARNING`. Normal, not problems: "workable: held for N hours" (one round a day), "remotive:
held" (it allows 4 calls a day), "naukrigulf: 0 postings" or "dubizzle: 0 postings" (Gulf jobs are rarely remote),
"company_portals: the feed is unchanged", "bayt: time budget reached". Several different sites
failing together is the network, not the code; the next run catches up (each looks back a day).

## 3. Review the matches - the part only Claude does

His CV: `SELECT label, text FROM core.cv ORDER BY uploaded_at DESC LIMIT 1;`. If there is none,
ask him to upload it in the tracker (CV page), or for the file's path - then read it (a PDF with
pypdf) and store it the way the tracker does:
`INSERT INTO core.cv (label, filename, text) VALUES (...) ON CONFLICT (label) DO UPDATE SET
filename = EXCLUDED.filename, text = EXCLUDED.text, uploaded_at = now();`

The best new matches:

```sql
SELECT s.job_id, s.title, s.company, s.place, s.location, s.source, s.job_url, s.role,
       s.target_company, s.skill_matches, s.skills_matched, s.cv_coverage, s.posted_at, s.fresh_level, s.status,
       left(j.description, 3000) AS description
FROM mart.job_status s JOIN core.job j USING (job_id)
WHERE s.first_seen >= current_date - 1 AND s.status NOT IN ('applied', 'rejected', 'ignored')
ORDER BY s.fresh_level, s.target_company DESC, s.skill_matches DESC, s.role_rank
LIMIT 15;
```

He applies within 48 hours of a posting: `fresh_level` 1-3 (within 12, 24, 48 hours of `posted_at`,
the source's own time, else its date, else when the radar first found it) come first; 4 and 5 are over 2
and 3 days; 6 is deleted by tomorrow's transform unless he sets a status. Say how fresh each is.

Grade each against his CV like a recruiter who wants him hired, and is honest:

- **A** apply now: the must-haves are met and the level fits. **B** good, with gaps he can bridge.
  **C** a stretch. **D/F** skip (say why).
- One line of why; the CV strengths it matches; the gaps; red flags - above his level, a location
  that breaks his rules, signs of a ghost or reposted ad, an unknown company.
- A job without a description: read its page (WebFetch) - except LinkedIn, whose pages job-hunting
  never opens, and dailyremote.com, which hides its description. Claude grades only jobs that have a
  description, so such a job stays ungraded in Airflow: ask him to paste the description in `/job-hunting`, and grade
  it from the paste like any other.

Show a table sorted by grade (#, grade, title @ company, place, why, link), save it as
`E:\job-hunting\output\applications\<YYYY-MM-DD>\review.md`, then ask which ones to tailor (AskUserQuestion with
the A and B jobs, multi-select).

## 4 to 6. Tailor, apply, interview

Step 4 is [references/tailor.md](references/tailor.md); steps 5 and 6 are [references/apply.md](references/apply.md). Work on one job at a time, each with his yes.

## /job-hunting emails

`MSYS_NO_PATHCONV=1 docker exec job-hunting-airflow-1 airflow dags trigger job_hunting_email_egypt`
and the same for `job_hunting_email_abroad`; wait on `task_instance` as above, then read each task's
log for "email: sent '...'" or "no new jobs, nothing sent". Each job is emailed once, so an email
sent now leaves less for the next scheduled one.
