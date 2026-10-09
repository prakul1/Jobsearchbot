from pathlib import Path

from app.config import settings
from app.db.models import Job
from app.drafting.client import get_openai_client
from app.profile import Profile

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
SYSTEM_PROMPT_PATH = PROMPTS_DIR / "cover_letter_system.txt"
USER_TEMPLATE_PATH = PROMPTS_DIR / "cover_letter_user_template.txt"

DRAFTING_TEMPERATURE = 0.7
MAX_WORDS = 350
DESCRIPTION_CHAR_LIMIT = 6000


def _format_key_projects(profile: Profile) -> str:
    return "\n".join(f"- {p.name} ({p.stack}): {p.one_liner}" for p in profile.key_projects)


def _build_user_prompt(job: Job, profile: Profile) -> str:
    template = USER_TEMPLATE_PATH.read_text()
    return template.format(
        max_words=MAX_WORDS,
        full_name=profile.personal.full_name,
        current_title=profile.experience.current_title,
        current_employer=profile.experience.current_employer,
        total_years_experience=profile.experience.total_years_experience,
        key_skills=", ".join(profile.key_skills),
        key_projects=_format_key_projects(profile),
        company=job.company,
        title=job.title,
        location=job.location or "Not specified",
        description=(job.description or "")[:DESCRIPTION_CHAR_LIMIT],
    )


def draft_cover_letter(job: Job, profile: Profile) -> str:
    client = get_openai_client()
    system_prompt = SYSTEM_PROMPT_PATH.read_text()
    user_prompt = _build_user_prompt(job, profile)

    response = client.chat.completions.create(
        model=settings.openai_drafting_model,
        temperature=DRAFTING_TEMPERATURE,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return response.choices[0].message.content.strip()
