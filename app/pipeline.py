from datetime import datetime, timezone

from loguru import logger

from app.adapters.adzuna import AdzunaAdapter
from app.adapters.base import JobSourceAdapter
from app.adapters.greenhouse import GreenhouseAdapter
from app.adapters.lever import LeverAdapter
from app.aggregator import aggregate
from app.companies import load_companies
from app.config import settings
from app.db.base import SessionLocal
from app.db.models import Application, ApplicationMethod, ApplyType, Decision, DecisionAction, Job, JobStatus
from app.drafting.draft import draft_cover_letter
from app.drafting.extraction import extract_job_info
from app.executor.base import ApplyOutcome
from app.executor.email_sender import EmailSender
from app.executor.greenhouse import GreenhouseFormFiller
from app.executor.lever import LeverFormFiller
from app.profile import load_profile
from app.scoring.rule_based import RuleBasedScorer
from app.telegram_bot.bot import send_for_approval_sync

# Drafting costs real OpenAI credits, so only spend it on decisions that
# already cleared the rule-based scorer. How many run per cycle is
# controlled by settings.max_drafts_per_cycle.
MIN_SCORE_TO_DRAFT = 50.0

FORM_FILLERS = {
    "greenhouse": GreenhouseFormFiller(),
    "lever": LeverFormFiller(),
}
EMAIL_SENDER = EmailSender()


def build_adapters(companies_path: str = "companies.yaml") -> list[JobSourceAdapter]:
    config = load_companies(companies_path)
    adapters: list[JobSourceAdapter] = []
    adapters += [GreenhouseAdapter(slug) for slug in config.greenhouse]
    adapters += [LeverAdapter(slug) for slug in config.lever]
    adapters += [AdzunaAdapter(s.keywords, s.location) for s in config.adzuna_searches]
    return adapters


def run_discovery(companies_path: str = "companies.yaml") -> dict[str, int]:
    postings = []
    for adapter in build_adapters(companies_path):
        postings.extend(adapter.fetch())

    db = SessionLocal()
    try:
        return aggregate(db, postings)
    finally:
        db.close()


def run_scoring() -> dict[str, int]:
    profile = load_profile(settings.profile_path)
    scorer = RuleBasedScorer()

    db = SessionLocal()
    try:
        already_scored = db.query(Decision.job_id).scalar_subquery()
        unscored_jobs = db.query(Job).filter(~Job.id.in_(already_scored)).all()

        for job in unscored_jobs:
            result = scorer.score(job, profile)
            db.add(
                Decision(
                    job_id=job.id,
                    score=result.score,
                    score_breakdown=result.breakdown,
                    scam_risk_flag=result.scam_risk_flag,
                )
            )
            job.status = JobStatus.scam_flagged if result.scam_risk_flag else JobStatus.scored

        db.commit()
        logger.info(f"Scored {len(unscored_jobs)} jobs")
        return {"scored": len(unscored_jobs)}
    finally:
        db.close()


def run_drafting() -> dict[str, int]:
    profile = load_profile(settings.profile_path)

    db = SessionLocal()
    try:
        candidates = (
            db.query(Decision)
            .join(Job, Job.id == Decision.job_id)
            .filter(
                Decision.draft_text.is_(None),
                Decision.scam_risk_flag.is_(False),
                Decision.score >= MIN_SCORE_TO_DRAFT,
                Job.status == JobStatus.scored,
            )
            .order_by(Decision.score.desc())
            .limit(settings.max_drafts_per_cycle)
            .all()
        )

        drafted = 0
        scam_caught_at_extraction = 0
        for decision in candidates:
            job = decision.job
            try:
                extraction = extract_job_info(job)
            except Exception as e:
                logger.error(f"Extraction failed for job {job.id} ({job.title}): {e}")
                continue

            breakdown = dict(decision.score_breakdown or {})
            breakdown["llm_extraction"] = extraction.model_dump()
            decision.score_breakdown = breakdown

            if extraction.scam_risk:
                decision.scam_risk_flag = True
                decision.notes = "; ".join(extraction.scam_reasons) or "Flagged by LLM extraction"
                job.status = JobStatus.scam_flagged
                scam_caught_at_extraction += 1
                continue

            try:
                decision.draft_text = draft_cover_letter(job, profile)
            except Exception as e:
                logger.error(f"Drafting failed for job {job.id} ({job.title}): {e}")
                continue

            job.status = JobStatus.drafted
            drafted += 1

        db.commit()
        logger.info(
            f"Drafted {drafted} cover letters; caught {scam_caught_at_extraction} "
            "scam postings at the extraction stage"
        )
        return {"drafted": drafted, "scam_caught_at_extraction": scam_caught_at_extraction}
    finally:
        db.close()


def run_approval_dispatch() -> dict[str, int]:
    db = SessionLocal()
    try:
        jobs_to_dispatch = db.query(Job).filter(Job.status == JobStatus.drafted).all()

        dispatched = 0
        for job in jobs_to_dispatch:
            decision = db.query(Decision).filter(Decision.job_id == job.id).one_or_none()
            if decision is None or decision.draft_text is None:
                continue
            try:
                send_for_approval_sync(decision.id)
            except Exception as e:
                logger.error(f"Failed to dispatch approval message for job {job.id} ({job.title}): {e}")
                continue
            job.status = JobStatus.pending_review
            dispatched += 1

        db.commit()
        logger.info(f"Dispatched {dispatched} jobs for Telegram approval")
        return {"dispatched": dispatched}
    finally:
        db.close()


def _applications_sent_today(db) -> int:
    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return db.query(Application).filter(Application.sent_at >= start_of_day).count()


def run_applications() -> dict[str, int]:
    """Submits (or, when the relevant *_dry_run setting is true, rehearses)
    approved/edited applications -- via Playwright for form/ats_api jobs,
    via Gmail for email jobs (job.apply_type routes which). Respects
    profile.automation.daily_application_cap across all channels, since
    that's the spec's whole-of-agent throttle, not a per-channel one."""
    profile = load_profile(settings.profile_path)

    db = SessionLocal()
    try:
        remaining_cap = max(0, profile.automation.daily_application_cap - _applications_sent_today(db))
        if remaining_cap == 0:
            logger.info("Daily application cap reached; skipping run_applications this cycle")
            return {"submitted": 0, "manual_review": 0, "manual_application": 0}

        candidates = (
            db.query(Decision)
            .join(Job, Job.id == Decision.job_id)
            .filter(
                Decision.action.in_([DecisionAction.approved, DecisionAction.edited]),
                Job.status == JobStatus.approved,
            )
            .order_by(Decision.score.desc())
            .limit(remaining_cap)
            .all()
        )

        submitted = manual_review = manual_application = 0
        for decision in candidates:
            job = decision.job

            if job.apply_type == ApplyType.email:
                method = ApplicationMethod.email
                result = EMAIL_SENDER.apply(job, decision, profile, dry_run=settings.email_send_dry_run)
            else:
                filler = FORM_FILLERS.get(job.source)
                if filler is None:
                    logger.warning(
                        f"No form filler for source '{job.source}' (job {job.id}); routing to manual review"
                    )
                    job.status = JobStatus.needs_manual_review
                    manual_review += 1
                    continue
                method = ApplicationMethod.form
                result = filler.apply(job, decision, profile, dry_run=settings.form_fill_dry_run)

            if result.outcome == ApplyOutcome.submitted:
                db.add(
                    Application(
                        job_id=job.id,
                        decision_id=decision.id,
                        method=method,
                        sent_at=datetime.now(timezone.utc),
                    )
                )
                job.status = JobStatus.applied
                submitted += 1
            elif result.outcome == ApplyOutcome.dry_run_ok:
                logger.info(f"Job {job.id}: dry run succeeded ({result.reason})")
            elif result.outcome == ApplyOutcome.needs_manual_application:
                job.status = JobStatus.needs_manual_application
                decision.notes = result.reason
                manual_application += 1
            else:
                job.status = JobStatus.needs_manual_review
                decision.notes = result.reason
                manual_review += 1

        db.commit()
        logger.info(
            f"Applications: {submitted} submitted, {manual_review} need manual review, "
            f"{manual_application} need manual application (CAPTCHA)"
        )
        return {"submitted": submitted, "manual_review": manual_review, "manual_application": manual_application}
    finally:
        db.close()


def run_pipeline(companies_path: str = "companies.yaml") -> dict[str, int]:
    result = run_discovery(companies_path)
    result.update(run_scoring())
    result.update(run_drafting())
    result.update(run_approval_dispatch())
    result.update(run_applications())
    return result
