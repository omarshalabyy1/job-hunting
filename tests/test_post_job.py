"""post_to_rows: a hiring post (text, or a screenshot of one) becomes job rows. Claude is mocked, no network."""

import base64
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from job_hunting import post_job
from job_hunting.post_job import PostJob, PostJobs, media_type, post_to_rows

POSTS = Path(__file__).parent / "fixtures" / "posts"
URL = "https://www.linkedin.com/posts/acme-123"


def text(name: str) -> str:
    return (POSTS / name).read_text(encoding="utf-8")


class FakeClient:
    """messages.parse returns the PostJobs it was given and records how it was called."""

    def __init__(self, jobs: list[PostJob] | None, transcript: str = ""):
        self.jobs, self.transcript, self.kwargs = jobs, transcript, None
        self.messages = self

    def parse(self, **kwargs):
        self.kwargs = kwargs
        if self.jobs is None:  # a refusal or a cut-off answer
            return SimpleNamespace(parsed_output=None)
        return SimpleNamespace(parsed_output=PostJobs(jobs=self.jobs, transcript=self.transcript))


@pytest.fixture
def claude_says(monkeypatch):
    def set_jobs(*jobs: PostJob, transcript: str = "", refused: bool = False) -> FakeClient:
        fake = FakeClient(None if refused else list(jobs), transcript)
        monkeypatch.setattr(post_job.claude, "client", lambda: fake)
        return fake
    return set_jobs


def test_single_post_one_row(claude_says):
    claude_says(PostJob(title="Data Engineer", company="Acme Analytics", location="Cairo",
                        apply_email="jobs@acme-analytics.com", apply_url=None))
    body = text("english.txt")
    rows = post_to_rows("linkedin", URL, body, posted=date(2026, 11, 1))
    assert len(rows) == 1
    r = rows[0]
    assert r["job_url"] == URL
    assert r["source"] == "linkedin"
    assert r["title"] == "Data Engineer" and r["company"] == "Acme Analytics" and r["location"] == "Cairo"
    assert r["date_posted"] == date(2026, 11, 1)
    assert r["payload"]["extracted"]["apply_email"] == "jobs@acme-analytics.com"
    assert r["payload"]["post_url"] == URL and r["payload"]["image"] is False


def test_multi_role_post_rows_numbered(claude_says):
    claude_says(PostJob(title="Backend Developer", company="Beta Corp", location="Dubai", apply_email=None, apply_url=None),
                PostJob(title="QA Engineer", company="Beta Corp", location="Dubai", apply_email=None, apply_url=None))
    rows = post_to_rows("linkedin", URL, text("multi_role.txt"))
    assert [r["job_url"] for r in rows] == [f"{URL}#1", f"{URL}#2"]
    assert [r["title"] for r in rows] == ["Backend Developer", "QA Engineer"]


def test_not_a_job_post_gives_no_rows(claude_says):
    claude_says()
    assert post_to_rows("linkedin", URL, text("not_a_job.txt")) == []


def test_arabic_post_kept_as_written(claude_says):
    claude_says(PostJob(title="مهندس بيانات", company="شركة النيل للتحليلات", location="القاهرة",
                        apply_email="hr@nile-analytics.com", apply_url=None))
    body = text("arabic.txt")
    rows = post_to_rows("linkedin", URL, body)
    assert rows[0]["description"].encode("utf-8") == body.encode("utf-8")
    assert rows[0]["title"] == "مهندس بيانات"


def test_email_comes_from_text_not_model(claude_says):
    # an address the post does not contain is replaced by the one it does, or None
    claude_says(PostJob(title="Data Engineer", company="Acme", location="Cairo",
                        apply_email="invented@made-up.com", apply_url=None))
    assert post_to_rows("linkedin", URL, text("english.txt"))[0]["payload"]["extracted"]["apply_email"] == "jobs@acme-analytics.com"
    assert post_to_rows("linkedin", URL, "Hiring a Data Engineer, DM me.")[0]["payload"]["extracted"]["apply_email"] is None


def test_model_email_kept_when_in_text_in_any_case(claude_says):
    claude_says(PostJob(title="Dev", company="Beta", location="Dubai", apply_email="Careers@Beta.example.org", apply_url=None))
    assert post_to_rows("linkedin", URL, text("multi_role.txt"))[0]["payload"]["extracted"]["apply_email"] == "Careers@Beta.example.org"


def test_url_kept_only_when_in_text(claude_says):
    claude_says(PostJob(title="Dev", company="Beta", location="Dubai", apply_email=None, apply_url="https://beta.example.org/careers"))
    assert post_to_rows("linkedin", URL, text("multi_role.txt"))[0]["payload"]["extracted"]["apply_url"] == "https://beta.example.org/careers"
    claude_says(PostJob(title="Dev", company="Beta", location="Dubai", apply_email=None, apply_url="https://evil.example/apply"))
    assert post_to_rows("linkedin", URL, text("multi_role.txt"))[0]["payload"]["extracted"]["apply_url"] is None


def test_screenshot_sends_image_block(claude_says):
    fake = claude_says(PostJob(title="Data Engineer", company="Acme", location="Cairo", apply_email=None, apply_url=None))
    png = (POSTS / "screenshot.png").read_bytes()
    rows = post_to_rows("linkedin", URL, "", image=png)
    blocks = fake.kwargs["messages"][0]["content"]
    image = next(b for b in blocks if b["type"] == "image")
    assert image["source"] == {"type": "base64", "media_type": "image/png", "data": base64.b64encode(png).decode()}
    assert rows[0]["payload"]["image"] is True


def test_unknown_image_type_sends_text_only(claude_says):
    fake = claude_says()
    post_to_rows("linkedin", URL, "Hiring", image=b"not an image")
    content = fake.kwargs["messages"][0]["content"]
    assert all(b["type"] != "image" for b in content)


def test_call_shape_and_text_cut(claude_says):
    fake = claude_says()
    post_to_rows("linkedin", URL, "x" * 9000)
    assert fake.kwargs["model"] == "claude-haiku-5-5"
    assert fake.kwargs["output_config"] == {"effort": "low"}
    assert fake.kwargs["output_format"] is PostJobs
    sent = "".join(b["text"] for b in fake.kwargs["messages"][0]["content"] if b["type"] == "text")
    assert sent.count("x") == 6000


def job(email=None, url=None) -> PostJob:
    return PostJob(title="Data Engineer", company="Acme", location="Cairo", apply_email=email, apply_url=url)


PNG = (POSTS / "screenshot.png").read_bytes()


def test_none_parsed_output_gives_no_rows(claude_says):
    claude_says(refused=True)
    assert post_to_rows("linkedin", URL, "Hiring a Data Engineer") == []


def test_screenshot_only_keeps_email_from_transcript(claude_says):
    claude_says(job(email="hr@acme.io"), transcript="Hiring! send CV to hr@acme.io")
    r = post_to_rows("linkedin", URL, "", image=PNG)[0]
    assert r["payload"]["extracted"]["apply_email"] == "hr@acme.io"
    assert "send CV to hr@acme.io" in r["description"]


def test_email_in_neither_text_nor_transcript_dropped(claude_says):
    claude_says(job(email="invented@made-up.com"), transcript="Hiring! send CV to hr@acme.io")
    r = post_to_rows("linkedin", URL, "see image", image=PNG)[0]
    assert r["payload"]["extracted"]["apply_email"] == "hr@acme.io"  # falls back to the one the post shows


def test_transcript_ignored_without_image(claude_says):
    claude_says(job(email="hr@acme.io"), transcript="send CV to hr@acme.io")
    r = post_to_rows("linkedin", URL, "Hiring a Data Engineer")[0]
    assert r["payload"]["extracted"]["apply_email"] is None
    assert r["description"] == "Hiring a Data Engineer"


def test_email_must_match_a_whole_address(claude_says):
    claude_says(job(email="a@b.co"))
    assert post_to_rows("linkedin", URL, "mail xa@b.com")[0]["payload"]["extracted"]["apply_email"] == "xa@b.com"


def test_url_must_match_a_whole_link(claude_says):
    claude_says(job(url="https://beta.example.org/car"))
    assert post_to_rows("linkedin", URL, "apply https://beta.example.org/careers")[0]["payload"]["extracted"]["apply_url"] is None


def test_placeholder_only_with_an_image(claude_says):
    fake = claude_says()
    post_to_rows("linkedin", URL, "")
    assert "(the post is in the image)" not in str(fake.kwargs["messages"])
    post_to_rows("linkedin", URL, "", image=PNG)
    assert "(the post is in the image)" in str(fake.kwargs["messages"])


def test_post_is_fenced_in_the_message(claude_says):
    fake = claude_says()
    post_to_rows("linkedin", URL, "Hiring")
    assert "<post>\nHiring\n</post>" in fake.kwargs["messages"][0]["content"][-1]["text"]
    assert "<post>" in fake.kwargs["system"]


@pytest.mark.parametrize("data,kind", [(bytes([255, 216, 255, 224]) + b"rest", "image/jpeg"), (b"GIF89a....", "image/gif"),
                                      (b"GIF87a....", "image/gif"), (b"RIFF" + bytes(4) + b"WEBPVP8 ", "image/webp"),
                                      (b"RIFF" + bytes(4) + b"WAVEfmt ", None), (b"", None)])
def test_media_type(data, kind):
    assert media_type(data) == kind


def test_a_long_screenshot_has_room_to_answer(claude_says):
    fake = claude_says()
    post_to_rows("linkedin", URL, "Hiring")
    assert fake.kwargs["max_tokens"] == 8192


def test_an_answer_cut_off_at_max_tokens_raises_truncated(monkeypatch):
    cut = SimpleNamespace(parsed_output=None, stop_reason="max_tokens")
    monkeypatch.setattr(post_job.claude, "client", lambda: SimpleNamespace(messages=SimpleNamespace(parse=lambda **kw: cut)))
    with pytest.raises(post_job.Truncated):
        post_to_rows("linkedin", URL, "", image=PNG)


def test_a_finished_answer_with_no_jobs_is_not_truncated(monkeypatch):
    done = SimpleNamespace(parsed_output=PostJobs(jobs=[]), stop_reason="end_turn")
    monkeypatch.setattr(post_job.claude, "client", lambda: SimpleNamespace(messages=SimpleNamespace(parse=lambda **kw: done)))
    assert post_to_rows("linkedin", URL, "Happy new year") == []
