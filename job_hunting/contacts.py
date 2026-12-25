"""find_contacts: who to write to about the jobs Claude scored MIN_SCORE or more, added to data/contacts.csv (the
tracker's Contacts tab). Free, from what the run already collected: the address a posting names (core.job.apply_email,
side Email) and the person who posted it, when the board says (a LinkedIn actor's recruiterName, side Recruiting, no
address). Then, for up to LOOKUPS_PER_RUN posters not asked about yet, the email finders: Hunter, then Enrow through
Firecrawl, each with every key of HUNTER_API_KEYS or FIRECRAWL_API_KEYS in .env (comma-separated). As apify picks its
account, the Hunter key with the most credits left goes first (its account call is free); a key that is refused (used
up, over its rate) hands over to the next. No key, no lookup. Nothing is sent, and neither side is
one outreach_send writes to. Rows are only added, and an address found fills its own row."""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

import requests

from .applications import name_key
from .config import ROOT

CONTACTS = ROOT / "data" / "contacts.csv"
COLUMNS = ["company", "side", "name", "title", "location", "linkedin", "email", "why"]
MIN_SCORE = 7
LOOKUPS_PER_RUN = 10  # people the finders are asked about in one run: the free credits are few
LOOKED_UP = "Looked up:"  # in a row's why once asked, found or not: nobody is asked about twice
# mailboxes a posting names for something other than applying
NOT_HIRING = re.compile(r"^(privacy|dpo|gdpr|accommodation|accessibility|support|security|legal|abuse)", re.I)
JOBS = ("SELECT s.title, s.company, s.location, s.job_url, j.apply_email FROM mart.job_status s JOIN core.job j USING (job_id)"
        " WHERE s.score >= %s AND s.status IN ('new', 'saved', 'applied') AND s.restriction IS NULL ORDER BY s.job_id")
POSTERS = ("SELECT title, company, payload->>'recruiterName', payload->>'recruiterUrl' FROM raw.job_posting"
           " WHERE payload->>'recruiterName' <> '' ORDER BY posting_id")


def found(jobs: list[tuple], posters: list[tuple]) -> list[dict]:
    """A contacts.csv row for each job's posting address and each job's poster."""
    by_job = {(name_key(title), name_key(company)): (name, link) for title, company, name, link in posters}
    rows = []
    for title, company, location, url, email in jobs:
        job = {"company": company, "location": location}
        if email and not NOT_HIRING.match(email):
            rows.append({**job, "side": "Email", "email": email, "why": f"Address in the job posting. {title}: {url}"})
        name, link = by_job.get((name_key(title), name_key(company)), (None, None))
        if name:
            rows.append({**job, "side": "Recruiting", "name": name, "linkedin": link or "",
                         "why": f"Posted the job. {title}: {url}"})
    return rows


def key(row: dict) -> str | tuple[str, str]:
    """One address once, whatever the company; a person with no address once per company."""
    return (row.get("email") or "").strip().lower() or (name_key(row.get("company")), (row.get("name") or "").strip().lower())


def add(path: Path, rows: list[dict]) -> int:
    """Append the rows whose address or person is not in the file yet; how many were added."""
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    old = list(csv.DictReader(text.splitlines(keepends=True)))
    seen = {key(row) for row in old} | {(name_key(r.get("company")), (r.get("name") or "").strip().lower()) for r in old}
    new = []
    for row in rows:
        if key(row) not in seen:
            seen.add(key(row))
            new.append(row)
    if new:
        columns = next(csv.reader(text.splitlines()), None) or COLUMNS
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns, restval="", extrasaction="ignore", lineterminator="\n")
            if not text:
                writer.writeheader()
            elif not text.endswith("\n"):
                f.write("\n")
            writer.writerows(new)
    return len(new)


class Refused(Exception):
    """A key with nothing left, or one the finder will not take: the next key is tried."""


class OptedOut(Exception):
    """Hunter's 451: the person asked not to have their data processed, so no finder is asked about them."""


def credits_left(key: str) -> float:
    """What this Hunter key has left this period; -1 when its account cannot be read (a wrong or deleted key)."""
    r = requests.get("https://api.hunter.io/v2/account", headers={"X-API-KEY": key}, timeout=30)
    if r.status_code != 200:
        return -1
    asked = r.json()["data"]["requests"]
    return float((asked.get("credits") or asked["searches"])["remaining"])  # one pool of credits, or one for searches


def hunter(key: str, name: str, company: str) -> tuple[str, str]:
    """(address or "", how sure it is), from Hunter's email finder; a miss costs no credit."""
    r = requests.get("https://api.hunter.io/v2/email-finder", headers={"X-API-KEY": key},
                     params={"full_name": name, "company": company}, timeout=30)
    if r.status_code in (401, 403, 429):
        raise Refused(r.status_code)
    if r.status_code == 451:
        raise OptedOut
    if r.status_code == 400 and r.json()["errors"][0]["id"].startswith("invalid_"):  # a name it cannot search
        return "", ""
    r.raise_for_status()  # any other 400 is our request: a warning, and the person is asked again
    data = r.json()["data"]
    sure = [(data.get("verification") or {}).get("status"), f"score {data.get('score')}", data.get("domain")]
    return data.get("email") or "", ", ".join(x for x in sure if x)  # the domain shows a wrong company at a glance


def enrow(key: str, name: str, company: str) -> tuple[str, str]:
    """The same from Enrow, run through Firecrawl's Alexandria (4 credits for an address, none for a miss)."""
    call = {"provider": "enrow", "capability": "people/email-find", "options": {"fullname": name, "company_name": company}}
    r = requests.post("https://api.firecrawl.dev/v2/scrape", headers={"Authorization": f"Bearer {key}"},
                      json={"alexandria": call}, timeout=150)
    if r.status_code in (401, 402, 403, 429):
        raise Refused(r.status_code)
    r.raise_for_status()
    item = r.json()["data"]["alexandria"][0]
    if "error" in item:
        raise ValueError(item["error"].get("code"))
    data = item["data"]  # qualification valid or invalid; "records" beside it is a count, not the records
    return (data.get("email") or "" if data["qualification"] == "valid" else ""), "valid"


FINDERS = (("Hunter", "HUNTER_API_KEYS", hunter), ("Enrow", "FIRECRAWL_API_KEYS", enrow))


def keys(variable: str) -> list[str]:
    return [k.strip() for k in os.environ.get(variable, "").split(",") if k.strip()]


def usable() -> dict[str, list[str]]:
    """The keys to try in this run, per finder: Hunter's by the credits left, most first, without the spent ones."""
    pool = {variable: keys(variable) for _, variable, _ in FINDERS}
    left = {}
    for n, key in enumerate(pool["HUNTER_API_KEYS"], 1):
        try:
            left[key] = credits_left(key)
        except (requests.RequestException, KeyError, TypeError, ValueError):
            left[key] = -1
        if left[key] < 0:
            print(f"WARNING find_contacts: Hunter key {n}'s account could not be read: wrong key, or Hunter is down")
    pool["HUNTER_API_KEYS"] = sorted((k for k in left if left[k] >= 1), key=left.get, reverse=True)
    return pool


def look_up(name: str, company: str, pool: dict[str, list[str]]) -> tuple[str, str] | None:
    """(address or "", what answered) for a person. A miss is an answer only when every finder with a key gave one:
    else None, and the next run asks again (a miss is free). A refused key is taken out of the pool."""
    asked = []
    for finder, variable, ask in FINDERS:
        while pool.get(variable):
            try:
                email, sure = ask(pool[variable][0], name, company)
            except Refused as e:
                pool[variable].pop(0)
                print(f"find_contacts: {finder} refused a key (HTTP {e}), trying the next")
                continue
            except OptedOut:
                return "", f"{finder}: this person asked not to be looked up"
            except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as e:
                print(f"WARNING find_contacts: {finder} did not answer ({type(e).__name__})")
                break
            if email:
                return email, f"{finder} ({sure})"
            asked.append(finder)
            break
    set_up = [finder for finder, variable, _ in FINDERS if keys(variable)]
    return ("", f"none found by {', '.join(asked)}") if asked and asked == set_up else None


def fill(path: Path) -> tuple[int, int]:
    """Ask the finders for the posters this step added and has not asked about: (people asked, addresses found)."""
    if not path.exists() or not any(keys(variable) for _, variable, _ in FINDERS):
        return 0, 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows, columns = list(reader), reader.fieldnames
    todo = [r for r in rows if r["side"] == "Recruiting" and not r["email"] and r["why"].startswith("Posted the job.")
            and LOOKED_UP not in r["why"]][:LOOKUPS_PER_RUN]
    asked, found_now, pool = 0, 0, usable() if todo else {}
    for row in todo:
        if (answer := look_up(row["name"], row["company"], pool)) is None:
            continue
        row["email"], note = answer
        row["why"] += f" {LOOKED_UP} {note}."
        asked, found_now = asked + 1, found_now + bool(row["email"])
        # saved after each answer, so a run stopped by its timeout keeps the paid ones; whole, then swapped in
        new = path.with_suffix(".tmp")
        with new.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        new.replace(path)
    return asked, found_now


def find_contacts(conn) -> None:
    rows = found(conn.execute(JOBS, (MIN_SCORE,)).fetchall(), conn.execute(POSTERS).fetchall())
    added = add(CONTACTS, rows)
    print(f"find_contacts: {added} new in data/contacts.csv, {len(rows)} found for jobs scored {MIN_SCORE}+"
          f" ({sum(1 for r in rows if r['side'] == 'Email')} posting addresses,"
          f" {sum(1 for r in rows if r['side'] == 'Recruiting')} people who posted a job)")
    asked, addresses = fill(CONTACTS)
    print(f"find_contacts: finders asked about {asked} people, {addresses} addresses found"
          if any(keys(variable) for _, variable, _ in FINDERS) else
          "find_contacts: no HUNTER_API_KEYS or FIRECRAWL_API_KEYS in .env, finders skipped")
