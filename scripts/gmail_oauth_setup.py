"""One-time script to mint a Gmail API refresh token for the job agent's
EmailSender. Run this LOCALLY, on a machine with a browser -- never on the
headless VPS, since it needs to open a browser tab for you to approve
access.

Prerequisites:
  1. Create a Google Cloud project: https://console.cloud.google.com/
  2. Enable the Gmail API for that project (APIs & Services > Library).
  3. Configure the OAuth consent screen (External is fine for personal
     use; add your own Google account as a test user).
  4. Create credentials (APIs & Services > Credentials > Create Credentials
     > OAuth client ID), Application type = Desktop app. Note the client
     ID and client secret shown after creation.

Usage:
  python scripts/gmail_oauth_setup.py <client_id> <client_secret>

This opens a browser tab, asks you to sign in and approve "send email as
you" access, then prints the three GMAIL_* values to paste into .env.
Only the gmail.send scope is requested -- this token can send mail as you,
nothing else (no read access to your inbox).
"""

import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python scripts/gmail_oauth_setup.py <client_id> <client_secret>")
        sys.exit(1)

    client_id, client_secret = sys.argv[1], sys.argv[2]
    client_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }

    flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
    creds = flow.run_local_server(port=0)

    print("\nSuccess. Add these to your .env:\n")
    print(f"GMAIL_CLIENT_ID={client_id}")
    print(f"GMAIL_CLIENT_SECRET={client_secret}")
    print(f"GMAIL_REFRESH_TOKEN={creds.refresh_token}")
    print("GMAIL_SENDER_ADDRESS=<your gmail address>")


if __name__ == "__main__":
    main()
