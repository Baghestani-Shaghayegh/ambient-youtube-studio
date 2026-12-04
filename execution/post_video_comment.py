"""
post_video_comment.py

Posts a top-level comment as the channel owner on one or more videos.

Why this needs its own token: commentThreads.insert requires the
`youtube.force-ssl` scope, which none of the existing tokens carry
(token_manage.json has youtube + youtube.upload + yt-analytics.readonly and
returns 403 insufficientPermissions). So this script keeps its own
token_comment.json and will open a browser once to authorise it.

NOTE: the YouTube Data API cannot PIN a comment. Owner comments are surfaced,
but pinning is a manual step in YouTube Studio afterwards.

Usage:
  # comment on specific videos
  python execution/post_video_comment.py --text "..." --videos abc123 def456

  # comment on every public long video on the channel
  python execution/post_video_comment.py --text "..." --all-long

  # see what would happen without posting
  python execution/post_video_comment.py --text "..." --all-long --dry-run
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
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

BASE_DIR = Path(__file__).parent.parent
TOKEN_PATH = BASE_DIR / "token_comment.json"
CREDS_PATH = BASE_DIR / "credentials.json"

# force-ssl is the one that actually permits writing comments; youtube is kept so
# the same token can also list the channel's uploads.
SCOPES = [
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube",
]


def get_creds():
    creds = None
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        except (ValueError, KeyError):
            creds = None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_PATH.write_text(creds.to_json())
            return creds
        except RefreshError:
            pass  # fall through to a fresh browser consent
    print("Authorising comment access (one-time browser step)...")
    flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_PATH), SCOPES)
    creds = flow.run_local_server(port=0)
    TOKEN_PATH.write_text(creds.to_json())
    return creds


def all_long_public(yt):
    """Every public video on the channel longer than 5 minutes."""
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        token = r.get("nextPageToken")
        if not token:
            break
    out = []
    for i in range(0, len(ids), 50):
        for it in yt.videos().list(part="snippet,contentDetails,status",
                                   id=",".join(ids[i:i + 50])).execute()["items"]:
            dur = it["contentDetails"]["duration"]
            if ("H" in dur or "M" in dur) and it["status"]["privacyStatus"] == "public":
                out.append((it["id"], it["snippet"]["title"]))
    return out


def already_commented(yt, video_id, text):
    """Avoid posting the same comment twice if the script is re-run."""
    try:
        r = yt.commentThreads().list(part="snippet", videoId=video_id,
                                     maxResults=100, textFormat="plainText").execute()
    except HttpError:
        return False
    for t in r.get("items", []):
        if t["snippet"]["topLevelComment"]["snippet"]["textOriginal"].strip() == text.strip():
            return True
    return False


def main():
    p = argparse.ArgumentParser(description="Post an owner comment on videos")
    p.add_argument("--text", required=True, help="Comment body")
    p.add_argument("--videos", nargs="*", default=[], help="Video IDs")
    p.add_argument("--all-long", action="store_true",
                   help="Every public video longer than 5 minutes")
    p.add_argument("--dry-run", action="store_true", help="Show targets, post nothing")
    args = p.parse_args()

    yt = build("youtube", "v3", credentials=get_creds())

    targets = [(v, "") for v in args.videos]
    if args.all_long:
        targets += all_long_public(yt)
    if not targets:
        print("No videos given. Use --videos or --all-long.")
        sys.exit(1)

    print(f"\n{len(targets)} video(s) targeted\n")
    posted = skipped = failed = 0
    for vid, title in targets:
        label = f"{vid}  {title[:50]}"
        if args.dry_run:
            print(f"  would comment  {label}")
            continue
        if already_commented(yt, vid, args.text):
            skipped += 1
            print(f"  already there  {label}")
            continue
        try:
            yt.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": vid,
                "topLevelComment": {"snippet": {"textOriginal": args.text}}}}).execute()
            posted += 1
            print(f"  posted         {label}")
        except HttpError as e:
            failed += 1
            reason = ""
            try:
                reason = json.loads(e.content.decode())["error"]["errors"][0]["reason"]
            except Exception:
                reason = str(e)[:60]
            print(f"  FAILED         {label}  ({reason})")

    if not args.dry_run:
        print(f"\nposted {posted}, already present {skipped}, failed {failed}")
        if posted:
            print("Pinning must be done by hand in YouTube Studio; the API cannot pin.")


if __name__ == "__main__":
    main()
