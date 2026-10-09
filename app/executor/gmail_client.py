from __future__ import annotations

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build

from app.config import settings

GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_TOKEN_URI = "https://oauth2.googleapis.com/token"


class GmailNotConfigured(RuntimeError):
    pass


def _build_credentials() -> Credentials:
    if not (settings.gmail_client_id and settings.gmail_client_secret and settings.gmail_refresh_token):
        raise GmailNotConfigured(
            "GMAIL_CLIENT_ID/GMAIL_CLIENT_SECRET/GMAIL_REFRESH_TOKEN not fully configured in .env. "
            "Run scripts/gmail_oauth_setup.py locally (not on the VPS) to mint a refresh token."
        )
    creds = Credentials(
        token=None,
        refresh_token=settings.gmail_refresh_token,
        token_uri=GMAIL_TOKEN_URI,
        client_id=settings.gmail_client_id,
        client_secret=settings.gmail_client_secret,
        scopes=[GMAIL_SEND_SCOPE],
    )
    # No caching here: an access token minted by refresh() is short-lived
    # (~1hr), while this process runs for days between restarts. Rebuilding
    # and refreshing on every call is cheap relative to how rarely email
    # sending actually happens (gated by the daily application cap), and
    # avoids ever handing back a stale token.
    creds.refresh(Request())
    return creds


def get_gmail_service() -> Resource:
    creds = _build_credentials()
    return build("gmail", "v1", credentials=creds, cache_discovery=False)
