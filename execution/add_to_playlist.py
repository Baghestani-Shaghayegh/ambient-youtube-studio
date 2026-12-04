"""
add_to_playlist.py

Adds a video to the channel playlist that matches its length.

Why this exists: every long-form video's end screen points at a playlist
(set by hand in Studio — the API has no end-screen endpoint). If the video
is not IN that playlist, the end screen sends viewers to a list that does
not contain what they just watched, and the autoplay chain starts in the
wrong place. So playlist membership is not optional housekeeping, it is
half of the end screen working at all.

Usage:
  python execution/add_to_playlist.py --video-id dQw4w9WgXcQ
  python execution/add_to_playlist.py --video-id dQw4w9WgXcQ --playlist-id PLxxxx
  python execution/add_to_playlist.py --video-id dQw4w9WgXcQ --dry-run

Playlists are matched by TITLE, not by a hardcoded ID: the title has to start
with "<N>-Hour", where N is the video's duration rounded to the nearest hour.
Resolving by title means renaming or rebuilding a playlist does not silently
break this, and a missing playlist produces a clear error instead of a
wrong-playlist insert.

OAuth: needs the youtube scope (write). token_upload.json only carries
youtube.upload and CANNOT insert playlist items, so this uses token_manage.json
like the other playlist/metadata tools. Run execution/authorize.py if it is stale.
"""

import sys
import argparse
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

BASE_DIR = Path(__file__).parent.parent

# Playlist inserts need the full youtube scope. Ordered by how likely each token
# is to be fresh — token_manage.json is refreshed by the metadata tools most often.
WRITE_SCOPE = "https://www.googleapis.com/auth/youtube"
TOKEN_CANDIDATES = [
    BASE_DIR / "token_manage.json",
    BASE_DIR / "token.json",
    BASE_DIR / "token_yt.json",
]

# A video only gets a playlist if it is long-form. Shorts and teasers are
# deliberately excluded: they have no end screen and do not belong in a
# sleep/study listening list.
MIN_LONGFORM_SECONDS = 20 * 60


def get_client():
    """Return a YouTube client from whichever saved token can still write.

    Each token is refreshed against the scopes it was actually granted, not a
    fixed list — forcing a scope list onto a token that was issued with a
    different one makes Google reject the refresh with invalid_scope.
    """
    import json
    for path in TOKEN_CANDIDATES:
        if not path.exists():
            continue
        try:
            granted = set(json.loads(path.read_text()).get("scopes") or [])
        except (ValueError, OSError):
            continue
        if WRITE_SCOPE not in granted:
            continue                      # read-only token, cannot insert
        try:
            creds = Credentials.from_authorized_user_file(str(path), list(granted))
        except (ValueError, KeyError):
            continue
        if creds.valid:
            return build("youtube", "v3", credentials=creds)
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                continue                  # expired or revoked — try the next one
            path.write_text(creds.to_json())
            return build("youtube", "v3", credentials=creds)

    sys.exit("ERROR: no saved token has the youtube write scope.\n"
             "  Run: python execution/authorize.py")


def parse_duration(iso: str) -> int:
    """ISO 8601 duration (PT3H4M25S) -> seconds."""
    m = re.fullmatch(r"P(?:\d+D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    if not m:
        raise ValueError(f"could not parse duration {iso!r}")
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def video_info(yt, video_id: str) -> dict:
    resp = yt.videos().list(id=video_id, part="snippet,contentDetails").execute()
    items = resp.get("items", [])
    if not items:
        sys.exit(f"ERROR: no video found with id {video_id} (wrong id, or not yours)")
    v = items[0]
    return {
        "title": v["snippet"]["title"],
        "seconds": parse_duration(v["contentDetails"]["duration"]),
    }


def target_playlist(yt, seconds: int):
    """Find the '<N>-Hour ...' playlist for this duration. Returns (id, title).

    The video is rounded to the nearest hour, so a 3:06:51 render still lands in
    the 3-Hour playlist — our videos overshoot their nominal length by a few
    minutes because the loop is cut on a seam, not on the clock.
    """
    hours = max(1, round(seconds / 3600))
    prefix = f"{hours}-Hour"

    resp = yt.playlists().list(part="snippet", mine=True,
                               maxResults=50).execute()
    for p in resp.get("items", []):
        if p["snippet"]["title"].startswith(prefix):
            return p["id"], p["snippet"]["title"]

    sys.exit(f"ERROR: no playlist whose title starts with {prefix!r}.\n"
             f"  Create it in Studio first, or pass --playlist-id explicitly.\n"
             f"  (The end screen for this video points at that playlist.)")


def already_in(yt, playlist_id: str, video_id: str) -> bool:
    """True if the video is already an item of the playlist.

    Worth checking: playlistItems().insert happily adds the SAME video twice,
    which shows up as a duplicate entry viewers scroll past.
    """
    token = None
    while True:
        r = yt.playlistItems().list(playlistId=playlist_id, part="contentDetails",
                                    maxResults=50, pageToken=token).execute()
        for item in r.get("items", []):
            if item["contentDetails"]["videoId"] == video_id:
                return True
        token = r.get("nextPageToken")
        if not token:
            return False


def add(video_id: str, playlist_id: str = None, dry_run: bool = False,
        allow_short: bool = False, local_seconds: float = None) -> dict:
    """Add one video to its matching playlist. Safe to re-run: a video that is
    already in the playlist is reported and skipped, not added twice.

    local_seconds: the uploaded file's own length. Right after upload YouTube reports
    the duration as 'P0D' while it processes (a 4K hour took >10 min on video 36,
    2026-10-10), so the uploader passes the file length and it is used instead."""
    yt = get_client()
    try:
        info = video_info(yt, video_id)
    except ValueError:
        if not local_seconds:
            raise
        r = yt.videos().list(part="snippet", id=video_id).execute()["items"][0]
        info = {"title": r["snippet"]["title"], "seconds": int(local_seconds)}
        print("  (YouTube is still processing — using the local file's length)")
    print(f"Video: {info['title'][:60]}  ({info['seconds'] // 60} min)")

    if info["seconds"] < MIN_LONGFORM_SECONDS and not allow_short:
        print(f"  Skipped: under {MIN_LONGFORM_SECONDS // 60} min, so this is a short"
              f"/teaser and gets no playlist. Pass --allow-short to override.")
        return {"added": False, "reason": "short"}

    if playlist_id:
        title = playlist_id
    else:
        playlist_id, title = target_playlist(yt, info["seconds"])
    print(f"Playlist: {title}  ({playlist_id})")

    if already_in(yt, playlist_id, video_id):
        print("  Already in the playlist — nothing to do.")
        return {"added": False, "reason": "duplicate", "playlist_id": playlist_id}

    if dry_run:
        print("  [dry run] would add it")
        return {"added": False, "reason": "dry-run", "playlist_id": playlist_id}

    try:
        yt.playlistItems().insert(
            part="snippet",
            body={"snippet": {"playlistId": playlist_id,
                              "resourceId": {"kind": "youtube#video",
                                             "videoId": video_id}}},
        ).execute()
    except HttpError as e:
        sys.exit(f"ERROR: could not add to the playlist: {e}")

    print(f"✓ Added to {title}")
    return {"added": True, "playlist_id": playlist_id}


def main():
    ap = argparse.ArgumentParser(description="Add a video to its matching-length playlist")
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--playlist-id", default="",
                    help="Override the automatic match by duration")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-short", action="store_true",
                    help="Add it even though it is under 20 minutes")
    a = ap.parse_args()
    add(a.video_id, a.playlist_id or None, a.dry_run, a.allow_short)


if __name__ == "__main__":
    main()
