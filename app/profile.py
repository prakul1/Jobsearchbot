from __future__ import annotations

from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, EmailStr, Field, ValidationError


class WorkAuthStatus(str, Enum):
    citizen = "citizen"
    permanent_resident = "permanent_resident"
    visa_required = "visa_required"
    other = "other"


class DisclosurePolicy(str, Enum):
    decline_to_answer = "decline_to_answer"
    answer_manually = "answer_manually"


class Personal(BaseModel):
    full_name: str
    preferred_name: str = ""
    email: EmailStr
    phone: str
    current_location: str
    willing_to_relocate: bool
    open_to_remote: bool
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""


class WorkAuthorization(BaseModel):
    country: str
    status: WorkAuthStatus
    needs_sponsorship: bool


class Experience(BaseModel):
    current_title: str
    current_employer: str
    total_years_experience: float
    notice_period_days: int
    currently_employed: bool
    current_ctc: str = ""
    expected_ctc: str = ""


class Education(BaseModel):
    degree: str
    institution: str
    graduation_year: int
    cgpa: float


class TargetRole(BaseModel):
    title_keywords: list[str]
    seniority: list[str]
    priority: int


class Documents(BaseModel):
    resume: str
    cover_letter: str = ""
    transcripts: str = ""
    certificates: list[str] = Field(default_factory=list)
    portfolio_pdf: str = ""


class KeyProject(BaseModel):
    name: str
    stack: str
    one_liner: str


class VoluntaryDisclosures(BaseModel):
    policy: DisclosurePolicy


class Automation(BaseModel):
    daily_application_cap: int
    human_review_required: bool = True
    auto_skip_flags: list[str] = Field(default_factory=list)


class Profile(BaseModel):
    personal: Personal
    work_authorization: WorkAuthorization
    experience: Experience
    education: Education
    target_roles: list[TargetRole]
    target_locations: list[str]
    documents: Documents
    key_skills: list[str]
    key_projects: list[KeyProject]
    voluntary_disclosures: VoluntaryDisclosures
    automation: Automation


class ProfileLoadError(RuntimeError):
    pass


def load_profile(path: str | Path) -> Profile:
    profile_path = Path(path)
    if not profile_path.exists():
        raise ProfileLoadError(
            f"Profile file not found at '{profile_path}'. "
            "Copy profile.yaml.example to profile.yaml and fill in your details."
        )

    try:
        raw = yaml.safe_load(profile_path.read_text()) or {}
    except yaml.YAMLError as e:
        raise ProfileLoadError(f"Could not parse '{profile_path}' as YAML: {e}") from e

    try:
        return Profile.model_validate(raw)
    except ValidationError as e:
        raise ProfileLoadError(
            f"Profile at '{profile_path}' failed validation:\n{e}"
        ) from e
