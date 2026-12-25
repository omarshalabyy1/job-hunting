"""The two checks of a job by hand that the radar does itself: is its page still open, and can it be taken from Egypt."""
from test_steps import RolledBack, add_job, conn  # noqa: F401  (the warehouse fixture, rolled back)

from job_hunting import eligibility, steps

LONG = "Build pipelines in Spark, Airflow and SQL. " * 10


def test_redirect_to_a_general_list_means_closed():
    gone = steps.redirected_to_list
    assert gone("https://jobs.lever.co/acme/3f2a-91", "https://jobs.lever.co/acme")
    assert gone("https://x.example/jobs/p/abc123-data-engineer", "https://x.example/")
    assert gone("https://x.example/job/8812", "https://x.example/en-us/careers/")
    assert not gone("https://x.example/job/8812", "https://x.example/job/8812")
    assert not gone("https://boards.greenhouse.io/acme/jobs/55", "https://acme.example/careers?gh_jid=55")
    assert not gone("https://x.example/job/12/engineer-2", "https://x.example/job/12/engineer")
    assert not gone("https://x.example/careers/data-engineer", "https://x.example/careers")
    assert not gone("https://x.example/job/8812", "https://x.example/login")


def test_an_open_job_is_read_again_and_closed_when_gone(conn, monkeypatch):
    old = add_job(conn, "recheck_gone_1", LONG)
    fresh = add_job(conn, "recheck_fresh_1", LONG)
    applied = add_job(conn, "recheck_applied_1", LONG)
    moved = add_job(conn, "recheck_moved_1", LONG)
    live = add_job(conn, "recheck_live_1", LONG)
    conn.execute("UPDATE core.job SET described_at = now() - interval '2 days' WHERE job_id = ANY(%s)", ([old, applied, moved, live],))
    conn.execute("UPDATE core.job SET described_at = now() WHERE job_id = %s", (fresh,))
    conn.execute("INSERT INTO core.application (job_id, status, updated_at) VALUES (%s, 'applied', now())", (applied,))
    indeed = add_job(conn, "recheck_indeed_1", LONG)
    conn.execute("UPDATE core.job SET job_url = 'https://eg.indeed.com/viewjob?jk=a1' WHERE job_id = %s", (indeed,))
    asked = []

    def fetch(method, url, **kw):
        asked.append(url)
        if url.endswith("recheck_gone_1"):
            error = steps.sources.base.requests.HTTPError("404")
            error.response = type("R", (), {"status_code": 404})()
            raise error
        final = "https://test.example/careers" if url.endswith("recheck_moved_1") else url
        return type("Page", (), {"url": final, "text": "", "content": b""})()

    monkeypatch.setattr(steps.sources, "fetch", fetch)
    monkeypatch.setattr(steps, "page_description", lambda content: "another text " * 40)
    monkeypatch.setattr(steps.time, "sleep", lambda s: None)
    steps.describe(RolledBack(conn))
    got = {r[0]: r[1:] for r in conn.execute("SELECT job_id, restriction, description FROM core.job WHERE job_id = ANY(%s)",
                                             ([old, fresh, applied, moved, live],)).fetchall()}
    assert got[old] == ("no longer open: page gone", LONG)
    assert got[moved][0] == "no longer open: sent to the job list"
    assert got[live] == (None, LONG)  # still open, its stored text is kept
    assert not [u for u in asked if u.endswith(("recheck_fresh_1", "recheck_applied_1"))]
    assert "https://eg.indeed.com/viewjob?jk=a1" not in asked


def test_y_combinator_us_citizens_only_is_barred_wherever_it_says_remote():
    bar = lambda visa: eligibility.not_for_egypt("ycombinator", "Remote", "Remote", {"visa": visa})
    assert bar("US citizen/visa only") == "open to US citizens and visa holders only"
    assert bar("US citizenship/visa not required") is None and bar("Will sponsor") is None and bar(None) is None
