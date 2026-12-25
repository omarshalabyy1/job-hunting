"""Data engineering titles the role rule missed in alert emails (2026-12-10), and the Wuzzuf "similar jobs" email's two parse defects."""
import pytest

from job_hunting.config import role_of
from job_hunting.sources.inbox import jobs_in_email

ENGINEER = role_of("Data Engineer")


@pytest.mark.parametrize("title", [
    "Senior Kafka / Data Streaming Engineer",
    "Data Streaming Engineer",
    "Data Automation Engineer",
    "Data Management Engineer",
])
def test_data_engineering_titles_are_the_data_engineer_role(title):
    assert role_of(title) == ENGINEER


@pytest.mark.parametrize("title", ["Data Scientist", "Machine Learning Engineer", "Data Privacy Manager - PDPL", "Data Management Manager"])
def test_titles_that_are_not_yours_stay_out(title):
    assert role_of(title) is None


# Wuzzuf's "jobs similar to your application" email: the job you applied to sits in a sentence ("... applied to <a>Title</a>."),
# then each similar job is a card: title link, then "Company - " and "Place - " and "Posted ..." in separate spans.
WUZZUF = """
<p>Hope this email finds you well, I noticed that you just applied to
<a href="https://wuzzuf.net/jobs/p/aaa-appsheet-developer-data-visualization-specialist-cairo-egypt"><b>Data Analyst</b></a>.
To increase your chances, add a short video <a href="https://wuzzuf.net/profile#video"><b>here</b></a>.</p>
<p><a href="https://wuzzuf.net/jobs/p/bbb-data-modeler-lead-gb-corp-giza-egypt?l=sije">Data Modeler Lead</a></p>
<p class="company-info"><b>GB Corp - </b><span>Giza, Egypt - </span><span>Posted 7 days ago</span></p>
"""


def test_the_job_you_applied_to_in_a_sentence_is_not_a_card_with_company_dot():
    jobs = jobs_in_email(WUZZUF)
    assert [j[0] for j in jobs] == ["Data Modeler Lead"]


def test_a_cards_location_has_no_trailing_dash():
    (title, company, location, _), = jobs_in_email(WUZZUF)
    assert (company, location) == ("GB Corp", "Giza, Egypt")
