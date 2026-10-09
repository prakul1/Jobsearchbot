from __future__ import annotations

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

from loguru import logger
from sqlalchemy.orm import Session

from app.adapters.base import JobPosting
from app.db.models import Job

COMPANY_SIMILARITY_THRESHOLD = 0.9
# Genuine duplicates of the same posting (formatting/whitespace differences
# across sources) score close to 1.0. Distinct-but-similarly-worded openings
# at the same company (different team, region, or division in an otherwise
# identical title) consistently score 0.92-0.95 — there's no safe gap
# between the two, so this must sit high enough to only catch near-verbatim
# matches. A stricter threshold means a few true cross-source duplicates
# slip through as separate rows, which is a much smaller cost than silently
# merging two distinct real openings.
TITLE_SIMILARITY_THRESHOLD = 0.97
LOCATION_SIMILARITY_THRESHOLD = 0.8

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")
_WHITESPACE_RE = re.compile(r"\s+")

# Titles that are near-identical strings can still be genuinely different
# openings (e.g. "Software Engineer, Internship" vs "..., New Grad" at the
# same company and city). Require these seniority/program markers to match
# exactly before falling back to fuzzy similarity, so we never silently
# merge two distinct real postings into one.
_SENIORITY_MARKERS = [
    ("intern", r"\bintern(?:ship)?\b"),
    ("new_grad", r"\bnew ?grad(?:uate)?\b"),
    ("junior", r"\bjr\b|\bjunior\b"),
    ("senior", r"\bsr\b|\bsenior\b"),
    ("staff", r"\bstaff\b"),
    ("principal", r"\bprincipal\b"),
    ("lead", r"\blead\b"),
    ("manager", r"\bmanager\b"),
    ("director", r"\bdirector\b"),
    ("vp", r"\bvp\b|\bvice president\b"),
]


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = _NON_ALNUM_RE.sub("", text)
    return _WHITESPACE_RE.sub(" ", text)


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def _seniority_tag(title: str) -> str:
    normalized = _normalize(title)
    for tag, pattern in _SENIORITY_MARKERS:
        if re.search(pattern, normalized):
            return tag
    return ""


def _is_duplicate(posting: JobPosting, existing: Job) -> bool:
    if _seniority_tag(posting.title) != _seniority_tag(existing.title):
        return False
    if _similarity(posting.company, existing.company) < COMPANY_SIMILARITY_THRESHOLD:
        return False
    if _similarity(posting.title, existing.title) < TITLE_SIMILARITY_THRESHOLD:
        return False
    if _similarity(posting.location or "", existing.location or "") < LOCATION_SIMILARITY_THRESHOLD:
        return False
    return True


def _find_exact(existing_jobs: list[Job], posting: JobPosting) -> Job | None:
    for job in existing_jobs:
        if job.source == posting.source and job.external_id == posting.external_id:
            return job
    return None


def upsert_posting(db: Session, posting: JobPosting, existing_jobs: list[Job]) -> tuple[Job, bool]:
    """Insert a JobPosting as a new Job row, or touch last_seen on an
    existing match found within existing_jobs. Returns (job, is_new)."""
    now = datetime.now(timezone.utc)

    exact = _find_exact(existing_jobs, posting)
    if exact is not None:
        exact.last_seen = now
        return exact, False

    for existing in existing_jobs:
        if _is_duplicate(posting, existing):
            existing.last_seen = now
            logger.debug(
                f"Deduped '{posting.title}' @ {posting.company} ({posting.source}) "
                f"against existing job {existing.id} ({existing.source}, '{existing.title}')"
            )
            return existing, False

    job = Job(
        source=posting.source,
        external_id=posting.external_id,
        company=posting.company,
        title=posting.title,
        location=posting.location,
        description=posting.description,
        apply_url=posting.apply_url,
        apply_type=posting.apply_type,
        contact_email=posting.contact_email,
        posted_date=posting.posted_date,
        first_seen=now,
        last_seen=now,
    )
    db.add(job)
    db.flush()
    return job, True


def aggregate(db: Session, postings: list[JobPosting]) -> dict[str, int]:
    existing_jobs = db.query(Job).all()
    new_count = 0
    seen_count = 0
    for posting in postings:
        job, is_new = upsert_posting(db, posting, existing_jobs)
        if is_new:
            existing_jobs.append(job)
        new_count += int(is_new)
        seen_count += int(not is_new)
    db.commit()
    logger.info(f"Aggregated {len(postings)} postings: {new_count} new, {seen_count} already seen")
    return {"new": new_count, "seen": seen_count}
