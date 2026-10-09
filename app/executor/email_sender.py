from __future__ import annotations

import base64
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from loguru import logger

from app.config import settings
from app.db.models import Decision, Job
from app.executor.base import ApplyOutcome, ApplyResult
from app.executor.gmail_client import GmailNotConfigured, get_gmail_service
from app.profile import Profile

SUBJECT_TEMPLATE = "Application for {title} at {company} — {name}"


def _build_message(job: Job, decision: Decision, profile: Profile, resume_path: Path) -> MIMEMultipart:
    message = MIMEMultipart()
    message["To"] = job.contact_email
    message["From"] = settings.gmail_sender_address
    message["Subject"] = SUBJECT_TEMPLATE.format(
        title=job.title, company=job.company, name=profile.personal.full_name
    )
    message.attach(MIMEText(decision.draft_text or "", "plain"))

    with open(resume_path, "rb") as f:
        attachment = MIMEApplication(f.read(), _subtype=resume_path.suffix.lstrip(".") or "octet-stream")
    attachment.add_header("Content-Disposition", "attachment", filename=resume_path.name)
    message.attach(attachment)
    return message


def _encode_message(message: MIMEMultipart) -> dict:
    return {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}


class EmailSender:
    platform = "email"

    def apply(self, job: Job, decision: Decision, profile: Profile, dry_run: bool) -> ApplyResult:
        if not job.contact_email:
            return ApplyResult(ApplyOutcome.needs_manual_review, "Job has no contact_email; cannot send via email")

        if not decision.draft_text:
            return ApplyResult(ApplyOutcome.needs_manual_review, "No draft_text to send")

        resume_path = Path(profile.documents.resume)
        if not resume_path.exists():
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Resume file not found at {resume_path}")

        try:
            message = _build_message(job, decision, profile, resume_path)
        except Exception as e:
            logger.error(f"Job {job.id}: failed to build email message: {e}")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Failed to build email: {e}")

        if dry_run:
            logger.info(
                f"[DRY RUN] Job {job.id}: would send email to {job.contact_email} "
                f"(subject: {message['Subject']!r}, resume attached: {resume_path.name})"
            )
            return ApplyResult(ApplyOutcome.dry_run_ok, "Dry run -- email composed but not sent")

        try:
            service = get_gmail_service()
            service.users().messages().send(userId="me", body=_encode_message(message)).execute()
        except GmailNotConfigured as e:
            logger.error(f"Job {job.id}: Gmail not configured: {e}")
            return ApplyResult(ApplyOutcome.needs_manual_review, str(e))
        except Exception as e:
            logger.error(f"Job {job.id}: Gmail send failed: {e}")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Gmail send error: {e}")

        logger.info(f"Job {job.id}: email sent to {job.contact_email}")
        return ApplyResult(ApplyOutcome.submitted, "Email sent")
