"""Omar, 2026-11-22: data jobs only (data engineering, analytics engineering, BI, data instructor, any jr/sr form of them),
no AI roles, and a job stays 7 days. Run: .venv\\Scripts\\python -m pytest tests/test_data_focus.py"""
import pytest

from job_hunting import config, publish
from job_hunting.config import ROLE_LABEL, role_of


def label(title):
    rank = role_of(title)
    return ROLE_LABEL[rank] if rank else None


@pytest.mark.parametrize("title, role", [
    ("Data Engineer", "Data Engineer"),
    ("AI Data Engineer", "Data Engineer"),  # still a data engineering job
    ("Jr. Data Engineer", "Data Engineer"),
    ("Sr Data Engineer", "Data Engineer"),
    ("Senior Data Engineering Specialist", "Data Engineer"),
    ("Data Engineering Intern", "Data Engineer"),
    ("Analytics Engineer", "Data Engineer"),
    ("Data Analytics Engineer", "Data Engineer"),
    ("Analytics Engineering Lead Contributor", "Data Engineer"),
    ("BI Engineer", "BI Developer"),
    ("Business Intelligence Engineer", "BI Developer"),
    ("BI Developer", "BI Developer"),
    ("Junior Power BI Developer", "BI Developer"),
    ("Data Analyst", "Data Analyst"),
    ("Data Instructor", "Data Instructor"),
    ("Power BI Trainer", "Data Instructor"),
    ("SQL Instructor", "Data Instructor"),
    ("Data Analysis Instructor (Part Time)", "Data Instructor"),
    ("Data Engineering Teacher", "Data Instructor"),
    ("Junior Data Science Instructor", "Data Instructor"),
])
def test_data_titles_are_your_roles(title, role):
    assert label(title) == role


@pytest.mark.parametrize("title", [
    "AI Engineer", "Machine Learning Engineer", "LLM Engineer", "NLP Engineer", "Generative AI Developer",
    "Data Scientist", "GenAI Specialist", "AI Intern",
])
def test_ai_titles_are_no_longer_your_roles(title):
    assert role_of(title) is None


@pytest.mark.parametrize("title", ["Math Teacher", "Piano Tutor", "Lecturer in History", "Instructor, Yoga", "Data Entry Clerk"])
def test_instructors_of_other_subjects_and_data_entry_stay_out(title):
    assert role_of(title) is None


def test_no_role_or_search_word_mentions_ai():
    import re
    ai = re.compile(r"\b(ai|ml|llm|nlp|genai|machine learning|data scien\w*)\b", re.I)
    assert not any(ai.search(label) or ai.search(search) for _, label, search, _ in config.ROLES)
    assert not any(ai.search(w) for w in config.KEYWORDS)


def test_a_job_lives_thirty_days_and_neon_keeps_seven():
    assert config.KEEP_DAYS == 30 and publish.KEEP_DAYS == 7 and config.WORK_DAYS == 7


def test_the_company_portals_feed_is_read_for_a_jobs_whole_life_not_the_last_day():
    from datetime import date, timedelta
    from job_hunting.sources.companies import portal_since
    assert portal_since() == str(date.today() - timedelta(days=config.KEEP_DAYS))


def test_hours_old_can_be_raised_by_the_environment_for_a_catch_up():
    """Checked in a fresh process: reloading config here would split FEATURES and SETTINGS from the modules that imported them."""
    import os, subprocess, sys
    read = "from job_hunting import config; print(config.HOURS_OLD)"
    run = lambda env: subprocess.run([sys.executable, "-c", read], capture_output=True, text=True, env=env, check=True).stdout.strip()
    base = {k: v for k, v in os.environ.items() if k != "HOURS_OLD"}
    assert run({**base, "HOURS_OLD": "168"}) == "168"
    assert run(base) == "24"


class RoleCursor:
    """Records the statements relabel_roles sends; every update 'changes' one row."""
    rowcount = 1

    def __init__(self):
        self.statements = []

    def execute(self, sql, params=None):
        self.statements.append((sql, params))


def test_stored_jobs_take_the_rank_and_role_settings_gives_now():
    from job_hunting.steps import RETIRED_ROLES, relabel_roles
    jobs = {"fits": {"in_scope": True, "rank": 2, "role": "Data Engineer"},       # a recent posting fits a role of yours
            "alert": {"in_scope": True, "rank": config.ALERT_RANK, "role": None},   # no role name: nothing to move to
            "website": {"in_scope": False, "rank": 0, "role": None}}
    cur = RoleCursor()
    assert relabel_roles(cur, jobs) == 3   # rank update, one retired job that fits, the rest
    (rank_sql, rank_params), (fit_sql, fit_params), (rest_sql, rest_params) = cur.statements
    labels, ranks = rank_params                       # 1. a current label gets its rank as now
    assert dict(zip(labels, ranks)) == {label: rank for rank, label in config.ROLE_LABEL.items()}
    assert dict(zip(labels, ranks))["BI Developer"] == 3 and dict(zip(labels, ranks))[config.ROLE_LABEL[config.ALERT_RANK]] == config.ALERT_RANK
    assert "role = m.label" in rank_sql and "j.in_scope" in rank_sql
    assert fit_params == (2, "Data Engineer", "fits", list(RETIRED_ROLES)) and "role = ANY" in fit_sql   # 2. only a retired label moves
    assert rest_params == (list(RETIRED_ROLES),) and "role = 'Other'" in rest_sql and "a.status <> 'new'" in rest_sql  # 3.
    assert "AI & Data Engineer" in RETIRED_ROLES and "Other" not in RETIRED_ROLES   # a family label like "Other" is never touched
