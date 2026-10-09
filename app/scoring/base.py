from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.db.models import Job
from app.profile import Profile


@dataclass
class ScoreResult:
    score: float
    breakdown: dict
    scam_risk_flag: bool
    flag_reasons: list[str] = field(default_factory=list)


class ScorerStrategy(Protocol):
    def score(self, job: Job, profile: Profile) -> ScoreResult: ...
