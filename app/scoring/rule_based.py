from __future__ import annotations

from difflib import SequenceMatcher

from app.db.models import Job
from app.profile import Profile, TargetRole
from app.scoring.base import ScoreResult
from app.scoring.redflags import evaluate_red_flags

ROLE_MATCH_MAX_POINTS = 50.0
SENIORITY_MATCH_POINTS = 20.0
LOCATION_MATCH_POINTS = 30.0
LOCATION_FUZZY_THRESHOLD = 0.6

_ENTRY_LEVEL_TERMS = {
    "entry level",
    "junior",
    "associate",
    "fresher",
    "new grad",
    "intern",
    "0-1 years",
    "0-2 years",
}


def _contains(haystack: str, needle: str) -> bool:
    return needle.lower() in (haystack or "").lower()


def _find_best_matching_role(job: Job, target_roles: list[TargetRole]) -> tuple[TargetRole | None, list[str]]:
    """Highest-priority (lowest priority number) role whose title_keywords
    match wins, per profile.yaml's "priority order, highest priority scored
    first" convention."""
    best_role: TargetRole | None = None
    best_matched: list[str] = []
    for role in target_roles:
        matched = [kw for kw in role.title_keywords if _contains(job.title, kw)]
        if not matched:
            continue
        if best_role is None or role.priority < best_role.priority:
            best_role = role
            best_matched = matched
    return best_role, best_matched


def _seniority_matches(job: Job, role: TargetRole) -> list[str]:
    haystack = f"{job.title} {job.description or ''}"
    return [term for term in role.seniority if _contains(haystack, term)]


def _location_matches(job: Job, profile: Profile) -> str | None:
    job_location = (job.location or "").lower()
    if not job_location:
        return None
    if profile.personal.open_to_remote and "remote" in job_location:
        return "remote"
    for target in profile.target_locations:
        target_lower = target.lower()
        if target_lower in job_location or job_location in target_lower:
            return target
        if SequenceMatcher(None, target_lower, job_location).ratio() >= LOCATION_FUZZY_THRESHOLD:
            return target
    return None


def _is_entry_level(role: TargetRole | None) -> bool:
    if role is None:
        return False
    return any(term.lower() in _ENTRY_LEVEL_TERMS for term in role.seniority)


class RuleBasedScorer:
    """Phase-1 scorer: keyword/seniority/location rules only, no LLM calls.
    Implements ScorerStrategy so it can later be swapped for, or blended
    with, the learned model from Section 6.9 without touching the rest of
    the pipeline.
    """

    def score(self, job: Job, profile: Profile) -> ScoreResult:
        breakdown: dict = {}

        role, matched_keywords = _find_best_matching_role(job, profile.target_roles)

        job_text = f"{job.title}\n{job.description or ''}"
        flag_reasons = evaluate_red_flags(
            job_text, profile.automation.auto_skip_flags, _is_entry_level(role)
        )
        breakdown["red_flags"] = flag_reasons

        if role is None:
            breakdown["role_match"] = {"matched_keywords": [], "priority": None, "points": 0}
            breakdown["seniority_match"] = {"matched_terms": [], "points": 0}
            breakdown["location_match"] = {"matched": None, "points": 0}
            return ScoreResult(
                score=0.0, breakdown=breakdown, scam_risk_flag=bool(flag_reasons), flag_reasons=flag_reasons
            )

        role_points = ROLE_MATCH_MAX_POINTS / max(role.priority, 1)
        breakdown["role_match"] = {
            "matched_keywords": matched_keywords,
            "priority": role.priority,
            "points": round(role_points, 2),
        }

        seniority_matches = _seniority_matches(job, role)
        seniority_points = SENIORITY_MATCH_POINTS if seniority_matches else 0.0
        breakdown["seniority_match"] = {"matched_terms": seniority_matches, "points": seniority_points}

        matched_location = _location_matches(job, profile)
        location_points = LOCATION_MATCH_POINTS if matched_location else 0.0
        breakdown["location_match"] = {"matched": matched_location, "points": location_points}

        total = min(100.0, role_points + seniority_points + location_points)

        return ScoreResult(
            score=round(total, 2),
            breakdown=breakdown,
            scam_risk_flag=bool(flag_reasons),
            flag_reasons=flag_reasons,
        )
