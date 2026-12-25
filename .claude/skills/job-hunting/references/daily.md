# A run day

Read this when he says "run the radar", "end to end run", "eta?", "update the sheet", "sync with Duet" or "fix the failures".
One request covers all the steps: go through them without waiting to be asked for the next one. `R` below is
`.venv/Scripts/python -m job_hunting.radar`, run from the repo root.

## Steps

Each step can be done again safely. After a break or a new chat, start at step 1: the commands show what is already done.
The stop rules of `docs/run-policy.md` are for the Haiku session; here a `FAIL` is step 3's work, and a `STOP` for overdue mail
is told to him while the other steps go on.

| # | Do | Done when |
|---|---|---|
| 1 | `R status`. No run today yet: `R run` (the 12:00 run starts by itself, late if Docker was off). Today's has ended: say when, go on from step 3, and start another only if he says so | a run is going, or today's ended |
| 2 | `R eta`, tell him the time, then `R wait` in the background. It comes back at the first failed step while the run goes on: do step 3, then `R wait` again | `R wait` prints `RESULT: PASS` |
| 3 | A step failed: find the cause (table below) and fix it. Once the run has ended, run that step again, then the steps that use its result, `publish` last | no failed step, or the cause is written down and told |
| 4 | `R inbox` | overdue and due mails told first |
| 5 | `R new`, then the sheet (below) | every new job is in the sheet once |
| 6 | People in `data/contacts.csv` who are not in the sheet's Contacts tab (compare company and name) are added there, except those he said to leave out | nobody is missing or twice |
| 7 | Review the matches (step 3 of `SKILL.md`) | `review.md` is saved |
| 8 | The Duet message (below) | he has the text to paste |
| 9 | If something changed, correct `STATE.md` and add a line to `docs/state-log.md`. Then the report; ask about pushing if files changed | he has answered |

## Tell him without being asked

- The ETA when the run starts, and again after a failed step or whenever he writes during the run. Every ETA comes from `R eta`,
  never a guess.
- A failed step at once: what failed, whether the website was still published, what you are doing.
- At the end, in this order: what needs him (overdue mail, sheet rows with status "Waiting on you"), new jobs added with
  their score, new contacts, what failed and why, what is not done. Counts come from the commands.

## The tracker sheet

The sheet's id is in memory (`job-application-tracker-sheet`); ask him for the link if memory is not available. It knows more
applications than the warehouse, and other chats edit it, so read it again right before writing.

1. With the Google Sheets connector, read row 1 of Applications for the columns, and the last rows for the wording in use.
2. Look for each new job by company **and** by title: a job comes back with another link, another spelling, or "Company not named".
   The tab has over 2,000 rows, so do not read it whole: add a hidden temporary tab with one
   `FILTER(..., REGEXMATCH(LOWER(company & " " & title), "name1|name2"))`, read it, delete the tab.
3. Append only what is missing, status New, with the score, the link, and "Found by the job-hunting run of <day>". A job with no
   company name and no description is left out and named in the report.
4. Copy the format and the data validation of the row above. Read the new rows back.

A row that exists is never changed by this step: its status is his.

## Contacts

`find_contacts` runs inside the daily run. A wider search (company sites, Hunter, Lusha) only when he asks: at most half of each
account's credits, work emails only, never an address built from a pattern, and each row says where it came from. Write to a file
of its own and merge it with `job_hunting.contacts.add` when no run is going.

## Duet

Duet (his Claude channel that applies for him) works from the sheet, so an updated sheet is the sync. Look for it with
`ListAgents`; when it is not listed, give him a message to paste: how many rows are new, the filter to use (status New, date
found today), which ones wait on him, and that nothing may be sent without his yes.

## When something breaks

Load `superpowers:systematic-debugging` first. Airflow's own events say more than the task log when a step never started:

```sql
-- database airflow
SELECT dttm, dag_id, task_id, event, left(extra, 200) FROM log
 WHERE event IN ('failed', 'state mismatch', 'heartbeat timeout') AND dttm > now() - interval '1 day' ORDER BY dttm;
```

| What you see | What it means | Do |
|---|---|---|
| `container down` | Docker was off | `docker compose up -d`, then `R status` |
| `state mismatch`, "Connection refused" in the container's log just after a start | a task began before Airflow's server answered | check that `docker-compose.yml` still starts `api-server` first |
| `heartbeat timeout`, `ReadTimeout`, a step with no output | often the laptop is short of memory or CPU | read the laptop's free memory in GB (PowerShell: `(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB`); tell him what uses it; run the step again above 1.5 GB free |
| several sites or Gmail and Neon fail together | the network dropped | check the network, then run the failed steps again |
| one site fails alone | the site changed or holds us | [blocked-sites.md](blocked-sites.md); never delete a hold |
| `publish` failed | the website is one run behind | it retries twice by itself; then check Neon |

- Run one step again: `MSYS_NO_PATHCONV=1 docker exec -w /opt/job-hunting job-hunting-airflow-1 /opt/job-hunting-venv/bin/python -m job_hunting <step>`.
  It is recorded like the run's own steps, so `R status` shows the new result.
  Never `extract_linkedin` or `extract_apify` this way without his yes: each try is paid.
- Restart Airflow only when no task is `running` or `queued` in `task_instance`.
- The same failure twice: stop and write what was tried in `docs/state-log.md`.
- A new cause gets a failing test first, then the fix, then a row in this table.

## Needs his yes each time

Sending any message or email, applying, commit, push or merge, a paid extract, credits beyond the limits above, and stopping his
other containers. He does logins, CAPTCHAs and codes himself.
