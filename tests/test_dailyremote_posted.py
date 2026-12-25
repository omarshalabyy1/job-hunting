"""DailyRemote gives its posting time in an attribute (data-posted), with "mins" among its wordings."""
from job_hunting.sources import remote


class Page:
    status_code = 200

    def __init__(self, text):
        self.text = text


def card(posted):
    return ('<article class="lst-card"><h2 class="lst-card__title"><a href="/remote-job/data-engineer-1">Data Engineer</a></h2>'
            '<div class="lst-card__byline"><span>Full Time</span><span class="lst-card__dot">·</span>'
            f'<span class="lst-card__posted" data-posted="{posted}"></span></div>'
            '<div class="lst-card__meta"><span class="lst-pill"><span>Worldwide</span></span></div></article>')


def test_dailyremote_reads_the_posting_time_from_its_attribute(monkeypatch):
    pages = iter([Page(card("20 mins ago") + card("Yesterday") + card("2 weeks ago")), Page("<html></html>")])
    monkeypatch.setattr(remote, "get", lambda url, **params: next(pages))
    assert len(remote.dailyremote()) == 2
