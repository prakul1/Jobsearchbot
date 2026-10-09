from types import SimpleNamespace

from app.db.models import ApplyType, Job
from app.drafting.draft import draft_cover_letter


def _fake_response(text: str):
    message = SimpleNamespace(content=text)
    choice = SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice])


def make_job(**overrides) -> Job:
    defaults = dict(
        source="greenhouse",
        external_id="1",
        company="Acme Inc",
        title="LLM Engineer",
        location="Remote",
        description="Build RAG pipelines with LangChain.",
        apply_url="https://example.com/1",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return Job(**defaults)


def test_draft_cover_letter_returns_stripped_text(mocker, sample_profile):
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response("  Hi team, ...  ")
    mocker.patch("app.drafting.draft.get_openai_client", return_value=fake_client)

    result = draft_cover_letter(make_job(), sample_profile)
    assert result == "Hi team, ..."


def test_draft_cover_letter_includes_job_and_profile_details_in_prompt(mocker, sample_profile):
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response("draft")
    mocker.patch("app.drafting.draft.get_openai_client", return_value=fake_client)

    draft_cover_letter(make_job(title="LLM Engineer", company="Acme Inc"), sample_profile)

    call_kwargs = fake_client.chat.completions.create.call_args.kwargs
    system_message = call_kwargs["messages"][0]["content"]
    user_message = call_kwargs["messages"][1]["content"]
    assert "cover letter" in system_message.lower() or "career copywriter" in system_message.lower()
    assert "LLM Engineer" in user_message
    assert "Acme Inc" in user_message
    assert sample_profile.personal.full_name in user_message
    assert call_kwargs["temperature"] == 0.7


def test_draft_cover_letter_truncates_long_description(mocker, sample_profile):
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response("draft")
    mocker.patch("app.drafting.draft.get_openai_client", return_value=fake_client)

    draft_cover_letter(make_job(description="y" * 20000), sample_profile)

    user_message = fake_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert len(user_message) < 20000
