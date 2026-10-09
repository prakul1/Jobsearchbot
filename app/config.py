from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    profile_path: str = "profile.yaml"

    database_url: str = "postgresql+psycopg2://jobbot:jobbot@localhost:5432/jobbot"

    openai_api_key: str = ""
    openai_scoring_model: str = "gpt-4o-mini"
    openai_drafting_model: str = "gpt-4o-mini"

    # Caps how many decisions get drafted (and therefore dispatched to
    # Telegram) per pipeline cycle -- separate from profile.yaml's
    # daily_application_cap, which caps actual sends in Phase 7. Keep this
    # low while testing to avoid spending OpenAI credits and flooding
    # Telegram on every cycle.
    max_drafts_per_cycle: int = 20

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    usajobs_api_key: str = ""
    usajobs_user_agent: str = ""

    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""
    gmail_sender_address: str = ""

    # Safety net for the Playwright form-filler: when true (the default),
    # FormFiller.apply() fills out the entire form but stops just short of
    # clicking Submit, so nothing is ever actually sent to a real employer
    # until this is deliberately flipped to false in .env.
    form_fill_dry_run: bool = True

    # Same idea for EmailSender: when true (the default), the email is
    # fully composed (subject, body, resume attachment) but never actually
    # handed to the Gmail API.
    email_send_dry_run: bool = True


settings = Settings()
