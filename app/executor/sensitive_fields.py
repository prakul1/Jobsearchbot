import re

# Section 3 of the spec: never store or upload sensitive identity documents
# or bank details as part of an application. Checked against every form
# field's label text before filling anything -- if a form asks for one of
# these before the interview stage, the whole application is routed to
# manual review instead of being filled or submitted.
_SENSITIVE_LABEL_PATTERNS = [
    r"\bpassport\b",
    r"\bnational id\b",
    r"\baadha?a?r\b",
    r"\bsocial security\b",
    r"\bssn\b",
    r"\bgovernment[- ]issued id\b",
    r"\bdriver'?s? licen[sc]e\b",
    r"\bbank account\b",
    r"\brouting number\b",
    r"\biban\b",
    r"\bswift code\b",
    r"\bcredit card\b",
    r"\bdate of birth\b",
    r"\bdob\b",
]


def label_requests_sensitive_info(label_text: str) -> bool:
    normalized = label_text.strip().lower()
    return any(re.search(p, normalized) for p in _SENSITIVE_LABEL_PATTERNS)
