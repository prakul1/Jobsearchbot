import json

from pydantic import BaseModel, Field

from app.config import settings
from app.db.models import Job
from app.drafting.client import get_openai_client

EXTRACTION_TEMPERATURE = 0.0
DESCRIPTION_CHAR_LIMIT = 8000

SENIORITY_LEVELS = [
    "intern",
    "entry_level",
    "mid",
    "senior",
    "staff",
    "principal",
    "manager",
    "unknown",
]

SYSTEM_PROMPT = (
    "You classify job postings for a job-search automation tool. Read the "
    "posting and extract structured facts only from what is stated or "
    "strongly implied in the text -- do not guess beyond it. Set "
    "scam_risk=true if the posting asks candidates to provide government "
    "ID, a passport, bank account details, or any payment/fee before an "
    "interview stage, or advertises a salary that is wildly implausible "
    "for the stated seniority level. List the specific reasons in "
    "scam_reasons when scam_risk is true."
)

_JSON_SCHEMA = {
    "name": "job_extraction",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "seniority": {"type": "string", "enum": SENIORITY_LEVELS},
            "required_skills": {"type": "array", "items": {"type": "string"}},
            "scam_risk": {"type": "boolean"},
            "scam_reasons": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["seniority", "required_skills", "scam_risk", "scam_reasons"],
        "additionalProperties": False,
    },
}


class ExtractionResult(BaseModel):
    seniority: str
    required_skills: list[str] = Field(default_factory=list)
    scam_risk: bool = False
    scam_reasons: list[str] = Field(default_factory=list)


def extract_job_info(job: Job) -> ExtractionResult:
    client = get_openai_client()
    description = (job.description or "")[:DESCRIPTION_CHAR_LIMIT]
    user_content = (
        f"Job title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n\n"
        f"Description:\n{description}"
    )

    response = client.chat.completions.create(
        model=settings.openai_scoring_model,
        temperature=EXTRACTION_TEMPERATURE,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_schema", "json_schema": _JSON_SCHEMA},
    )
    data = json.loads(response.choices[0].message.content)
    return ExtractionResult.model_validate(data)
