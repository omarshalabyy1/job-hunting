import pytest

from job_hunting.apply_email import apply_email


@pytest.mark.parametrize("text, expected", [
    ("Send your CV to joinus@brandly.io", "joinus@brandly.io"),
    ("contact noreply@x.com or hr@x.com", "hr@x.com"),
    ("logo@2x.png", None),
    (None, None),
    ("", None),
    ("ابعت السي في على hr@company.com", "hr@company.com"),
    ("write to jobs@acme.co.uk.", "jobs@acme.co.uk"),
    ("name@example.com, then careers@real.org", "careers@real.org"),
])
def test_the_first_real_address_in_the_text(text, expected):
    assert apply_email(text) == expected


@pytest.mark.parametrize("address", [
    "jobalerts-noreply@linkedin.com", "careers.noreply@x.com", "no.reply@x.com", "do_not_reply@x.com", "donotreply@x.com",
    "no-reply@x.com"])
def test_a_no_reply_mailbox_is_never_the_address(address):
    assert apply_email(f"Mail {address} or hr@x.com") == "hr@x.com"
