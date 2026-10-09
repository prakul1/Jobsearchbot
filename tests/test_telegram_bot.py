from types import SimpleNamespace

from app.db.models import ApplyType, Job
from app.telegram_bot.bot import (
    TELEGRAM_MESSAGE_CHAR_LIMIT,
    _decision_keyboard,
    _decision_message_text,
    _is_authorized,
)


def make_job(**overrides) -> Job:
    defaults = dict(
        source="greenhouse",
        external_id="1",
        company="Acme & Co <Ventures>",
        title="Backend Engineer (Ruby)",
        location="Remote - US",
        description="desc",
        apply_url="https://example.com/1?ref=test&x=1",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return Job(**defaults)


def make_decision(**overrides):
    defaults = dict(id=42, score=88.0, scam_risk_flag=False, draft_text="Hi team, I'd love to join.")
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_message_text_escapes_html_special_characters():
    job = make_job()
    decision = make_decision()
    text = _decision_message_text(job, decision)
    assert "Acme &amp; Co &lt;Ventures&gt;" in text
    assert "<Ventures>" not in text
    assert "Backend Engineer (Ruby)" in text
    assert "88/100" in text
    assert "No red flags" in text


def test_message_text_flags_scam_risk():
    job = make_job()
    decision = make_decision(scam_risk_flag=True)
    text = _decision_message_text(job, decision)
    assert "RED FLAG" in text


def test_message_text_includes_apply_link():
    job = make_job(apply_url="https://example.com/job/1")
    decision = make_decision()
    text = _decision_message_text(job, decision)
    assert 'href="https://example.com/job/1"' in text


def test_message_text_omits_link_when_no_apply_url():
    job = make_job(apply_url="")
    decision = make_decision()
    text = _decision_message_text(job, decision)
    assert "href=" not in text


def test_message_text_truncates_long_draft():
    job = make_job()
    decision = make_decision(draft_text="x" * 10000)
    text = _decision_message_text(job, decision)
    assert len(text) <= TELEGRAM_MESSAGE_CHAR_LIMIT + 50
    assert "truncated" in text


def test_decision_keyboard_encodes_decision_id_in_callback_data():
    markup = _decision_keyboard(42)
    callback_datas = [button.callback_data for row in markup.inline_keyboard for button in row]
    assert callback_datas == ["approve:42", "reject:42", "edit:42"]


def test_is_authorized_matches_configured_chat_id(mocker):
    mocker.patch("app.telegram_bot.bot.settings.telegram_chat_id", "12345")
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=12345))
    assert _is_authorized(update)


def test_is_authorized_rejects_other_chat_id(mocker):
    mocker.patch("app.telegram_bot.bot.settings.telegram_chat_id", "12345")
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=99999))
    assert not _is_authorized(update)


def test_is_authorized_rejects_missing_chat():
    update = SimpleNamespace(effective_chat=None)
    assert not _is_authorized(update)
