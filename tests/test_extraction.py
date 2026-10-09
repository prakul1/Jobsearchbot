import json
from types import SimpleNamespace

from app.db.models import ApplyType, Job
from app.drafting.extraction import ExtractionResult, extract_job_info


def _fake_response(payload: dict):
    message = SimpleNamespace(content=json.dumps(payload))
    choice = SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice])


def make_job(**overrides) -> Job:
    defaults = dict(
        source="greenhouse",
        external_id="1",
        company="Acme Inc",
        title="Backend Engineer",
        location="Remote",
        description="Great entry level role.",
        apply_url="https://example.com/1",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return Job(**defaults)


def test_extract_job_info_parses_valid_response(mocker):
    payload = {
        "seniority": "entry_level",
        "required_skills": ["Python", "SQL"],
        "scam_risk": False,
        "scam_reasons": [],
    }
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response(payload)
    mocker.patch("app.drafting.extraction.get_openai_client", return_value=fake_client)

    result = extract_job_info(make_job())

    assert isinstance(result, ExtractionResult)
    assert result.seniority == "entry_level"
    assert result.required_skills == ["Python", "SQL"]
    assert result.scam_risk is False

    call_kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert call_kwargs["response_format"]["type"] == "json_schema"
    assert call_kwargs["temperature"] == 0.0


def test_extract_job_info_scam_risk_true(mocker):
    payload = {
        "seniority": "entry_level",
        "required_skills": [],
        "scam_risk": True,
        "scam_reasons": ["asks for passport before interview"],
    }
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response(payload)
    mocker.patch("app.drafting.extraction.get_openai_client", return_value=fake_client)

    result = extract_job_info(make_job(description="Please send your passport scan."))
    assert result.scam_risk is True
    assert result.scam_reasons == ["asks for passport before interview"]


def test_extract_job_info_truncates_long_description(mocker):
    fake_client = mocker.MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response(
        {"seniority": "unknown", "required_skills": [], "scam_risk": False, "scam_reasons": []}
    )
    mocker.patch("app.drafting.extraction.get_openai_client", return_value=fake_client)

    extract_job_info(make_job(description="x" * 20000))

    sent_user_message = fake_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert len(sent_user_message) < 20000
