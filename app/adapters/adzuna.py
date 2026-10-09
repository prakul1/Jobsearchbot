from pathlib import Path

from loguru import logger

from app.adapters.base import JobPosting
from app.adapters.http import get_json
from app.adapters.rate_limit import MonthlyCallLimiter
from app.adapters.util import parse_iso_date, strip_html
from app.config import settings
from app.db.models import ApplyType

ADZUNA_FREE_TIER_MONTHLY_CALLS = 1000
USAGE_FILE = Path("data/adzuna_usage.json")


class AdzunaAdapter:
    source_name = "adzuna"

    def __init__(
        self,
        keywords: str,
        location: str,
        country: str = "in",
        results_per_page: int = 50,
        limiter: MonthlyCallLimiter | None = None,
    ):
        self.keywords = keywords
        self.location = location
        self.country = country
        self.results_per_page = results_per_page
        self.limiter = limiter or MonthlyCallLimiter(USAGE_FILE, ADZUNA_FREE_TIER_MONTHLY_CALLS)

    def fetch(self) -> list[JobPosting]:
        if not settings.adzuna_app_id or not settings.adzuna_app_key:
            logger.warning("Adzuna adapter skipped: ADZUNA_APP_ID/ADZUNA_APP_KEY not configured")
            return []

        if self.limiter.remaining() <= 0:
            logger.warning("Adzuna monthly free-tier call limit reached; skipping fetch")
            return []

        url = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/1"
        params = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "what": self.keywords,
            "where": self.location,
            "results_per_page": self.results_per_page,
            "content-type": "application/json",
        }
        try:
            data = get_json(url, params=params)
        except Exception as e:
            logger.error(f"Adzuna fetch failed for '{self.keywords}' in '{self.location}': {e}")
            return []
        finally:
            self.limiter.record_call()

        postings = []
        for result in data.get("results", []):
            company = (result.get("company") or {}).get("display_name", "")
            location = (result.get("location") or {}).get("display_name", "")
            postings.append(
                JobPosting(
                    source=self.source_name,
                    external_id=str(result["id"]),
                    company=company,
                    title=result.get("title", ""),
                    location=location,
                    description=strip_html(result.get("description", "")),
                    apply_url=result.get("redirect_url", ""),
                    apply_type=ApplyType.form,
                    posted_date=parse_iso_date(result.get("created")),
                )
            )
        logger.info(
            f"Adzuna[{self.keywords!r} @ {self.location!r}]: fetched {len(postings)} postings "
            f"({self.limiter.remaining()} calls remaining this month)"
        )
        return postings
