from __future__ import annotations

import enum

from app.db.models import Decision
from app.profile import Profile


class CanonicalField(str, enum.Enum):
    first_name = "first_name"
    last_name = "last_name"
    full_name = "full_name"
    email = "email"
    phone = "phone"
    location = "location"
    linkedin_url = "linkedin_url"
    github_url = "github_url"
    portfolio_url = "portfolio_url"
    resume = "resume"
    cover_letter = "cover_letter"
    needs_sponsorship = "needs_sponsorship"
    work_authorized = "work_authorized"
    willing_to_relocate = "willing_to_relocate"
    notice_period = "notice_period"
    current_employer = "current_employer"
    current_title = "current_title"
    eeo_gender = "eeo_gender"
    eeo_race = "eeo_race"
    eeo_veteran = "eeo_veteran"
    eeo_disability = "eeo_disability"


# Order matters: more specific phrases are checked first so e.g. "last name"
# doesn't get swallowed by a looser "name" match.
LABEL_KEYWORDS: dict[CanonicalField, list[str]] = {
    CanonicalField.first_name: ["first name", "given name"],
    CanonicalField.last_name: ["last name", "surname", "family name"],
    CanonicalField.email: ["email"],
    CanonicalField.phone: ["phone", "mobile"],
    CanonicalField.linkedin_url: ["linkedin"],
    CanonicalField.github_url: ["github"],
    CanonicalField.portfolio_url: ["portfolio", "personal website", "personal site"],
    CanonicalField.resume: ["resume", "cv", "résumé"],
    CanonicalField.cover_letter: ["cover letter"],
    CanonicalField.needs_sponsorship: ["sponsorship", "sponsor you"],
    CanonicalField.work_authorized: ["authorized to work", "work authorization", "legally eligible"],
    CanonicalField.willing_to_relocate: ["willing to relocate", "relocation"],
    CanonicalField.notice_period: ["notice period"],
    CanonicalField.current_employer: ["current employer", "current company"],
    CanonicalField.current_title: ["current title", "current job title", "current role"],
    CanonicalField.eeo_gender: ["gender"],
    CanonicalField.eeo_race: ["race", "ethnicity"],
    CanonicalField.eeo_veteran: ["veteran"],
    CanonicalField.eeo_disability: ["disability"],
    CanonicalField.location: ["current location", "location", "city"],
    CanonicalField.full_name: ["full name", "your name", "name"],
}

# Checked in this order so more specific fields win before the generic ones.
_MATCH_ORDER = [
    CanonicalField.first_name,
    CanonicalField.last_name,
    CanonicalField.email,
    CanonicalField.phone,
    CanonicalField.linkedin_url,
    CanonicalField.github_url,
    CanonicalField.portfolio_url,
    CanonicalField.resume,
    CanonicalField.cover_letter,
    CanonicalField.needs_sponsorship,
    CanonicalField.work_authorized,
    CanonicalField.willing_to_relocate,
    CanonicalField.notice_period,
    CanonicalField.current_employer,
    CanonicalField.current_title,
    CanonicalField.eeo_gender,
    CanonicalField.eeo_race,
    CanonicalField.eeo_veteran,
    CanonicalField.eeo_disability,
    CanonicalField.location,
    CanonicalField.full_name,
]

# Real-world finding (live GitLab Greenhouse posting): a 130-character
# legal screening question -- "Are you subject to any employment
# agreements ... with your current employer or a past employer?" --
# contains "current employer" as an incidental substring and was wrongly
# matched to CanonicalField.current_employer, which would have filled a
# yes/no legal question with a company name. Genuine short-answer fields
# (name, email, current employer, etc.) always have short, label-like text
# in real forms; long sentences are screening/legal questions that must
# never be substring-matched just because a keyword happens to appear
# inside them. Fields expected to appear as full sentences (work
# authorization, sponsorship, relocation) are deliberately excluded here.
_SHORT_LABEL_ONLY_FIELDS = {
    CanonicalField.first_name,
    CanonicalField.last_name,
    CanonicalField.full_name,
    CanonicalField.email,
    CanonicalField.phone,
    CanonicalField.linkedin_url,
    CanonicalField.github_url,
    CanonicalField.portfolio_url,
    CanonicalField.resume,
    CanonicalField.cover_letter,
    CanonicalField.notice_period,
    CanonicalField.current_employer,
    CanonicalField.current_title,
    CanonicalField.location,
}
MAX_SHORT_LABEL_LENGTH = 60

# Fields where an empty profile value means "skip this field" rather than
# "fail to map it" -- matches profile.yaml's documented convention of
# leaving a field blank to have the bot skip it instead of guessing.
_SKIPPABLE_IF_BLANK = {
    CanonicalField.linkedin_url,
    CanonicalField.github_url,
    CanonicalField.portfolio_url,
}


def match_label(label_text: str) -> CanonicalField | None:
    stripped = label_text.strip()
    normalized = stripped.lower()
    for field in _MATCH_ORDER:
        if field in _SHORT_LABEL_ONLY_FIELDS and len(stripped) > MAX_SHORT_LABEL_LENGTH:
            continue
        if any(keyword in normalized for keyword in LABEL_KEYWORDS[field]):
            return field
    return None


def resolve_text_value(field: CanonicalField, profile: Profile, decision: Decision) -> str | None:
    """Returns the text to fill for text/textarea/email/tel inputs, or None
    if this field isn't a plain-text field (e.g. resume, EEO selects) or its
    profile value is intentionally blank and should be skipped."""
    personal = profile.personal
    value: str | None

    if field == CanonicalField.first_name:
        value = personal.full_name.split()[0] if personal.full_name.split() else None
    elif field == CanonicalField.last_name:
        parts = personal.full_name.split()
        value = " ".join(parts[1:]) if len(parts) > 1 else None
    elif field == CanonicalField.full_name:
        value = personal.full_name
    elif field == CanonicalField.email:
        value = personal.email
    elif field == CanonicalField.phone:
        value = personal.phone
    elif field == CanonicalField.location:
        value = personal.current_location
    elif field == CanonicalField.linkedin_url:
        value = personal.linkedin_url or None
    elif field == CanonicalField.github_url:
        value = personal.github_url or None
    elif field == CanonicalField.portfolio_url:
        value = personal.portfolio_url or None
    elif field == CanonicalField.cover_letter:
        value = decision.draft_text or None
    elif field == CanonicalField.notice_period:
        value = str(profile.experience.notice_period_days)
    elif field == CanonicalField.current_employer:
        value = profile.experience.current_employer
    elif field == CanonicalField.current_title:
        value = profile.experience.current_title
    else:
        return None

    if not value and field in _SKIPPABLE_IF_BLANK:
        return None
    return value


def resolve_boolean_intent(field: CanonicalField, profile: Profile) -> bool | None:
    """For yes/no style fields (radio groups, single-select dropdowns),
    returns the intended boolean answer, or None if this canonical field
    isn't a yes/no field."""
    if field == CanonicalField.needs_sponsorship:
        return profile.work_authorization.needs_sponsorship
    if field == CanonicalField.work_authorized:
        return profile.work_authorization.status in ("citizen", "permanent_resident")
    if field == CanonicalField.willing_to_relocate:
        return profile.personal.willing_to_relocate
    return None
