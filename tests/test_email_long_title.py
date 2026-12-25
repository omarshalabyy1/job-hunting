"""A paragraph of an alert email is never a job title (job 917666: a 914-character key broke publish's check)."""
from job_hunting.sources.inbox import jobs_in_email

PARAGRAPH = "Data Engineer " + "who builds healthcare interoperability platforms for EHR data migration " * 6


def test_a_paragraph_link_text_is_not_a_job():
    page = f'<a href="https://example.com/jobs/view/1">{PARAGRAPH}</a><div>Acme · Cairo, Egypt</div>'
    assert jobs_in_email(page) == []


def test_a_normal_title_still_parses():
    page = '<a href="https://example.com/jobs/view/1">Data Engineer</a><div>Acme · Cairo, Egypt</div>'
    assert [j[0] for j in jobs_in_email(page)] == ["Data Engineer"]
