import re

from loguru import logger

_GOVERNMENT_ID_PATTERNS = [
    r"\bpassport\b",
    r"\bnational id\b",
    r"\baadha?a?r\b",
    r"\bsocial security number\b",
    r"\bssn\b",
    r"\bgovernment[- ]issued id\b",
    r"\bupload (a copy of )?your (passport|id|identification)\b",
]

_PAYMENT_REQUEST_PATTERNS = [
    r"\bprocessing fee\b",
    r"\bregistration fee\b",
    r"\bsecurity deposit\b",
    r"\btraining fee\b",
    r"\bpayment is required\b",
    r"\bwire transfer\b",
    r"\bbank account (number|details)\b",
    r"\brefundable deposit\b",
    r"\bpurchase (a )?starter kit\b",
]

# Crude heuristics pending the LLM-based structured extraction in Phase 4 —
# flags salary figures that look implausible for an entry-level/junior role.
# False negatives are expected here; every job still passes through a human
# via Telegram before anything is sent, so this only needs to catch the
# obvious cases.
_SALARY_LPA_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?lpa\b", re.IGNORECASE)
_SALARY_USD_K_RE = re.compile(r"\$\s?(\d{2,4})\s?k\b", re.IGNORECASE)
IMPLAUSIBLE_LPA_FOR_ENTRY = 60
IMPLAUSIBLE_USD_K_FOR_ENTRY = 300


def _matches_any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def check_requests_government_id(text: str) -> bool:
    return _matches_any(_GOVERNMENT_ID_PATTERNS, text)


def check_requests_payment_or_bank_details(text: str) -> bool:
    return _matches_any(_PAYMENT_REQUEST_PATTERNS, text)


def check_salary_too_good_for_seniority(text: str, is_entry_level: bool) -> bool:
    if not is_entry_level:
        return False
    for match in _SALARY_LPA_RE.finditer(text):
        if float(match.group(1)) >= IMPLAUSIBLE_LPA_FOR_ENTRY:
            return True
    for match in _SALARY_USD_K_RE.finditer(text):
        if int(match.group(1)) >= IMPLAUSIBLE_USD_K_FOR_ENTRY:
            return True
    return False


def evaluate_red_flags(job_text: str, auto_skip_flags: list[str], is_entry_level: bool) -> list[str]:
    """Maps each freeform profile.automation.auto_skip_flags string onto a
    built-in detector by keyword, and returns the subset that actually
    triggered against job_text."""
    text = job_text or ""
    triggered = []
    for flag in auto_skip_flags:
        flag_lower = flag.lower()
        if any(kw in flag_lower for kw in ("government id", "passport", "national id", "identification")):
            if check_requests_government_id(text):
                triggered.append(flag)
        elif any(kw in flag_lower for kw in ("payment", "bank", "deposit", "fee")):
            if check_requests_payment_or_bank_details(text):
                triggered.append(flag)
        elif "salary" in flag_lower or "too good to be true" in flag_lower:
            if check_salary_too_good_for_seniority(text, is_entry_level):
                triggered.append(flag)
        else:
            logger.warning(
                f"auto_skip_flag '{flag}' has no rule-based detector yet; "
                "will be covered by Phase 4's LLM-based classification"
            )
    return triggered
