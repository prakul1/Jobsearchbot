import json
from datetime import datetime, timezone
from pathlib import Path


class MonthlyCallLimiter:
    """Tracks API calls per calendar month against a fixed cap, persisted to
    disk so the count survives container restarts."""

    def __init__(self, path: Path, monthly_limit: int):
        self.path = path
        self.monthly_limit = monthly_limit
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _current_month(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    def _load_count(self) -> int:
        if not self.path.exists():
            return 0
        try:
            data = json.loads(self.path.read_text())
        except (json.JSONDecodeError, OSError):
            return 0
        return data.get(self._current_month(), 0)

    def remaining(self) -> int:
        return max(0, self.monthly_limit - self._load_count())

    def record_call(self) -> None:
        month = self._current_month()
        data = {month: self._load_count() + 1}
        self.path.write_text(json.dumps(data))
