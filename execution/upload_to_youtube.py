"""
upload_to_youtube.py

Uploads a video to YouTube with metadata and optional scheduled publishing.
First run opens a browser for one-time OAuth authentication.
Token saved as token_upload.json for future runs.

Usage:
  python execution/upload_to_youtube.py \
    --video ".tmp/final_01.mp4" \
    --metadata ".tmp/metadata_01.json" \
    --schedule "2026-06-06T18:00:00"   # optional, UTC time

  python execution/upload_to_youtube.py \
    --video ".tmp/final_01.mp4" \
    --metadata ".tmp/metadata_01.json" \
    --publish-now                        # go live immediately
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

BASE_DIR = Path(__file__).parent.parent
CREDENTIALS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token_upload.json"

# Upload scope — allows uploading and setting status/schedule
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

MUSIC_CATEGORY_ID = "10"   # Music


def get_youtube_client():
    """Authenticate and return YouTube API client.
    Opens browser for auth on first run, uses saved token after that."""
    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"credentials.json not found at {CREDENTIALS_FILE}\n"
                    "Download it from Google Cloud Console → APIs & Services → Credentials"
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_FILE.write_text(creds.to_json())
        print(f"Auth token saved: {TOKEN_FILE}")

    return build("youtube", "v3", credentials=creds)


def upload_video(
    video_path: Path,
    title: str,
    description: str,
    tags: list,
    publish_at: str = None,   # ISO datetime string in UTC, e.g. "2026-06-06T18:00:00"
    publish_now: bool = False,
) -> dict:
    """
    Upload video to YouTube.
    - publish_at: schedule for specific time (video stays private until then)
    - publish_now: make public immediately
    - neither: upload as private (you publish manually)
    Returns dict with video_id and url.
    """
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    youtube = get_youtube_client()

    # Build status
    if publish_now:
        status = {"privacyStatus": "public"}
    elif publish_at:
        status = {
            "privacyStatus": "private",
            "publishAt": publish_at if publish_at.endswith("Z") else publish_at + "Z",
        }
    else:
        status = {"privacyStatus": "private"}

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": MUSIC_CATEGORY_ID,
            "defaultLanguage": "en",
        },
        "status": status,
    }

    size_mb = video_path.stat().st_size / 1024 / 1024
    print(f"\nUploading: {video_path.name} ({size_mb:.0f} MB)")
    print(f"Title: {title}")
    if publish_at:
        print(f"Scheduled: {publish_at} UTC")
    elif publish_now:
        print("Publishing: immediately (public)")
    else:
        print("Status: private (publish manually)")

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=5 * 1024 * 1024,   # 5MB chunks
        resumable=True,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    # Transient network errors (timeouts, connection resets, 5xx) shouldn't kill a
    # multi-GB upload outright — retry the failing chunk with backoff. This resumes
    # the same resumable-upload session (googleapiclient tracks byte offset
    # internally), so a blip doesn't cost the bytes already sent.
    import socket
    import ssl
    import time as time_mod
    import httplib2
    # httplib2 wraps DNS failures in ServerNotFoundError, which subclasses Exception
    # (NOT OSError), so socket.error does not cover it. A 2026-09-05 upload died at 34%
    # of 14 GB because of exactly that: the connection blipped, DNS stopped resolving,
    # and this list let the error through — leaving an empty but still-SCHEDULED video
    # on the channel. Keep httplib2's error base in here.
    RETRIABLE_EXCEPTIONS = (socket.error, ssl.SSLError, TimeoutError, ConnectionError,
                            httplib2.error.ServerNotFoundError)
    RETRIABLE_STATUS_CODES = (500, 502, 503, 504)
    max_retries = 8

    response = None
    retry_count = 0
    session_restarts = 0
    while response is None:
        try:
            status_obj, response = request.next_chunk()
            if status_obj:
                pct = int(status_obj.progress() * 100)
                print(f"  {pct}% uploaded...", end="\r")
            retry_count = 0  # reset after a successful chunk
        except HttpError as e:
            # 410 GONE = YouTube threw the resumable session away (it happened at ~65% of a
            # 10.9 GB upload on 2026-09-30). The byte offset is meaningless now, so resuming
            # is impossible — the only recovery is a brand-new session from byte 0.
            if e.resp.status in (404, 410) and session_restarts < 3:
                session_restarts += 1
                print(f"\n  YouTube dropped the upload session (HTTP {e.resp.status}). "
                      f"Starting it again from the beginning "
                      f"(restart {session_restarts}/3)...")
                time_mod.sleep(15)
                media = MediaFileUpload(str(video_path), mimetype="video/mp4",
                                        chunksize=5 * 1024 * 1024, resumable=True)
                request = youtube.videos().insert(part="snippet,status", body=body,
                                                  media_body=media)
                retry_count = 0
            elif e.resp.status in RETRIABLE_STATUS_CODES and retry_count < max_retries:
                retry_count += 1
                wait = min(2 ** retry_count, 60)
                print(f"\n  Upload error (HTTP {e.resp.status}), retrying in {wait}s "
                      f"(attempt {retry_count}/{max_retries})...")
                time_mod.sleep(wait)
            else:
                raise
        except RETRIABLE_EXCEPTIONS as e:
            if retry_count < max_retries:
                retry_count += 1
                wait = min(2 ** retry_count, 60)
                print(f"\n  Network error ({e}), retrying in {wait}s "
                      f"(attempt {retry_count}/{max_retries})...")
                time_mod.sleep(wait)
            else:
                raise

    video_id = response["id"]
    url = f"https://www.youtube.com/watch?v={video_id}"

    print(f"\n✓ Upload complete!")
    print(f"  Video ID : {video_id}")
    print(f"  URL      : {url}")

    return {"video_id": video_id, "url": url, "title": title}


from channel_config import cfg
MIN_HEIGHT = int(cfg("upload.min_height", 2160))   # 4K by default, see enforce_quality()
MIN_THUMB_KB = 60          # below this a 1280x720 JPEG is visibly compressed


def probe(path, entries, stream="v:0"):
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream,
                          "-show_entries", entries, "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True).stdout
    return [x for x in out.split() if x]


def enforce_quality(video_path: Path, thumb_path: Path = None, allow_hd: bool = False):
    """
    THE 4K RULE: nothing below upload.min_height (channel.yaml, default 2160) is uploaded.

    YouTube picks its encoder from the resolution you upload: a 2160p upload gets VP9/AV1
    at a high bitrate, a 1080p one gets cheap H.264, and even viewers watching at 1080p see
    the difference. Our first 28 videos went out at 1080p and cannot be fixed without a
    re-upload, so the gate lives here, in the one place every upload passes through.
    The assembly scripts upscale to 2160p by default, so this rarely bites.
    """
    dims = probe(video_path, "stream=width,height")
    if len(dims) < 2:
        sys.exit(f"ERROR: could not read the video stream of {video_path.name}")
    w, h = int(dims[0]), int(dims[1])
    has_audio = bool(probe(video_path, "stream=codec_type", stream="a:0"))
    gb = video_path.stat().st_size / 1024 ** 3
    print(f"Quality check: {w}x{h}, {'audio ok' if has_audio else 'NO AUDIO'}, {gb:.1f} GB")

    if h < MIN_HEIGHT:
        if not allow_hd:
            sys.exit(f"REFUSED: {w}x{h} is below the minimum height {MIN_HEIGHT} (upload.min_height).\n"
                     f"  Re-render with --target-height 2160. YouTube gives 1080p uploads a\n"
                     f"  much weaker encoder, so it looks worse even for 1080p viewers.\n"
                     f"  If this one really must go out as is, re-run with --allow-hd.")
        print("  WARNING: uploading below 4K because --allow-hd was passed")
    if not has_audio:
        sys.exit("REFUSED: the file has no audio track.")

    if thumb_path:
        if not thumb_path.exists():
            sys.exit(f"ERROR: thumbnail not found: {thumb_path}")
        td = probe(thumb_path, "stream=width,height")
        tw, th = int(td[0]), int(td[1])
        kb = thumb_path.stat().st_size / 1024
        print(f"Thumbnail: {tw}x{th}, {kb:.0f} KB")
        if (tw, th) != (1280, 720):
            sys.exit(f"REFUSED: thumbnail is {tw}x{th}. YouTube stores 1280x720 — use exactly that.")
        if kb > 2048:
            sys.exit(f"REFUSED: thumbnail is {kb:.0f} KB, over YouTube's 2 MB limit.")
        if kb < MIN_THUMB_KB:
            sys.exit(f"REFUSED: thumbnail is only {kb:.0f} KB — that is a heavily compressed\n"
                     f"  image. Re-export it at high quality (ffmpeg -q:v 2).")
        sys.path.insert(0, str(Path(__file__).parent))
        from check_thumbnail import check          # the place/light rule
        if check(thumb_path):
            sys.exit("REFUSED: the thumbnail breaks the thumbnail rule (see above).")


def probe_seconds(path: Path) -> float:
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def main():
    parser = argparse.ArgumentParser(description="Upload video to YouTube")
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--metadata", required=True, help="Path to metadata JSON file")
    parser.add_argument("--schedule", default="",
                        help="Schedule publish time in UTC (e.g. 2026-06-06T18:00:00)")
    parser.add_argument("--publish-now", action="store_true",
                        help="Make video public immediately")
    parser.add_argument("--thumbnail", default="",
                        help="Thumbnail to quality-check (and it is checked before upload)")
    parser.add_argument("--allow-hd", action="store_true",
                        help="Override the 4K rule for one upload — say why in the history log")
    parser.add_argument("--no-playlist", action="store_true",
                        help="Skip adding the video to its matching-length playlist")
    parser.add_argument("--no-short", action="store_true",
                        help="Skip making + scheduling the companion Short (long videos only)")
    args = parser.parse_args()

    video_path = Path(args.video).expanduser().resolve()
    metadata_path = Path(args.metadata).expanduser().resolve()

    if not metadata_path.exists():
        print(f"ERROR: metadata file not found: {metadata_path}")
        sys.exit(1)

    enforce_quality(video_path,
                    Path(args.thumbnail).expanduser().resolve() if args.thumbnail else None,
                    args.allow_hd)

    metadata = json.loads(metadata_path.read_text())

    result = upload_video(
        video_path=video_path,
        title=metadata["title"],
        description=metadata["description"],
        tags=metadata["tags"],
        publish_at=args.schedule or None,
        publish_now=args.publish_now,
    )

    # Playlist membership is part of the end screen working: the end screen points at
    # the matching-length playlist, so a video missing from it sends viewers to a list
    # that does not contain what they just watched. Never fatal — the upload already
    # succeeded by this point, and a stale playlist token must not look like a failed
    # upload. add_to_playlist calls sys.exit on its own errors, hence catching SystemExit.
    if not args.no_playlist:
        try:
            from add_to_playlist import add
            add(result["video_id"], local_seconds=probe_seconds(video_path))
        except SystemExit as e:
            print(f"\nWARNING: could not add to a playlist ({e}).")
            print(f"  Fix it later with:  python execution/add_to_playlist.py "
                  f"--video-id {result['video_id']}")
        except Exception as e:
            print(f"\nWARNING: could not add to a playlist ({e}).")

    # Companion Short: every long video gets one. This used to be a checklist step in the
    # directive and was skipped for every upload after 2026-09-17, so it is now automatic.
    # Never fatal, same as the playlist step. companion_short skips anything under 20 min.
    if not args.no_short and probe_seconds(video_path) >= 20 * 60:
        try:
            from companion_short import make_and_schedule
            make_and_schedule(result["video_id"], video_path)
        except (Exception, SystemExit) as e:
            print(f"\nWARNING: companion Short failed ({e}).")
            print(f"  Fix it later with:  python execution/companion_short.py --audit --fix")
            from alert import alert
            alert(f"Shorts failed for \"{metadata['title'].split(' — ')[0]}\": {str(e)[:80]}. "
                  "Fix: python execution/companion_short.py --audit --fix")

    # The thumbnail was already validated by enforce_quality above, so by this point it is
    # known to be 1280x720, under 2 MB, not over-compressed, and to pass the place/light
    # rule. Setting it here closes a gap that used to cost a manual Studio trip on every
    # upload. thumbnails().set works with the youtube.upload scope this token already has,
    # so it reuses the upload client rather than token_manage.json.
    # Never fatal, for the same reason as the playlist step: the video is already up.
    if args.thumbnail:
        try:
            from googleapiclient.http import MediaFileUpload as _Media
            get_youtube_client().thumbnails().set(
                videoId=result["video_id"],
                media_body=_Media(str(Path(args.thumbnail).expanduser().resolve())),
            ).execute()
            print(f"✓ Thumbnail set")
        except Exception as e:
            print(f"\nWARNING: could not set the thumbnail ({e}).")
            print(f"  Add it by hand: https://studio.youtube.com/video/{result['video_id']}/edit")
    else:
        print(f"\nNo --thumbnail passed, so none was set.")
        print(f"  Add one: https://studio.youtube.com/video/{result['video_id']}/edit")
    print(f"\nThen set the end screen (the API cannot do this — Studio only, ~20 s):")
    print(f"  Editor -> End screen -> + -> Apply template -> Import from video")
    print(f"  Import from a video of the SAME length so the playlist matches:")
    print(f"    3-hour = Stardust | 2-hour = Cygnus Star Cloud | 1-hour = The Quiet Between Stars")


if __name__ == "__main__":
    main()
