"""Every email of every Gmail account in MAILBOXES, whole, in core.mail: All Mail and Spam, read-only (BODY.PEEK: nothing is
marked read, moved or deleted). No keyword picks them: what an email needs from you is written after reading it (by Claude
in a session, from `unreviewed`, saved with `save_review`), and the tracker's Inbox page lists it.

    python -m job_hunting.mail_inbox collect [days]      store the last `days` days (14) of every folder
    python -m job_hunting.mail_inbox export FILE         the emails not read yet, one JSON per line
    python -m job_hunting.mail_inbox import FILE         what each needs from you, one JSON per line (mailbox, message_id, action, urgency, due)
"""
from __future__ import annotations

import email
import email.policy
import hashlib
import imaplib
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from .applications import accounts, clean
from .db import connect

# mail about tools, code, rides and courses is not about a job: its action goes under "Other" in the Inbox
NOT_JOB = re.compile(r"anthropic|github|vercel|apify|neon\.tech|didi|clay|vibe prospecting|explorium|datapill|fennec|notion|grok|cloudflare|"
                     r"google|dmarc|hevy|skool|udemy|grammarly|openrouter|brevo|dribbble|cheaperinference|reddit|postman|job-hunting|job-radar|client-radar", re.I)


def topic_of(sender: str, subject: str) -> str:
    """'other' for a tool, code or service mail; 'job' for the rest: the Inbox's To do lists job, interview and assessment mail only."""
    return "other" if NOT_JOB.search(f"{sender} {subject}") else "job"


FOLDERS = {"All Mail": '"[Gmail]/All Mail"', "Spam": '"[Gmail]/Spam"'}
BODY_CHARS = 40_000  # a whole email; only a pasted newsletter is longer


def body_with_links(msg) -> str:
    """The email's text, each link as 'text (url)': the form or test link is what you act on."""
    part = msg.get_body(preferencelist=("html", "plain"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["style", "script", "head"]):
            tag.decompose()
        for a in soup.find_all("a", href=True):
            if a["href"].startswith("http"):
                a.replace_with(f"{a.get_text(' ', strip=True) or 'link'} ({a['href']})")
        text = soup.get_text(" ")
    return " ".join(text.split())[:BODY_CHARS]


def parse(raw: bytes, mailbox: str, folder: str) -> dict | None:
    """One email as a core.mail row; None for the radar's own digests (they are not mail to you)."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    subject = clean(str(msg["Subject"] or ""))
    if subject.startswith(("Job hunting", "Job radar")):
        return None
    try:
        received = parsedate_to_datetime(str(msg["Date"]))
        received = received if received.tzinfo else received.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        received = datetime.now(timezone.utc)
    message_id = str(msg["Message-ID"] or "").strip() or "sha1:" + hashlib.sha1(raw[:20_000]).hexdigest()
    return {"mailbox": mailbox, "message_id": message_id, "folder": folder, "received_at": received,
            "sender": clean(str(msg["From"] or "")), "subject": subject, "body": body_with_links(msg)}


def store(conn, mails: list[dict]) -> int:
    """Insert the emails not stored yet (a mailbox's message id is one row, whichever folder it is read from); returns how many."""
    new = 0
    for m in mails:
        new += conn.execute(
            "INSERT INTO core.mail (mailbox, message_id, folder, received_at, sender, subject, body)"
            " VALUES (%(mailbox)s, %(message_id)s, %(folder)s, %(received_at)s, %(sender)s, %(subject)s, %(body)s)"
            " ON CONFLICT (mailbox, message_id) DO NOTHING", m).rowcount
    return new


IMAP_SECONDS = 60  # a socket that says nothing for this long is an error, not a hang that eats the step's 900 s


def read_mailbox(user: str, password: str, since: str) -> tuple[dict, int, list[str]]:
    """({message id: mail} of every folder, emails that could not be read, warnings) of one mailbox, read-only (BODY.PEEK).
    A folder that will not open or one email that will not read is counted and the rest goes on; a login or connection
    error is raised, for collect to say and go on with the next mailbox."""
    found, unreadable, warnings = {}, 0, []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=IMAP_SECONDS) as imap:
        imap.login(user, password)
        for folder, name in FOLDERS.items():
            if imap.select(name, readonly=True)[0] != "OK":
                warnings.append(f"WARNING mail_inbox: {user}: folder {folder} could not be opened")
                continue
            for uid in imap.uid("search", None, "SINCE", since)[1][0].split():
                try:
                    typ, data = imap.uid("fetch", uid, "(BODY.PEEK[])")
                    if typ == "OK" and data and isinstance(data[0], tuple):
                        if mail := parse(data[0][1], user, folder):
                            found.setdefault(mail["message_id"], mail)
                    else:
                        unreadable += 1
                except (imaplib.IMAP4.error, ValueError, TypeError, UnicodeError):  # one bad email, not a lost mailbox
                    unreadable += 1
    return found, unreadable, warnings


def collect(conn, days: int = 14) -> None:
    """Every mailbox, one after the other: a mailbox that fails (wrong app password, a dropped connection) is a WARNING and the
    others are still read; each mailbox's emails are committed as soon as they are read. Every mailbox failing, or none
    configured, fails the step. The last line is the total, which is what the run log keeps."""
    since = (date.today() - timedelta(days=days)).strftime("%d-%b-%Y")
    boxes = accounts()
    if not boxes:
        raise RuntimeError("mail_inbox: no Gmail account in MAILBOXES (or GMAIL_USER) in .env; no mail was read")
    failed, read, new = [], 0, 0
    for user, password in boxes.items():
        try:
            found, unreadable, warnings = read_mailbox(user, password, since)
        except (imaplib.IMAP4.error, OSError) as e:  # login refused, timeout, reset: this mailbox only
            print(f"WARNING mail_inbox: {user}: not read ({type(e).__name__}: {e})"[:300])
            failed.append(user)
            continue
        for line in warnings:
            print(line)
        added = store(conn, list(found.values()))
        conn.commit()
        read, new = read + len(found), new + added
        print(f"mail_inbox: {user}: {len(found)} emails read, {added} new" + (f", {unreadable} unreadable" if unreadable else ""))
        if unreadable:
            print(f"WARNING mail_inbox: {user}: {unreadable} email(s) could not be read")
    if len(failed) == len(boxes):
        raise RuntimeError(f"mail_inbox: every mailbox failed ({', '.join(failed)}); check the app passwords in MAILBOXES")
    print(f"mail_inbox: {len(boxes) - len(failed)} of {len(boxes)} mailboxes, {read} emails read, {new} new")


def unreviewed(conn) -> list[dict]:
    """The emails not read for what they need from you yet, oldest first."""
    cur = conn.execute("SELECT mailbox, message_id, folder, received_at, sender, subject, body FROM core.mail"
                       " WHERE reviewed_at IS NULL ORDER BY received_at, mailbox, message_id")
    return [dict(zip(("mailbox", "message_id", "folder", "received_at", "sender", "subject", "body"), row)) for row in cur.fetchall()]


def save_review(conn, results: list[dict]) -> int:
    """Save what each email needs from you: action (empty or None: nothing needed), urgency, due (YYYY-MM-DD or None)."""
    for r in results:
        conn.execute("UPDATE core.mail SET action = nullif(trim(%s), ''), urgency = %s, due = %s, reviewed_at = now(),"
                     " topic = CASE WHEN sender ~* %s OR subject ~* %s THEN 'other' ELSE 'job' END"
                     " WHERE mailbox = %s AND message_id = %s",
                     (r.get("action"), r.get("urgency"), r.get("due"), NOT_JOB.pattern, NOT_JOB.pattern, r["mailbox"], r["message_id"]))
    return len(results)


def set_done(conn, mailbox: str, message_id: str) -> None:
    """You did what the email asked: the Inbox page's Done button."""
    conn.execute("UPDATE core.mail SET done = true WHERE mailbox = %s AND message_id = %s", (mailbox, message_id))


def main() -> None:
    command, *rest = sys.argv[1:] or ["collect"]
    with connect() as conn:
        if command == "collect":
            collect(conn, int(rest[0]) if rest else 14)
        elif command == "export":
            with open(rest[0], "w", encoding="utf-8") as out:
                for m in unreviewed(conn):
                    out.write(json.dumps({**m, "received_at": m["received_at"].isoformat()}, ensure_ascii=False) + "\n")
        elif command == "import":
            results = [json.loads(line) for line in open(rest[0], encoding="utf-8") if line.strip()]
            print(f"mail_inbox: {save_review(conn, results)} emails reviewed")
        else:
            raise SystemExit(__doc__)
        conn.commit()


if __name__ == "__main__":
    main()
