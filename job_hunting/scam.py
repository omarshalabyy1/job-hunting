"""Scam check: a posting that asks the applicant to pay, or sells network marketing or trading signals as a job."""

import re

FEE = r"(?:registration|training|application|joining|interview|admin)\s+fees?"

# what makes a posting a scam, in English and Arabic; a match is the phrase reported in the restriction.
# A fee counts only when the applicant pays it: after pay / charge / require / ask for, "required" or "mandatory" after it, or an amount.
SCAM_PATTERNS = [re.compile(p, re.I) for p in (
    rf"\b(?:pay|charged?|charges|requires?|required|asks?\s+for)\b[^.\n]{{0,25}}\b{FEE}\b"
    rf"|\b{FEE}\s+(?:is\s+|are\s+)?(?:required|mandatory|payable|due)\b|\b{FEE}\s*(?:of|is|are|:|=)?\s*(?:egp|usd|\$|le\b)?\s*[1-9]",
    r"\bprocessing\s+fees?\s+of\s+\d|\bpay\b[^.\n]{0,30}\bprocessing\s+fees?\b",
    r"\bpay\s+to\s+apply\b|\bpay\b[^.\n]{0,30}(?:\d|egp|usd|\$|\bfee)[^.\n]{0,20}\bto apply\b",
    r"\b(?:pay|send|transfer|submit)\s+(?:(?:an?|the|your)\s+)?deposit\b|\bdeposit\s+(?:is\s+)?(?:required|before)\b",
    r"دفع\s+رسوم|رسوم\s+(?:التسجيل|التدريب|التقديم|الاشتراك|الانضمام)",
    r"\bnetwork marketing\b|\bmulti-?level marketing\b|\bMLM\s+(?:opportunit\w+|distributor\w*|income|recruit\w*)"
    r"|\bbe your own boss\b|تسويق\s+شبكي",
    r"(?<![-\w])(?:buy|subscribe to|purchase)(?![-\w])[^.\n]{0,40}\b(?:trading|forex|crypto) signals?\b|\b(?:trading|forex|crypto) signals? (?:group|channel)\b"
    r"|\bcrypto trad(?:er|ing) (?:job|opportunity)\b|توصيات\s+التداول|إشارات\s+التداول",
)]
NEGATIONS = {"never", "no", "not", "without", "don't", "doesn't", "won't", "zero", "free",
             "لا", "ولا", "بدون", "ما", "مجاني", "مجانا", "مجانية"}
NEGATION_WORDS = 4  # a negation within this many words before the phrase turns it into a promise
# the employer pays the cost: "we cover training fees", "interview fees are reimbursed", "company pays your fees"
EMPLOYER_PAYS = re.compile(r"\bcover(?:s|ed)?\b(?!\s+letter)|\breimburs\w*|\bpays\s+your\b", re.I)
SENTENCE_END = re.compile(r"[.!?\n]")


def negated(text: str, start: int) -> bool:
    sentence = re.split(r"[.,;:!?\n،؛]", text[:start].replace("’", "'"))[-1]  # a negation does not reach across a comma, stop or newline
    before = re.findall(r"\S+", sentence)[-NEGATION_WORDS:]
    return any(word.strip("\"'()").lower() in NEGATIONS for word in before)


def employer_pays(text: str, match: re.Match) -> bool:
    """Whether the sentence of the match says the employer covers or reimburses the cost."""
    begin = max((m.end() for m in SENTENCE_END.finditer(text, 0, match.start())), default=0)
    end = SENTENCE_END.search(text, match.end())
    return EMPLOYER_PAYS.search(text[begin:end.start() if end else len(text)]) is not None


def scam_reason(title: str, description: str | None) -> str | None:
    """'scam: <the phrase>' for the first scam phrase in the title or description that no negation precedes and no
    "we cover it" sentence excuses, else None."""
    text = f"{title or ''}\n{description or ''}"
    for pattern in SCAM_PATTERNS:
        for match in pattern.finditer(text):
            if not negated(text, match.start()) and not employer_pays(text, match):
                return f"scam: {match.group(0).lower()}"
    return None
