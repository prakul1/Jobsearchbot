from loguru import logger

from app.adapters.base import JobPosting
from app.adapters.http import get_json
from app.adapters.util import parse_iso_date, strip_html
from app.db.models import ApplyType


class GreenhouseAdapter:
    source_name = "greenhouse"

    def __init__(self, company_slug: str, company_name: str | None = None):
        self.company_slug = company_slug
        self.company_name = company_name or company_slug

    def fetch(self) -> list[JobPosting]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{self.company_slug}/jobs"
        try:
            data = get_json(url, params={"content": "true"})
        except Exception as e:
            logger.error(f"Greenhouse fetch failed for '{self.company_slug}': {e}")
            return []

        postings = []
        for job in data.get("jobs", []):
            postings.append(
                JobPosting(
                    source=self.source_name,
                    external_id=str(job["id"]),
                    company=self.company_name,
                    title=job.get("title", ""),
                    location=(job.get("location") or {}).get("name", ""),
                    description=strip_html(job.get("content", "")),
                    apply_url=job.get("absolute_url", ""),
                    apply_type=ApplyType.form,
                    posted_date=parse_iso_date(job.get("first_published") or job.get("updated_at")),
                )
            )
        logger.info(f"Greenhouse[{self.company_slug}]: fetched {len(postings)} postings")
        return postings
