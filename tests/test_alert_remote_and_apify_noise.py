"""2026-12-10 audit of what transform drops: a remote Egypt job in an Indeed "(Remote)" alert (location "مصر"), the jobs in a remote
board's email (Himalayas, Remotive, We Work Remotely: no location), two reporting titles, and the Apify LinkedIn boards' noise."""
import re

import pytest

from job_hunting.config import in_reach, place_of, role_of
from job_hunting.sources import apify
from job_hunting.sources.inbox import REMOTE_BOARDS, jobs_in_email
from test_social import fake_run, settings


# --- "مصر" is Egypt -----------------------------------------------------------------------------------------------------------

def test_the_arabic_word_for_egypt_is_egypt():
    assert place_of("مصر") == "Egypt"
    assert in_reach("Egypt", "مصر", "Data Engineer")  # no city named: kept, as for "Egypt"


# --- an Indeed alert for remote jobs ------------------------------------------------------------------------------------------

def indeed(header: str) -> str:
    return (f"<h1>{header}</h1><p>These jobs match your saved job alert</p>"
            '<a href="https://eg.indeed.com/rc/clk/dl?jk=6cb7c44091d9ef68&from=ja"><b>Pharmaceutical Data Specialist / Data Quality Specialist</b></a>'
            "<div>Emerging Pharma Tech</div><div>مصر</div><div>EGP 20,000 - EGP 50,000 a month</div><div>Easily apply</div>")


def test_a_job_in_an_indeed_remote_alert_is_a_remote_job():
    (title, company, location, url), = jobs_in_email(indeed("22 new Data Engineer jobs (Remote)"))
    assert (company, place_of(location)) == ("Emerging Pharma Tech", "Egypt")
    assert in_reach(place_of(location), location, title)  # remote, so in reach wherever it is


def test_a_job_in_an_indeed_alert_for_a_city_keeps_its_location():
    (_, _, location, _), = jobs_in_email(indeed("19 new Data Engineer jobs in Cairo, Egypt"))
    assert location == "مصر"


# --- a remote board's email has no location: its jobs are remote ---------------------------------------------------------------

HIMALAYAS = ('<a href="https://himalayas.app/job/email?alert_id=1&job_id=2&pos=1">Oracle Analytics Specialist (FDI / OAC)</a>'
             "<div>BlackStone eIT</div><div>Posted in English</div>")


def test_a_job_in_a_remote_boards_email_is_remote():
    (_, company, location, _), = jobs_in_email(HIMALAYAS, remote_board=True)
    assert company == "BlackStone eIT" and in_reach(place_of(location) or "Unknown location", location, "Oracle Analytics Specialist")


def test_the_same_email_from_any_other_sender_has_no_location():
    (_, _, location, _), = jobs_in_email(HIMALAYAS)
    assert location == ""


@pytest.mark.parametrize("sender, remote", [("Himalayas <hi@himalayas.app>", True), ("Remotive <jobs@remotive.com>", True),
                                            ("We Work Remotely <no-reply@weworkremotely.com>", True),
                                            ("Indeed <donotreply@jobalert.indeed.com>", False), ("Wuzzuf <jobs@wuzzuf.net>", False)])
def test_which_senders_are_remote_boards(sender, remote):
    assert (re.search(REMOTE_BOARDS, sender, re.I) is not None) is remote


# --- reporting titles ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("title", ["Senior Reporting Solutions Specialist (VOIS)", "Sales Reporting & Decision Support Senior Specialist"])
def test_reporting_titles_the_rule_missed_are_yours(title):
    assert role_of(title) is not None


@pytest.mark.parametrize("title", ["Paid Media Reporting Coordinator", "Financial Reporting Accountant", "Supply Chain Analyst"])
def test_other_reporting_and_analyst_titles_stay_out(title):
    assert role_of(title) is None


# --- Apify: a LinkedIn search returns what its words match anywhere in the posting, so most of it is not your roles -----------------

LINKEDIN = [{"title": "Data Analyst", "url": "https://www.linkedin.com/jobs/view/1", "company": "Acme", "location": "Cairo, Egypt"},
            {"title": "SAP FICO Consultant", "url": "https://www.linkedin.com/jobs/view/2", "company": "Acme", "location": "Cairo, Egypt"},
            {"title": "Salesforce Developer", "url": "https://www.linkedin.com/jobs/view/3", "company": "Acme", "location": "Cairo, Egypt"}]


def test_an_apify_linkedin_board_keeps_only_your_roles_and_says_how_many_it_dropped(monkeypatch, capsys):
    settings(monkeypatch, "linkedin_egypt_bi")
    monkeypatch.setattr(apify, "run", fake_run(LINKEDIN, 0.01))
    assert [r["title"] for r in apify.apify_jobs()] == ["Data Analyst"]
    assert "apify linkedin_egypt_bi: 3 items, 1 yours (2 not your roles dropped)" in capsys.readouterr().out


def test_a_run_of_only_noise_is_not_a_broken_board(monkeypatch, capsys):
    holds = settings(monkeypatch, "linkedin_egypt_bi")
    monkeypatch.setattr(apify, "run", fake_run(LINKEDIN[1:], 0.01))
    assert apify.apify_jobs() == []
    assert "WARNING" not in capsys.readouterr().out
    assert "apify-linkedin_egypt_bi" in holds  # it ran and was paid for: held like any other run


def test_a_run_whose_items_have_no_title_or_link_is_still_a_broken_board(monkeypatch, capsys):
    settings(monkeypatch, "linkedin_egypt_bi")
    monkeypatch.setattr(apify, "run", fake_run([{"foo": "bar"}], 0.01))
    assert apify.apify_jobs() == []
    assert "WARNING apify linkedin_egypt_bi: 1 items, 0 postings" in capsys.readouterr().out
