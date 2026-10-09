from loguru import logger
from playwright.sync_api import sync_playwright

from app.db.models import Decision, Job
from app.executor.base import ApplyOutcome, ApplyResult
from app.executor.filler_core import fill_application_form
from app.profile import Profile

# Older Greenhouse boards embed the application form in an iframe; newer
# job-boards.greenhouse.io pages render it directly on the page. Both are
# handled by checking for the iframe first and falling back to the page.
IFRAME_SELECTOR = "iframe[src*='greenhouse.io/embed/job_app']"
SUBMIT_SELECTOR = "#submit_app, button[type='submit']"


class GreenhouseFormFiller:
    platform = "greenhouse"

    def apply(self, job: Job, decision: Decision, profile: Profile, dry_run: bool) -> ApplyResult:
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page()
                    page.goto(job.apply_url, wait_until="networkidle", timeout=30000)

                    scope = page
                    if page.locator(IFRAME_SELECTOR).count() > 0:
                        scope = page.frame_locator(IFRAME_SELECTOR)

                    return fill_application_form(
                        page=page,
                        job=job,
                        decision=decision,
                        profile=profile,
                        dry_run=dry_run,
                        submit_selector=SUBMIT_SELECTOR,
                        scope=scope,
                    )
                finally:
                    browser.close()
        except Exception as e:
            logger.error(f"Job {job.id}: Greenhouse form fill failed: {e}")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Form-filler error: {e}")
