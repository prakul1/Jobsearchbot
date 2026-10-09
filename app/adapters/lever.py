from datetime import datetime, timezone

from loguru import logger

from app.adapters.base import JobPosting
from app.adapters.http import get_json
from app.adapters.util import strip_html
from app.db.models import ApplyType


def _epoch_ms_to_dt(ms) -> datetime | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


class LeverAdapter:
    source_name = "lever"

    def __init__(self, company_slug: str, company_name: str | None = None):
        self.company_slug = company_slug
        self.company_name = company_name or company_slug

    def fetch(self) -> list[JobPosting]:
        url = f"https://api.lever.co/v0/postings/{self.company_slug}"
        try:
            data = get_json(url, params={"mode": "json"})
        except Exception as e:
            logger.error(f"Lever fetch failed for '{self.company_slug}': {e}")
            return []

        postings = []
        for job in data:
            categories = job.get("categories") or {}
            description = job.get("descriptionPlain") or strip_html(job.get("description", ""))
            postings.append(
                JobPosting(
                    source=self.source_name,
                    external_id=str(job["id"]),
                    company=self.company_name,
                    title=job.get("text", ""),
                    location=categories.get("location", ""),
                    description=description,
                    apply_url=job.get("applyUrl") or job.get("hostedUrl", ""),
                    apply_type=ApplyType.form,
                    posted_date=_epoch_ms_to_dt(job.get("createdAt")),
                )
            )
        logger.info(f"Lever[{self.company_slug}]: fetched {len(postings)} postings")
        return postings
