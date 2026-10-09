from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.db.models import ApplyType


@dataclass
class JobPosting:
    source: str
    external_id: str
    company: str
    title: str
    location: str
    description: str
    apply_url: str
    apply_type: ApplyType
    contact_email: str | None = None
    posted_date: datetime | None = None


class JobSourceAdapter(Protocol):
    source_name: str

    def fetch(self) -> list[JobPosting]: ...
