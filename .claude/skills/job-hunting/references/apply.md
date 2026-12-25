# Applying and interviews

Every text here follows the voice rules in [tailor.md](tailor.md).

## 5. Apply with him - one job at a time, each with his yes

For a form's salary question, run `python scripts\salaries.py <job_id>` on the laptop (or with no
ids for every saved job; `<job_id>=<name>` when the radar has the company in Arabic): it reads the
company's own Glassdoor salaries for that role and country, and the role's market range, with
Playwright in an off-screen window (Glassdoor's bot check stops every headless mode; the company
search is not yet verified past it), into
`output/salaries/<date>.jsonl`, each figure in its own currency and in EGP beside it (`low_egp`,
`high_egp`, `median_egp`, today's rate): quote both. `--all` does every company, country and role in the radar's jobs, by
hand only (never scheduled): it stops after 12 hours and a second run goes on where it stopped.
The figure he asks for follows his rule in
`E:\job-hunting\output\applications\application-answers.md`.

Applying sends his personal data in his name, so it never happens on its own: for one job, show
what will be submitted (which CV, the letter, his answers to the form's questions, each in his
voice as in step 4) and ask. Only
after a clear yes, open the application page in the browser and fill the form from that job's
folder. Logins, passwords and CAPTCHAs are his to do; if a form needs one, hand over. Never apply
through LinkedIn or Indeed - their terms ban automation and accounts get banned: give him the link
and the prepared texts instead. When he confirms it was sent, set the job's status to `applied`
(same SQL, `'applied'`), or he presses Mark applied on the Ready page; a confirmation email in his mailbox marks it
applied within the hour anyway when it names the job (or the company has one job in the radar).

When a job says to apply by email, write that email too: to the address in the posting, the job
title in the subject, the tailored CV and cover letter PDFs attached, and a short body (in his
voice, as in step 4, three short paragraphs at most) that always carries his GitHub (github.com/omarshalabyy1) and portfolio
("Portfolio: https://omarlabs.dev") links. Show it with the rest and send it only after his yes, like a form.

## 6. Prepare an interview - mock interview on request

When he has an interview ("prep me for <company>", "mock interview"), read that job's `notes.md` (questions, STAR
stories, gaps), its `forms.md`, the CV he sent (the PDF in the same folder) and the interview email's notes
(`applications.interview_prep`). Then run a mock interview: one question at a time, waiting for his answer each
time. After each answer give one line of feedback: is it a STAR story, does it end with a result or number from his
CV, is it under two minutes, does it match what the CV he sent says. Mix the posting's technical questions, behavioral
questions and his gaps (from notes.md). End with the three answers to practise again and three questions he can
ask them. Never invent experience for an answer: only what his CV shows.
