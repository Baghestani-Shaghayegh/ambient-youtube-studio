"""
reschedule_video.py

Change the scheduled publish time of an already-uploaded (private/scheduled) YouTube video.
Reuses token_manage.json (youtube.force-ssl scope) from update_video_metadata.py.

Usage:
  python execution/reschedule_video.py --video-id VIDEO_ID --schedule "2026-07-03T20:00:00"
"""

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

BASE_DIR = Path(__file__).parent.parent
CREDENTIALS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token_manage.json"
# Full grant: token_manage.json is shared — see update_video_metadata.py (2026-09-17).
SCOPES = ["https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]


def get_client():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def main():
    ap = argparse.ArgumentParser(description="Reschedule an existing YouTube video")
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--schedule", required=True, help="ISO datetime, UTC, e.g. 2026-07-03T20:00:00")
    args = ap.parse_args()

    yt = get_client()
    resp = yt.videos().list(id=args.video_id, part="status").execute()
    if not resp.get("items"):
        print(f"ERROR: video {args.video_id} not found.")
        sys.exit(1)
    status = resp["items"][0]["status"]

    old_publish_at = status.get("publishAt", "(none / already public)")
    status["privacyStatus"] = "private"
    status["publishAt"] = f"{args.schedule}Z" if not args.schedule.endswith("Z") else args.schedule

    yt.videos().update(part="status", body={"id": args.video_id, "status": status}).execute()
    print(f"Rescheduled {args.video_id}")
    print(f"  old: {old_publish_at}")
    print(f"  new: {status['publishAt']}")


if __name__ == "__main__":
    main()
