"""Read every email stored in core.mail in full: sender (name, address, domain), subject, date, mailbox, folder,
the whole body and every link (label + url). Read-only, deterministic: the same rows give the same file byte for byte
(rows ordered by received_at, message_id; links in order of first appearance, no duplicates).

    python scripts/read_emails.py                         every email -> output/reviews/emails-<day>.jsonl
    python scripts/read_emails.py --days 7 --topic job    only the last 7 days, only topic 'job'
    python scripts/read_emails.py --sender wuzzuf --show  also print each matching email in full
Filters: --unreviewed, --days N, --since YYYY-MM-DD, --topic, --mailbox, --folder, --sender (substring), --limit N, --out PATH.
The body is what collect_inbox stored (links already inline as 'label (url)'); a body at the storage cap is flagged
"truncated": true.
"""
import argparse
import json
import re
import sys
from datetime import date
from email.utils import parseaddr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

URL = re.compile(r"https?://[^\s)<>\"']+")
LABELLED = re.compile(r"([^()]{0,80}?)\s*\((https?://[^\s)]+)\)")


def parse_sender(raw: str) -> dict:
    name, address = parseaddr(raw)
    address = address.lower()
    return {"name": name, "address": address, "domain": address.rpartition("@")[2]}


def extract_links(body: str) -> list[dict]:
    """Every link once, in order of first appearance; label is the text collect_inbox put before the url."""
    labels = {}
    for label, url in LABELLED.findall(body):
        labels.setdefault(url, label.strip().split("  ")[-1])
    links, seen = [], set()
    for url in URL.findall(body):
        url = url.rstrip(".,;")
        if url not in seen:
            seen.add(url)
            links.append({"label": labels.get(url, ""), "url": url})
    return links


def record(row: tuple, cap: int) -> dict:
    mailbox, message_id, folder, received_at, sender, subject, body, topic = row
    return {"mailbox": mailbox, "message_id": message_id, "folder": folder, "topic": topic,
            "received_at": received_at.isoformat(), "sender": parse_sender(sender), "sender_raw": sender,
            "subject": subject, "body": body, "truncated": len(body) >= cap, "links": extract_links(body)}


def main() -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from job_hunting.config import OUTPUT
    from job_hunting.db import connect
    from job_hunting.mail_inbox import BODY_CHARS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int)
    ap.add_argument("--since")
    ap.add_argument("--topic")
    ap.add_argument("--mailbox")
    ap.add_argument("--folder")
    ap.add_argument("--sender")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--unreviewed", action="store_true", help="only mails Claude has not reviewed yet (reviewed_at is null)")
    a = ap.parse_args()

    where, args = [], {}
    if a.unreviewed:
        where.append("reviewed_at IS NULL")
    if a.days is not None:
        where.append("received_at >= now() - make_interval(days => %(days)s)")
        args["days"] = a.days
    if a.since:
        where.append("received_at >= %(since)s")
        args["since"] = a.since
    for col in ("topic", "mailbox", "folder"):
        if getattr(a, col):
            where.append(f"{col} = %({col})s")
            args[col] = getattr(a, col)
    if a.sender:
        where.append("sender ILIKE %(sender)s")
        args["sender"] = f"%{a.sender}%"
    sql = ("SELECT mailbox, message_id, folder, received_at, sender, subject, body, topic FROM core.mail"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY received_at, message_id"
           + (f" LIMIT {int(a.limit)}" if a.limit else ""))
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()

    records = [record(r, BODY_CHARS) for r in rows]
    out = Path(a.out) if a.out else OUTPUT / "reviews" / f"emails-{date.today()}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records), encoding="utf-8")

    if a.show:
        for r in records:
            s = r["sender"]
            print(f"{'=' * 80}\n{r['received_at']}  [{r['mailbox']} / {r['folder']} / {r['topic']}]\n"
                  f"From: {s['name']} <{s['address']}>\nSubject: {r['subject']}\n\n{r['body']}\n")
            for link in r["links"]:
                print(f"  link: {link['label']} -> {link['url']}")
    senders = {r["sender"]["address"] for r in records}
    print(f"{len(records)} emails, {sum(len(r['links']) for r in records)} links, {len(senders)} senders, "
          f"{sum(r['truncated'] for r in records)} truncated -> {out}")


if __name__ == "__main__":
    main()
