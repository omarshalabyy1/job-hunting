from job_hunting.scam import scam_reason


def test_fee_to_apply_is_a_scam():
    assert scam_reason("Data Entry", "Pay a 500 EGP registration fee to apply").startswith("scam:")


def test_mlm_is_a_scam():
    assert scam_reason("Sales", "Network marketing, be your own boss") is not None
    assert scam_reason("مندوب", "فرصة تسويق شبكي") is not None


def test_trading_signals_and_arabic_fees_are_scams():
    assert scam_reason("Trader", "Subscribe to our forex signals") is not None
    assert scam_reason("موظف", "ادفع رسوم التسجيل للتقديم") is not None


def test_no_fees_statement_is_not_a_scam():
    assert scam_reason("Data Analyst", "We never charge candidates any fees.") is None
    assert scam_reason("Analyst", "There is no registration fee.") is None
    assert scam_reason("محلل", "بدون رسوم التسجيل") is None


def test_a_negation_far_before_the_phrase_does_not_save_it():
    assert scam_reason("Clerk", "No experience needed. Pay the registration fee today") is not None


def test_plain_job_is_clean():
    assert scam_reason("BI Developer", "Power BI, SQL, 2 years") is None
    assert scam_reason("BI Developer", None) is None


def test_scam_restriction_hides_with_scam_check_even_without_eligibility():
    from job_hunting.config import hidden_reason
    f = {"eligibility": False, "scam_check": True, "auto_hide": True, "grade": True}
    assert hidden_reason("new", "scam: registration fee", 7, f) == "scam: registration fee"


def test_scam_restriction_stays_visible_with_scam_check_off():
    from job_hunting.config import hidden_reason
    f = {"eligibility": False, "scam_check": False, "auto_hide": True, "grade": True}
    assert hidden_reason("new", "scam: registration fee", 7, f) is None


def test_legit_jobs_are_not_scams():
    assert scam_reason("Banking Analyst", "Work on deposit products and deposit accounts") is None
    assert scam_reason("Quant", "Build trading signals from market data") is None
    assert scam_reason("Payments Analyst", "Reconcile payment processing fees") is None
    assert scam_reason("Engineer", "Competitive pay and the chance to apply your skills") is None


def test_charges_to_the_candidate_are_scams():
    assert scam_reason("Clerk", "Pay a deposit before you start") is not None
    assert scam_reason("Clerk", "A processing fee of 200 EGP applies") is not None
    assert scam_reason("Clerk", "Pay 300 EGP to apply") is not None


def test_a_negation_does_not_reach_across_a_comma_or_line():
    assert scam_reason("Clerk", "No interview, no experience, registration fee required") is not None
    assert scam_reason("Clerk", "No experience.\nRegistration fee required") is not None


def test_buy_side_and_reported_processing_fees_are_not_scams():
    assert scam_reason("Quant", "Buy-side researcher to build trading signals") is None
    assert scam_reason("Analyst", "Processing fees are reported daily") is None


import pytest  # noqa: E402


@pytest.mark.parametrize("text", [
    "We don't charge any registration fee",
    "We don’t charge any registration fee",
    "This role doesn't require a registration fee",
    "We won't ask for any training fee",
    "Zero registration fees",
    "التدريب مجاني ولا يوجد دفع رسوم",
    "we cover training fees",
    "Reimbursement of training fees",
    "Company pays your registration fees",
    "Interview fees are reimbursed",
    "Process transfer and deposit transactions",
    "Own application fee collection and reporting",
    "Analyze MLM sales data",
])
def test_honest_phrases_are_not_scams(text):
    assert scam_reason("Analyst", text) is None


@pytest.mark.parametrize("text", [
    "Registration fee required",
    "A training fee is mandatory before you start",
    "Training fee: 500 EGP",
    "Send your cover letter and pay the registration fee",
    "Candidates are charged an interview fee",
    "We require a registration fee",
    "Join our MLM opportunity",
])
def test_fees_the_applicant_pays_are_still_scams(text):
    assert scam_reason("Clerk", text) is not None
