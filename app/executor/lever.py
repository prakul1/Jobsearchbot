from loguru import logger
from playwright.sync_api import sync_playwright

from app.db.models import Decision, Job
from app.executor.base import ApplyOutcome, ApplyResult
from app.executor.filler_core import fill_application_form
from app.profile import Profile

SUBMIT_SELECTOR = "button[type='submit'], button:has-text('Submit application')"


class LeverFormFiller:
    platform = "lever"

    def apply(self, job: Job, decision: Decision, profile: Profile, dry_run: bool) -> ApplyResult:
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page()
                    page.goto(job.apply_url, wait_until="networkidle", timeout=30000)
                    return fill_application_form(
                        page=page,
                        job=job,
                        decision=decision,
                        profile=profile,
                        dry_run=dry_run,
                        submit_selector=SUBMIT_SELECTOR,
                    )
                finally:
                    browser.close()
        except Exception as e:
            logger.error(f"Job {job.id}: Lever form fill failed: {e}")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Form-filler error: {e}")
