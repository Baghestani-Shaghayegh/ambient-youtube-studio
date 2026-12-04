"""
authorize.py

One browser sign-in that restores EVERY YouTube permission this project needs,
and writes the result to all the token files the other scripts read.

Why this exists: the Google Cloud OAuth consent screen for this project is still
in "Testing" status, so refresh tokens die after 7 days. When they do, every
write fails at once (uploads, playlists, thumbnails, comments) and each script
used to open its own browser flow with its own narrow scope set. That produced
three separate half-dead tokens with different permissions, and failures that
look like bugs but are just expiry.

  python execution/authorize.py            # authorise, write all token files
  python execution/authorize.py --check    # report what each token can do

THE FIX FOR 7-DAY EXPIRY: move the OAuth app to "In production" (Google Cloud >
Google Auth Platform > Audience > Publish app). Then refresh tokens stop expiring
after 7 days. Publishing asks for a home page and a privacy policy URL: the
privacy-page/ folder in this repo is a ready template you can host free on GitHub
Pages (docs/setup.md > Step 4). Keep those pages online afterwards.
If a token still dies after that, it was revoked (password change, or removed at
myaccount.google.com/permissions) — just run this script again.
"""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError

BASE_DIR = Path(__file__).parent.parent
CREDS_PATH = BASE_DIR / "credentials.json"

# Everything the project needs, in one grant.
SCOPES = [
    "https://www.googleapis.com/auth/youtube",              # playlists, metadata edits
    "https://www.googleapis.com/auth/youtube.upload",        # uploads, thumbnails
    "https://www.googleapis.com/auth/youtube.force-ssl",     # posting comments
    "https://www.googleapis.com/auth/yt-analytics.readonly", # analytics reports
]

# Every token file the other scripts read, so one sign-in fixes all of them.
TOKEN_FILES = [
    BASE_DIR / "token_manage.json",   # playlists, metadata (assemble/update tools)
    BASE_DIR / "token_upload.json",   # upload_to_youtube.py
    BASE_DIR / "token_yt.json",       # your_channel_analytics.py
    BASE_DIR / "token_comment.json",  # post_video_comment.py
]

CAPABILITIES = {
    "upload / thumbnails": "https://www.googleapis.com/auth/youtube.upload",
    "playlists / edits": "https://www.googleapis.com/auth/youtube",
    "comments": "https://www.googleapis.com/auth/youtube.force-ssl",
    "analytics": "https://www.googleapis.com/auth/yt-analytics.readonly",
}


def check():
    """Report, per token file, whether it is alive and what it can do."""
    for path in TOKEN_FILES:
        if not path.exists():
            print(f"{path.name:<22} missing")
            continue
        try:
            granted = set(json.loads(path.read_text()).get("scopes") or [])
        except (ValueError, OSError):
            print(f"{path.name:<22} unreadable")
            continue
        try:
            creds = Credentials.from_authorized_user_file(str(path), list(granted))
            if not creds.valid and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            state = "ALIVE"
        except RefreshError:
            state = "EXPIRED"
        except Exception:
            state = "BROKEN"
        can = [name for name, scope in CAPABILITIES.items() if scope in granted]
        print(f"{path.name:<22} {state:<8} {', '.join(can) if can else '(no write scopes)'}")


def authorize():
    if not CREDS_PATH.exists():
        print(f"ERROR: {CREDS_PATH} not found — needed for the OAuth flow.")
        sys.exit(1)
    print("Opening a browser to authorise. Approve every permission it asks for.\n")
    flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_PATH), SCOPES)
    creds = flow.run_local_server(port=0)
    payload = creds.to_json()
    for path in TOKEN_FILES:
        path.write_text(payload)
        print(f"  wrote {path.name}")
    print("\nAll tokens refreshed. Uploads, playlists, thumbnails, comments and "
          "analytics should all work now.")
    print("The app is in production, so these should not expire on their own.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Refresh all YouTube tokens in one sign-in")
    p.add_argument("--check", action="store_true", help="Report token health, change nothing")
    args = p.parse_args()
    check() if args.check else authorize()
