"""Your inboxes: the jobs in your job alerts and other emails, read-only over IMAP."""

from __future__ import annotations

import email
import email.policy
import hashlib
import imaplib
import os
import re
from datetime import date, timedelta
from email.utils import parseaddr, parsedate_to_datetime
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from .. import claude, post_job
from ..config import EXTRACT_SECONDS, HOURS_OLD, REMOTE, place_of, role_of
from .base import row, time_left


IMAP_HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
              "yahoo.com": "imap.mail.yahoo.com", "icloud.com": "imap.mail.me.com",
              "outlook.com": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
              "live.com": "outlook.office365.com"}


# Every email is read. One from a job site gives every link titled like one of your roles (any
# LinkedIn email: only its job links); any other email (a recruiter, a newsletter) only its links to
# a job page, so an article such as "10 KPIs Every Data Analyst..." is no job, whatever the subject.
JOB_SENDERS = (r"linkedin|jobalerts|jobs-listings|jobs-noreply|indeed|wuzzuf|bayt|glassdoor|naukrigulf|gulftalent"
               r"|akhtaboot|tanqeeb|forasna|jooble|himalayas|remotive|weworkremotely|wellfound|recruit"
               r"|talent|careers?@|hiring|noreply@workablemail")


# boards that list only remote jobs: their emails give no location, and every job in them is a remote one
REMOTE_BOARDS = r"himalayas|remotive|weworkremotely"


JOB_PAGE = (r"/jobs?/|/careers?/|/vacanc|/positions?/|viewjob|job-?listing|[?&]jk=|greenhouse\.io|lever\.co"
            r"|ashbyhq\.com|workable\.com")


# a link that only says "Learn more" under a job card (Wellfound): the card is the text above it
GENERIC_LINK = r"learn more|view job|see job|view details|more details|apply|apply now|see more"

# LinkedIn's job alert senders: every job in their emails is kept, whatever its title
LINKEDIN_ALERTS = r"(jobalerts-noreply|jobs-listings)@linkedin\.com"

# an email bigger than this carries attachments, not job alerts: skipped, to spare Gmail's daily
# IMAP download allowance (2,500 MB)
MAIL_BYTES = 5_000_000

# A post you forward to your own inbox: subject "job: ...", with any "Fwd:" before it. Its text, link or
# screenshot becomes job rows (post_job); a screenshot over IMAGE_BYTES is not sent, only the text. The email
# may be bigger than MAIL_BYTES (base64 makes a 5 MB image about 6.7 MB).
FORWARD = re.compile(r"\s*(fwd?:\s*)*job:", re.I)
FORWARD_BYTES = 8_000_000
# the header block a mail client puts above a forwarded message: a marker line, then From / Date / Sent / To / Subject lines
FORWARD_MARKER = re.compile(r"-{2,}\s*(?:forwarded message|original message)\s*-{2,}|begin forwarded message:?", re.I)
FORWARD_HEADER = re.compile(r"(?:from|date|sent|to|cc|bcc|reply-to|subject):", re.I)
ADDRESS_LINE = re.compile(r"[^:]*<[^>@\s]+@[^>\s]+>,?|[\w.+-]+@[\w.-]+,?")  # a long To: list wrapped onto lines of its own
IMAGE_BYTES = 5_000_000


def company_of_subject(subject: str) -> str | None:
    """The employer of a "New jobs posted from Capgemini Group" email (jobs2web, an employer's own alerts), or None:
    the subject names it; the email's body does not say it in a place the parser can trust."""
    m = re.match(r"New jobs posted from (.+)", subject.strip(), re.I)
    return m.group(1).strip() if m else None


def strip_forward_header(text: str) -> str:
    """The post without the From / Date / Subject / To block above a forwarded message (Gmail's, Outlook's), so no sender or
    recipient address becomes the apply email or part of a job's description. `text` is non-empty stripped lines."""
    lines, kept, i = text.split("\n"), [], 0

    def header(k: int) -> bool:
        return k < len(lines) and (FORWARD_HEADER.match(lines[k]) is not None or ADDRESS_LINE.fullmatch(lines[k]) is not None)
    while i < len(lines):
        if FORWARD_MARKER.fullmatch(lines[i]) or (lines[i].lower().startswith("from:") and header(i + 1)):
            i += 1
            while header(i):
                i += 1
            continue
        kept.append(lines[i])
        i += 1
    return "\n".join(kept)


def mailboxes(seen: set[str], empty: set[str]) -> list[dict]:
    """Jobs in every email of your inboxes, spam folders and Gmail archive (LinkedIn, Indeed, Wuzzuf, Wellfound,
    Bayt alerts, an employer's email ...), over IMAP and read-only: nothing is marked read, moved or
    deleted, and nothing leaves the laptop. An email already read (its Message-ID in `seen`) is not read again;
    the Message-ID of each email read is added to `empty`, for the caller to remember.

    MAILBOXES in .env: address:app-password[:imap-host], comma-separated; the host is known for
    Gmail, Yahoo, iCloud and Outlook addresses."""
    accounts = [a.strip() for a in os.environ.get("MAILBOXES", "").split(",") if a.strip()]
    if not accounts:
        print("email: no MAILBOXES, skipped")
        return []
    rows = []
    for account in accounts:
        address, password, *host = account.split(":")
        try:
            rows += read_mailbox(address, password.replace(" ", ""),
                                 host[0] if host else IMAP_HOSTS[address.split("@")[-1].lower()], seen, empty)
        except Exception as e:  # one mailbox down is a short day
            print(f"WARNING email {address}: {e!r}"[:300])
    return rows


def own_addresses(address: str) -> set[str]:
    """Every address of MAILBOXES in .env, lower case, and the mailbox being read."""
    accounts = (a.strip() for a in os.environ.get("MAILBOXES", "").split(","))
    return {address.lower(), *(a.split(":")[0].lower() for a in accounts if a)}


def read_mailbox(address: str, password: str, host: str, seen: set[str], empty: set[str]) -> list[dict]:
    rows = []
    with imaplib.IMAP4_SSL(host) as imap:
        imap.login(address, password)
        # the inbox, the spam folder the server flags \Junk, and Gmail's All Mail (\All) for what a filter archived
        folders = imap.list()[1]
        spam, archive = ([re.search(r'"?([^"]*)"?$', line.decode()).group(1) for line in folders if flag in line]
                         for flag in (b"\\Junk", b"\\All"))
        since_day = (date.today() - timedelta(hours=HOURS_OLD)).strftime("%d-%b-%Y")
        for folder in ["INBOX", *spam, *archive]:
            imap.select(f'"{folder}"', readonly=True)
            # All Mail also holds the inbox (read above), sent mail and drafts: none of those again
            only = ["X-GM-RAW", '"-in:inbox -in:sent -in:draft"'] if folder in archive else []
            for uid in imap.uid("search", None, "SINCE", since_day, *only)[1][0].split():
                if time_left(EXTRACT_SECONDS) < 20:  # room left for one more email and the load
                    print(f"email {address}: time budget reached, the rest waits for the next run")
                    return rows
                info, head = imap.uid("fetch", uid, "(RFC822.SIZE BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID DATE)])")[1][0]
                h = email.message_from_bytes(head, policy=email.policy.default)
                message_id = str(h["Message-ID"] or f"{address}/{folder}/{uid.decode()}")
                size = int(re.search(rb"RFC822\.SIZE (\d+)", info).group(1))
                # a "job:" forward is yours only when it sits in the inbox (never spam) and comes from one of your own addresses
                forwarded = (FORWARD.match(str(h["Subject"])) is not None and folder == "INBOX"
                             and parseaddr(str(h["From"]))[1].lower() in own_addresses(address))
                if message_id in seen or str(h["Subject"]).startswith(("Job hunting", "Job radar")) or size > (FORWARD_BYTES if forwarded else MAIL_BYTES):
                    continue  # read before, its own digest, or attachments
                msg = email.message_from_bytes(imap.uid("fetch", uid, "(BODY.PEEK[])")[1][0][1],
                                               policy=email.policy.default)
                if forwarded:
                    found = forwarded_rows(msg, message_id, address, folder, h)
                    if found is None:  # the API refused: not remembered, the next run tries again
                        continue
                    if found:
                        rows += found
                    else:
                        empty.add(message_id)
                    continue
                body = msg.get_body(preferencelist=("html",))
                alert = re.search(LINKEDIN_ALERTS, str(h["From"]), re.I) is not None
                jobs = jobs_in_email(body.get_content(), alert, re.search(REMOTE_BOARDS, str(h["From"]), re.I) is not None) if body else []
                if not re.search(JOB_SENDERS, str(h["From"]), re.I):
                    jobs = [job for job in jobs if re.search(JOB_PAGE, job[3], re.I)]
                # remembered, so the next run does not download it again: an email with no job, and one with jobs too
                # (its jobs may all be stored already from an earlier email, which leaves no posting that names it)
                empty.add(message_id)
                if not jobs:
                    continue
                if employer := company_of_subject(str(h["Subject"])):
                    jobs = [(title, employer, location, url) for title, _, location, url in jobs]
                posted = str(parsedate_to_datetime(str(h["Date"])).date()) if h["Date"] else None
                meta = {"mailbox": address, "folder": folder, "message_id": message_id, "from": str(h["From"]),
                        "subject": str(h["Subject"])}
                for title, company, location, url in jobs:
                    # the place comes from the location or the title in transform, else "Unknown location"
                    rows.append(row("email", None, title, company, location, url, posted,
                                    None, {**meta, "title": title, "company": company, "location": location, "url": url}))
                print(f"email {address} {folder}: {h['Subject']!s:.60} -> {len(jobs)} jobs")
    return rows


def forwarded_rows(msg, message_id: str, address: str, folder: str, h) -> list[dict] | None:
    """The job rows of a post forwarded with subject "job: ...": its text (else its HTML as text) and first PNG or
    JPEG screenshot go to post_job. job_url is the first link in the text, else "forwarded:" and a hash of the text
    (of the screenshot when there is no text), so the same post forwarded twice has one key. [] when the post has
    no job, or the API refused it for good (a 400 that is not about credit); None when the API failed for now, the answer
    was cut off at max_tokens, or Anthropic credit ran out (the caller does not remember the email)."""
    part = msg.get_body(preferencelist=("plain", "html"))
    text = part.get_content() if part else ""
    if part and part.get_content_type() == "text/html":
        soup = BeautifulSoup(text, "html.parser")
        for header in soup.select(".gmail_attr, #divRplyFwdMsg"):  # Gmail's and Outlook's forwarded-message header
            header.decompose()
        text = soup.get_text("\n")
    text = strip_forward_header("\n".join(line.strip() for line in text.splitlines() if line.strip()))
    image = next((p.get_content() for p in msg.walk() if p.get_content_type() in ("image/png", "image/jpeg")), None)
    if image and len(image) > IMAGE_BYTES:
        print(f"email {address}: screenshot over {IMAGE_BYTES // 1_000_000} MB too big, only the text is read")
        image = None
    if not text and not image:
        return []
    link = re.search(r"https?://[^\s<>\"']+", text)
    key = " ".join(text.lower().split()).encode() or image
    post_url = link.group(0).rstrip(".,;:!?)]") if link else "forwarded:" + hashlib.sha1(key).hexdigest()[:16]
    posted = parsedate_to_datetime(str(h["Date"])).date() if h["Date"] else None
    import anthropic  # for its errors; the SDK loads only in a run that calls Claude
    try:
        found = post_job.post_to_rows("forwarded", post_url, text, image, posted)
    except post_job.Truncated:  # the answer was cut off: not known to have no job, so not remembered
        print(f"WARNING email {address}: forwarded post not read, the answer was cut off (too many roles); the next run tries again")
        return None
    except anthropic.APIError as e:
        print(f"WARNING email {address}: forwarded post not read, " + ("out of credit" if claude.out_of_credit(e) else f"{e!r}")[:200])
        # a permanent refusal of this post (a bad image, a post too long) is remembered, or every run would send it again
        return [] if isinstance(e, anthropic.BadRequestError) and not claude.out_of_credit(e) else None
    meta = {"mailbox": address, "folder": folder, "message_id": message_id, "from": str(h["From"]), "subject": str(h["Subject"])}
    for r in found:
        r["payload"] = {**r["payload"], **meta}
    print(f"email {address} {folder}: {h['Subject']!s:.60} -> {len(found)} jobs")
    return found


def jobs_in_email(page: str, alert: bool = False, remote_board: bool = False) -> list[tuple[str, str, str, str]]:
    """(title, company, location, url) of each link in a job email whose words are one of the roles;
    in a LinkedIn alert (alert), each of its job links whatever the title. Every job is a remote one in the email of a
    board that lists only remote jobs (remote_board: Himalayas gives no location) and in an Indeed alert headed "22 new
    Data Engineer jobs (Remote)": its location then says so, which is what transform reads.
    Job alerts put the company and location on the line under the title ("Company · Location");
    a LinkedIn alert puts the whole card in one link: title, "Company · Location", then extras; a
    Wellfound alert puts the card above a "Learn more" link: title, then company."""
    soup = BeautifulSoup(page, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        links.append((a.get_text("\n", strip=True), a["href"]))
        a.replace_with(f"\n@@{len(links) - 1}@@\n")
    lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
    jobs, urls, after_link = [], set(), 0
    remote = remote_board or any(re.fullmatch(r"\d+ new .+ jobs? \(remote\)", line, re.I) for line in lines)
    for i, line in enumerate(lines):
        link = re.fullmatch(r"@@(\d+)@@", line)
        if not link:
            continue
        above, after_link = lines[after_link:i], i + 1  # the text since the previous link
        text, url = links[int(link.group(1))]
        title, _, card = text.partition("\n")
        named = None  # the company, when the card says which line it is
        if re.fullmatch(GENERIC_LINK, title, re.I):  # the card is the text above: its first role line, then the rest
            first = next((k for k, text_line in enumerate(above) if role_of(text_line)), None)
            if first is None:
                continue
            title, card = above[first], "\n".join(above[first + 1:])
        url = canonical_url(url)
        # from LinkedIn only its job pages (not profiles, posts or searches); in its alert, each kept
        # whatever its title: LinkedIn chose it for your alert
        linkedin_job = "linkedin.com/jobs/view/" in url
        if hiring := re.fullmatch(r".+ is hiring for the (.+) job at (.+?)\.?", title):  # LinkedIn's "message the hiring manager"
            title, named, card = hiring.group(1), hiring.group(2), ""
        elif card.split("\n")[0].lower() == "at":  # Workable: title, "at", company, then work mode and place
            named, card = card.split("\n")[1] if "\n" in card else "", "\n".join(card.split("\n")[2:])
        elif not linkedin_job and not role_of(title) and re.search(JOB_PAGE, url, re.I):  # Glassdoor's job link: company, its rating, then the title and the place
            rest = card.split("\n")
            if (k := next((k for k, text_line in enumerate(rest[:2]) if role_of(text_line)), None)) is not None:
                named, title, card = title, rest[k], "\n".join(rest[k + 1:])
        if len(title) > 200:  # a paragraph, not a title: its key would break Neon's 600-character check
            continue
        if not role_of(title, alert=alert and linkedin_job) or url in urls or ("linkedin.com" in url and not linkedin_job):
            continue
        after = card.split("\n")[0] if card else lines[i + 1] if i + 1 < len(lines) else ""
        if (next_link := re.fullmatch(r"@@(\d+)@@", after)):  # the company is a link of its own, unless it is the next job
            text_of_next, href_of_next = links[int(next_link.group(1))]
            after = "" if re.search(JOB_PAGE, href_of_next, re.I) else text_of_next.split("\n")[0]
        if named is None and after and not re.search(r"\w", after):  # only a full stop after it: a link in a sentence ("you applied to <a>Title</a>."), no card
            continue
        urls.add(url)
        company, location = (part.strip(" -") for part in (re.split(r"\s+[·•|–-]\s+", after, maxsplit=1) + [""])[:2])
        if named is not None:  # the card named its company: the place is its first line that is one, else (Glassdoor) the line under the title
            below = card.split("\n") if card else []
            company = named
            location = next((b for b in below if place_of(b)), below[0] if below and re.search(r"\w{3}", below[0]) else "")
        if not location and named is None:  # the location on a line of its own (a place, never a line of the body text): in NaukriGulf's card it is under
            # the company and the "1 - 6 Years" line; with no card it is below the link, and the next card's link ends the search
            for below in (card.split("\n")[1:] if card else lines[i + 2:i + 5]):
                if below.startswith("@@"):
                    break
                if place_of(below):
                    location = below.strip(" -")  # Wuzzuf's "Giza, Egypt - " is followed by its "Posted ..." span
                    break
        if remote and not re.search(REMOTE, location, re.I):
            location = f"{location} (Remote)" if location else "Remote"
        jobs.append((title, company if not role_of(company) else "", location, url))
    return jobs


def canonical_url(url: str) -> str:
    """One link per job: a LinkedIn alert's tracking link as the plain job page, a tracking link
    that carries the job page's address in its path (Wuzzuf's) as that page, and any link without
    its utm_ tracking parameters (which differ from one email to the next)."""
    m = re.search(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", url)
    if m:
        return f"https://www.linkedin.com/jobs/view/{m.group(1)}"
    if inner := re.search(r"/(https?(?::|%3A)%2F%2F[^/&]+)", url, re.I):
        return canonical_url(unquote(inner.group(1)))
    parts = urlsplit(url)
    return urlunsplit(parts._replace(query=urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith("utm_")])))
