from app.db.models import ApplyType, Decision, Job
from app.executor.base import ApplyOutcome
from app.executor.email_sender import EmailSender
from app.executor.gmail_client import GmailNotConfigured


def make_job(**overrides) -> Job:
    defaults = dict(
        id=1,
        source="adzuna",
        external_id="1",
        company="Acme Inc",
        title="Backend Engineer",
        location="Remote",
        description="desc",
        apply_url="",
        apply_type=ApplyType.email,
        contact_email="hiring@acme.example.com",
    )
    defaults.update(overrides)
    return Job(**defaults)


def make_decision(**overrides) -> Decision:
    defaults = dict(id=1, job_id=1, score=90.0, scam_risk_flag=False, draft_text="Hi team, excited to apply.")
    defaults.update(overrides)
    return Decision(**defaults)


def profile_with_resume(sample_profile, resume_path: str):
    return sample_profile.model_copy(
        update={"documents": sample_profile.documents.model_copy(update={"resume": resume_path})}
    )


def _make_resume(tmp_path):
    resume = tmp_path / "resume.pdf"
    resume.write_text("dummy resume content")
    return str(resume)


def test_missing_contact_email_routes_to_manual_review(sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    job = make_job(contact_email="")
    result = EmailSender().apply(job, make_decision(), profile, dry_run=True)
    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "contact_email" in result.reason


def test_missing_draft_text_routes_to_manual_review(sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    result = EmailSender().apply(make_job(), make_decision(draft_text=None), profile, dry_run=True)
    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "draft_text" in result.reason


def test_missing_resume_file_routes_to_manual_review(sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, str(tmp_path / "does_not_exist.pdf"))
    result = EmailSender().apply(make_job(), make_decision(), profile, dry_run=True)
    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "Resume file not found" in result.reason


def test_dry_run_never_calls_gmail_api(mocker, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    get_service = mocker.patch("app.executor.email_sender.get_gmail_service")

    result = EmailSender().apply(make_job(), make_decision(), profile, dry_run=True)

    assert result.outcome == ApplyOutcome.dry_run_ok
    get_service.assert_not_called()


def test_successful_send_calls_gmail_api_and_returns_submitted(mocker, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    fake_service = mocker.MagicMock()
    mocker.patch("app.executor.email_sender.get_gmail_service", return_value=fake_service)

    result = EmailSender().apply(make_job(), make_decision(), profile, dry_run=False)

    assert result.outcome == ApplyOutcome.submitted
    fake_service.users.return_value.messages.return_value.send.assert_called_once()
    call_kwargs = fake_service.users.return_value.messages.return_value.send.call_args.kwargs
    assert call_kwargs["userId"] == "me"
    assert "raw" in call_kwargs["body"]


def test_gmail_not_configured_routes_to_manual_review(mocker, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    mocker.patch(
        "app.executor.email_sender.get_gmail_service",
        side_effect=GmailNotConfigured("not configured"),
    )

    result = EmailSender().apply(make_job(), make_decision(), profile, dry_run=False)
    assert result.outcome == ApplyOutcome.needs_manual_review


def test_gmail_send_error_routes_to_manual_review(mocker, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    fake_service = mocker.MagicMock()
    fake_service.users.return_value.messages.return_value.send.return_value.execute.side_effect = RuntimeError(
        "quota exceeded"
    )
    mocker.patch("app.executor.email_sender.get_gmail_service", return_value=fake_service)

    result = EmailSender().apply(make_job(), make_decision(), profile, dry_run=False)
    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "quota exceeded" in result.reason
