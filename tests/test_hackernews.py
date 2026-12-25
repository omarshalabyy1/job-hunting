"""The Hacker News "Who is hiring?" reader: the thread's top comments that name one of your roles and where the work is done."""
from job_hunting.sources import remote


class Answer:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def comment(n, text):
    return {"id": n, "created_at": "2026-12-02T10:00:00Z", "text": text}


THREAD = {"hits": [{"title": "Ask HN: Who wants to be hired? (December 2026)", "objectID": "1"},
                   {"title": "Ask HN: Who is hiring? (December 2026)", "objectID": "2"}]}
COMMENTS = {"children": [
    comment(10, "Acme | Data Engineer | REMOTE (Worldwide) | Full-time<p>We build pipelines."),
    comment(11, "Beta | Office Manager | REMOTE | Full-time<p>Not your role."),
    comment(12, "SEEKING WORK | Data Engineer | Remote<p>A person, not a job."),
    comment(13, "Gamma | Data Engineer | Full-time<p>Names no place and no way of working."),
    comment(14, None),
]}


def test_hackernews_reads_the_hiring_thread_for_your_roles(monkeypatch):
    monkeypatch.setattr(remote, "get", lambda url, **params: Answer(THREAD if "search_by_date" in url else COMMENTS))
    rows = remote.hackernews()
    assert [(r["company"], r["title"], r["location"], r["job_url"]) for r in rows] == [
        ("Acme", "Data Engineer", "REMOTE (Worldwide)", "https://news.ycombinator.com/item?id=10")]
    assert rows[0]["date_posted"] == "2026-12-02" and rows[0]["payload"]["is_remote"]
    assert "We build pipelines." in rows[0]["description"]
