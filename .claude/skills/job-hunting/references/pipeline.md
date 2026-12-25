# How the pipeline behaves

Which features are on is in `settings.yaml`; it wins over this page.

job-hunting finds data and AI jobs for Omar every day: Airflow collects once a day at 12pm (Cairo) and
emails him right after it (about 12:30pm). At the end of the collect, with features.embeddings on (off on 2026-12-25), embed
gives each job with a description, in any place, a local vector (its closeness to his CV, core.job.cv_similarity),
grade_claude has Claude (Sonnet 5.5) grade the closest ones, with no daily cap, 0-10 against his
CV (`core.claude_grade`, shown as Score and Why in the tracker and the emails; about $0.30 a day), naming first a
years mismatch ("asks 5+ yrs, CV shows about 2"; core.job.years_required, read from the text at match_skills, else
Claude's), and pushes an 8+ job in its first 12 hours to his phone (ntfy.sh, NTFY_TOPIC in .env). tailor writes cv.md,
cv.html, cover-letter.md, cover-letter.html, notes.md and two one-page A4 PDFs (CV and cover letter, Playwright's
Chromium) to output/applications/<day>/<company>-<title>/ for up to 5 jobs a run scoring 8+ in ai_places (Egypt), and
marks them saved ('draft ready <day>'); a draft naming a gap is thrown away, a CV PDF over one page or missing a link
stays unmarked and turns the task red. `tailor.tailor_job(conn, job_id)` drafts a job he names. The Ready to apply
page shows each with one Apply link (core.job.apply_url, the employer's or original board's page, else a tracked
company's careers page, else job_url) and a Mark applied button. About $0.07 a draft. Each step has a switch under
`features` in settings.yaml.

A job's key (steps.job_key) ignores the company's spacing, case, "and" and legal suffix, so "Care Access" and
"careaccess" are one job. Before transform deletes a job (KEEP_DAYS) it writes a slim line to core.job_history (no
description) for the Market page's trends. Each extract records postings and drops per board (core.extract_count): a
board suddenly dropping all (it kept some the last 7 days), or none where it used to drop half, is a WARNING;
Remote.co drops all every day (its data jobs are US and Canada only), which is no warning. The Startups page reads output/startups/startups.csv (region, name, city,
size, kind, what, careers, website, source), the startup search Claude ran on 2026-10-13; a new search rewrites that file.
With features.outreach_drafts on, the outreach_drafts task (after `ranked`) takes each startup role (its company in that
file) scored 7+ whose company has a Founder or Hiring row with an email in data/contacts.csv: Claude researches the
startup on the web once (output/outreach/briefs/<company>.md), then drafts a cold email in his brand voice and the
humanizer's rules to output/outreach/<company>-<title>.md; never sent. `python -m job_hunting.research founders` finds the
founders' published emails (company site and press, never LinkedIn) for the rest and merges them into data/contacts.csv.
embed also embeds each sentence of his CVs' experience and projects (core.cv_line): cv_similarity is 0.55 x the closest
whole CV + 0.45 x the closest line, that line is core.job.cv_evidence ("Closest CV line" in the emails and the Jobs
page), and each card lists the job's skills his best CV shows and the ones it misses (mart.job_status skills_on_cv,
skills_missing).
The Today page lists every overdue deadline, then the next three (core.deadline, edited
there), above the follow-ups. Jobs stay 30 days (KEEP_DAYS); older ones go to core.job_archive. The Insights page shows
the interview rate by source, role, Claude score band and posting age (ranking is not reweighted: too few interviews
yet); the Ready page puts "Apply today" (8+, under 48 hours) first; tailor re-checks a job's page and marks a closed
one ignored before drafting; outreach_drafts also writes one cold note for a job he applied to that scored 8+; the
Applications page shows the reply rate after follow-ups; run_report lists dead boards once a month. publish sends only
the jobs that changed since the last publish (core.published; PUBLISH_ALL=1 or GitHub sends all), and the hourly
applications workflow seeds without descriptions (SEED_DESCRIPTIONS=0): Neon's free plan counts bytes read out. With the warehouse down every step exits 99 (skipped, not red). The job_hunting_backup DAG
dumps core and raw at 3am to output/backups/nightly-<day>.dump and keeps the newest 14. LinkedIn's search (Apify) reads APIFY_TOKENS in .env, several
accounts comma-separated, and moves to the next when one answers 402 or 403 (its usage limit); else APIFY_TOKEN.

With features.eligibility on, a job someone living in Cairo cannot legally take is never stored (every extract drops it before it reaches raw.job_posting) when its board's own "who can apply" field bars Egypt or its location ties it to the USA, Canada or Europe, else hidden, never deleted:
the eligibility step (after match_skills) reads the board's own "who can apply" field where it has one (Daily Remote, Remotive, Jobicy, Remote.co, Himalayas, We Work Remotely, Relomote, Wellfound: a list without worldwide, EMEA, MENA, Africa, the Middle East, Egypt or Cairo's time zone bars it), else asks Claude Haiku once per described job outside ai_places (yes, no or unclear; only no hides; about $0.70 a month). It sets core.job.restriction, and the tracker and the emails leave the job
out; switch on Show hidden jobs in the tracker to see it. Claude's own restriction hides a job the same way, and
a score of 3 or lower hides it with features.auto_hide (`config.hidden_reason`); a status you set shows it again. The describe step also hides a job whose page says it is closed (404, 410, Greenhouse's ?error=true, or "no longer available"). A grade made
before his newest CV upload counts as ungraded and is overwritten on the next run. grade_claude turns its task red
when it selected jobs and graded none (key, credit or network); the emails still go out, ungraded. Every step `python -m job_hunting` runs leaves a row
in core.step_run (status, summary, Claude tokens and exact dollars); the tracker's Last run page shows it.

Every hour the job_hunting_applications DAG reads his mailboxes (every Gmail account in MAILBOXES, read-only, plus every email from
APPLICATION_SENDERS in .env: people and domains who hire him directly, kept out of the public repo) for news on his applications, and every email collect_inbox stored whole in core.mail (All Mail and Spam) that is no job alert and no tool mail
(core.application_email). With features.follow_up_drafts on, an application with no answer exactly 7 or 14 days
after its first confirmation email (Cairo calendar days) gets a draft in output/followups/<day>/, in his voice from his CV; with
features.interview_prep on, an interview email gets notes in output/interviews/<company>-<title>/notes.md, written
from the email's own text and the matching job's description only (a section with no source says 'No detail given in
the email'). They are files; nothing is ever sent. An email matches a job by the same title at a company of the same
name ("Boston Consulting Group (BCG)" is BCG X), else the company's only job, and each run matches again the stored
emails with no job yet; a match moves the job's status up only (applied, never down from interview, offer or rejected).
