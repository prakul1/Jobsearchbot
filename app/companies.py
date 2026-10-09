from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class AdzunaSearch(BaseModel):
    keywords: str
    location: str


class CompaniesConfig(BaseModel):
    greenhouse: list[str] = Field(default_factory=list)
    lever: list[str] = Field(default_factory=list)
    adzuna_searches: list[AdzunaSearch] = Field(default_factory=list)


class CompaniesLoadError(RuntimeError):
    pass


def load_companies(path: str | Path) -> CompaniesConfig:
    companies_path = Path(path)
    if not companies_path.exists():
        raise CompaniesLoadError(
            f"Companies file not found at '{companies_path}'. "
            "Copy companies.yaml.example to companies.yaml and fill in slugs/searches."
        )
    try:
        raw = yaml.safe_load(companies_path.read_text()) or {}
    except yaml.YAMLError as e:
        raise CompaniesLoadError(f"Could not parse '{companies_path}' as YAML: {e}") from e
    return CompaniesConfig.model_validate(raw)
