"""scripts/read_emails.py: sender split and link extraction, no database."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location("read_emails", Path(__file__).resolve().parent.parent / "scripts" / "read_emails.py")
read_emails = importlib.util.module_from_spec(spec)
spec.loader.exec_module(read_emails)


def test_parse_sender():
    assert read_emails.parse_sender('"Ana B" <Jobs@Acme.COM>') == {"name": "Ana B", "address": "jobs@acme.com", "domain": "acme.com"}
    assert read_emails.parse_sender("") == {"name": "", "address": "", "domain": ""}


def test_extract_links_labelled_bare_and_deduped():
    body = "Apply here (https://a.com/x?id=1) or read https://b.com/y. Again Apply here (https://a.com/x?id=1)"
    assert read_emails.extract_links(body) == [
        {"label": "Apply here", "url": "https://a.com/x?id=1"},
        {"label": "", "url": "https://b.com/y"},
    ]


def test_record_flags_truncated_and_is_deterministic():
    row = ("m", "id1", "INBOX", datetime(2026, 11, 1, tzinfo=timezone.utc), "A <a@b.co>", "Hi", "x" * 10, "job")
    assert read_emails.record(row, 10)["truncated"] is True
    assert read_emails.record(row, 11) == read_emails.record(row, 11)
