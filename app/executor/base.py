from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Protocol

from app.db.models import Decision, Job
from app.profile import Profile


class ApplyOutcome(str, enum.Enum):
    submitted = "submitted"
    dry_run_ok = "dry_run_ok"
    needs_manual_review = "needs_manual_review"
    needs_manual_application = "needs_manual_application"


@dataclass
class ApplyResult:
    outcome: ApplyOutcome
    reason: str = ""


class FormFiller(Protocol):
    platform: str

    def apply(self, job: Job, decision: Decision, profile: Profile, dry_run: bool) -> ApplyResult: ...
