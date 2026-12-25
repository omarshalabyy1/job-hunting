# Tailoring and writing in his voice

## 4. Tailor what he picks

One folder per job: `E:\job-hunting\output\applications\<YYYY-MM-DD>\<company>-<title>\` (lowercase, dashes),
holding:

- `cv.md` - his CV rewritten for this job: reorder, reword and cut what is true, and use the job's
  own words where his CV backs them. Never invent an employer, title, date, degree, skill or
  number - a CV that claims what he can't show loses the interview. One to two pages.
  Never put a photo on a CV, for any country.
  Layout: an exact copy of his two reference CVs' layout (two PDFs on his Desktop, used with their
  owners' permission; the full spec is the omar-brand skill's `references/cv-look.md`); the content
  is always his own, never theirs. In short: one column, A4, plain
  sans-serif (Calibri-like, about 10 pt), narrow margins, no photo, icons or graphics, so ATS reads
  it. Header centred: his name large and bold in navy, a "Role | Specialty" line under it, then one
  contact line ("Cairo, Egypt", phone, email, github.com/omarshalabyy1,
  "Portfolio: omarlabs.dev") separated by " • ". omarlabs.dev always carries the "Portfolio:" label.
  Every link is short and clickable in the PDF (email as mailto, a project repo shown as "GitHub").
  His fixed CV facts (each job's place and dates) are in the same `cv-look.md`; they beat `core.cv`.
  Section headings in bold navy capitals with a full-width navy rule under them, in this order:
  Professional Summary (4-5 lines), Core Skills (groups, each a bold "Label:" then a comma list),
  Professional Experience, Projects, Education, Certifications, Additional (languages). Each role:
  bold title, " — " company | city in grey, dates right-aligned with the length in brackets
  ("Sep 2025 – Present (1 yr)"), then 3-5 bullets that start with a verb and end with a result or
  number. Each project the same, plus an italic "Technologies:" line under its bullets.
- `cover-letter.md` - one page in his own cover letter voice, the `cover_letter_md` rule in
  `job_hunting/tailor.py` (it wins over the voice below for letters): "Dear <Company> Hiring Team,",
  formal corporate English that stays diplomatic and appreciative, about 200 words in 4 short
  paragraphs (interest and background, Bosch Car Service, the real work at Null Labs, thanks).
- `notes.md` - the grade, the gaps and how to address them, three likely interview questions
  with answers drawn from his experience, three STAR stories (Situation, Task, Action, Result) from his CV
  for this job, and a "Review" part: what the second Claude pass changed and the job's keywords his CV cannot show.
- `forms.md` - ready answers to the usual form questions (why this company, why this role, a short summary,
  and any question the posting asks); salary, notice period and work authorization come from
  `application-answers.md` only.

The tailor step drafts, then a second Claude call reviews the draft against the job and his CV (removes any claim
the CV does not back, adds the posting's keywords the CV backs), so an applicant tracking system (ATS) finds them.
The PDF check also fails a CV whose section headings are missing from the PDF's text (an ATS could not read it).

Every email, DM, LinkedIn note, cover letter and application-form answer drafted here (and the
interview answers in `notes.md`) is written in his voice. Load and apply three skills, in this order:
`omar-brand` (his voice, tone and banned words; its truth files win), `copywriting` (open with what he
can do for them, back each claim with a fact from his CV, end with a clear ask), then `humanizer` (it
strips AI tells, wording only, never the facts). Cover letters, CVs, emails and DMs never mention a
gap or something he hasn't done: they are confident and lead with his strengths, impact and
achievements (numbers only from his CV). Gaps, and how to address them, go only in `notes.md`.
These are drafts: each one is sent only after his yes for that message.

Cover letters and form answers follow the technique he approved on 2026-11-09:
1. Facts first. Take each claim from his CV, the tailor rules' fixed facts or the repo itself; never
   claim a tool he did not use (Argus has no embeddings or vector database: an embeddings answer
   cites job-hunting's `embed.py`). Flag a real gap to him in chat, never in the letter.
2. Shape and voice. A cover letter follows `cover_letter_md` in `job_hunting/tailor.py` ("Dear <Company>
   Hiring Team,", formal and diplomatic, about 200 words); skip copywriting's opener and closing ask
   for letters. Show the real Null Labs work, never a vague line.
3. Humanize. Run `humanizer` last: no dashes joining clauses, no "not X but Y", no staged opener, no
   one-line closer, no forced triples; wording only, never a new fact.
4. Check. Count a form answer with a limit (`wc -m`), and render a letter with `letter_html` and
   `pdf_of`; `pdf_problems` must be empty and the PDF one page. Send him the file.

He wants files to send: the tailor step already prints the one-page PDFs. For a job he picks here (it needs a
description in core.job), draft it the same way, with the same checks, in the airflow container:

```bash
MSYS_NO_PATHCONV=1 docker exec -w /opt/job-hunting job-hunting-airflow-1 /opt/job-hunting-venv/bin/python -c "from job_hunting.db import connect; from job_hunting.tailor import tailor_job; c = connect(); print(tailor_job(c, <job_id>))"
```

It overwrites a draft already in today's folder for that job. Open the PDFs before sending (one page, every link).
Or build the PDF from cv.html, or Word (the docx skill). A coding test, interview or other date in a job's emails goes
in his deadlines, shown on the Today page:
`INSERT INTO core.deadline (job_id, what, due, note) VALUES (<job_id or NULL>, '<what>', '<YYYY-MM-DD>', '<note>');`

Mark each one saved in the tracker, so it shows there:
`INSERT INTO core.application (job_id, status, note) VALUES (<job_id>, 'saved', 'tailored <date>')
ON CONFLICT (job_id) DO UPDATE SET status = 'saved', note = EXCLUDED.note, updated_at = now();`
