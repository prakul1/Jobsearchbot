import pytest

from app.executor.gmail_client import GmailNotConfigured, _build_credentials


def test_build_credentials_raises_when_not_configured(mocker):
    mocker.patch("app.executor.gmail_client.settings.gmail_client_id", "")
    mocker.patch("app.executor.gmail_client.settings.gmail_client_secret", "")
    mocker.patch("app.executor.gmail_client.settings.gmail_refresh_token", "")

    with pytest.raises(GmailNotConfigured):
        _build_credentials()


def test_build_credentials_raises_when_partially_configured(mocker):
    mocker.patch("app.executor.gmail_client.settings.gmail_client_id", "id")
    mocker.patch("app.executor.gmail_client.settings.gmail_client_secret", "")
    mocker.patch("app.executor.gmail_client.settings.gmail_refresh_token", "refresh")

    with pytest.raises(GmailNotConfigured):
        _build_credentials()
