"""review_inbox: plain rules (no Claude) say what each stored email needs from you, with its due day; mail no rule knows stays
unreviewed for a Claude pass. Run: .venv\\Scripts\\python -m pytest tests/test_review_inbox.py"""
from datetime import date

from job_hunting import review_inbox as r

RECEIVED = date(2026, 11, 17)


def test_technical_test_with_a_deadline():
    c = r.classify("Recruiter <recruiter@henkel.example>", "Henkel Careers l Technical Test l Data Analytics Engineer",
                   "Please find attached the technical test. Kindly submit it by Sunday, 22 November, at 1:00 PM.", RECEIVED, today=RECEIVED)
    assert c["kind"] == "task" and c["due"] == date(2026, 11, 22) and "Technical Test" in c["action"]


def test_assessment_expiry_in_days_is_the_due_day():
    c = r.classify("talent@ibm.com", "Action Required: IBM Coding Assessment for completion",
                   "After 7 days, the assessment invitation link will expire.", date(2026, 11, 14))
    assert c["kind"] == "task" and c["due"] == date(2026, 11, 21)


def test_interview_invite_but_not_interview_tips():
    assert r.classify("hr@acme.com", "Interview with Acme - please pick a time", "", RECEIVED)["kind"] == "interview"
    assert r.classify("news@site.com", "10 interview tips for data engineers", "", RECEIVED) is None


def test_offer():
    assert r.classify("hr@acme.com", "Job offer: Data Engineer", "We are pleased to offer you", RECEIVED)["urgency"] == "high"


def test_rejection_confirmation_and_alert_are_reviewed_without_an_action():
    for sender, subject in [("noreply@whitecarrot.io", "Your application for Data Engineer role is not selected"),
                            ("pwc@myworkday.com", "Confirming your PwC job application"),
                            ("alert@jobalert.indeed.com", "10 new data engineer jobs")]:
        c = r.classify(sender, subject, "Unfortunately we regret to inform you", RECEIVED)
        assert c == {"kind": "fyi", "action": None, "urgency": None, "due": None}


def test_tool_mail_and_own_mail_are_reviewed_without_an_action():
    assert r.classify("notifications@github.com", "Run failed", "", RECEIVED)["kind"] == "fyi"
    own = frozenset({"omarshalaby.data@gmail.com"})
    assert r.classify("Omar <omarshalaby.data@gmail.com>", "RE: Case Study", "", RECEIVED, own)["kind"] == "fyi"


def test_unknown_job_mail_is_left_for_claude():
    assert r.classify("someone@startup.io", "Quick question about your profile", "Hi Omar", RECEIVED) is None


def test_urgency_follows_the_due_day():
    assert r.urgency_of(date(2026, 11, 22), date(2026, 11, 22)) == "today"
    assert r.urgency_of(date(2026, 11, 25), date(2026, 11, 22)) == "this week"
    assert r.urgency_of(date(2026, 12, 25), date(2026, 11, 22)) == "later"
    assert r.urgency_of(None, date(2026, 11, 22)) == "this week"


def test_a_one_time_code_is_never_a_task():
    c = r.classify("careers@mashreq.com", "Confirm your identity for job Senior Associate", "Use this code: 248230. The code expires in 10 minutes.", RECEIVED)
    assert c == {"kind": "fyi", "action": None, "urgency": None, "due": None}
