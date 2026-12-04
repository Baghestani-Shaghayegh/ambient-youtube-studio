"""
update_all_descriptions.py

Set the channel's fixed description (channel/description_template.txt) on EVERY
long video already on the channel (public, unlisted, private and scheduled).
Only the description changes; title, tags and everything else are kept.

Shorts (<= 3 min) are skipped by default because their descriptions link to the
full-length video. Pass --include-shorts to overwrite them too.

Before writing anything it saves every old description to
.tmp/description_backup_<timestamp>.json so the change can be undone.

Usage:
  python execution/update_all_descriptions.py            # dry run: list what would change
  python execution/update_all_descriptions.py --apply    # actually update

Quota: 1 unit per list page + 50 units per video updated (daily quota 10,000).
"""

import re
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from update_video_metadata import get_client  # token_manage.json, force-ssl scope
from generate_metadata import build_description

BASE_DIR = Path(__file__).parent.parent
SHORT_MAX_SECONDS = 180

# Lines that must survive the fixed template on specific videos (credits, licences),
# from metadata.description_extra_lines in channel/channel.yaml. Our first template run
# silently deleted a required NASA credit; this is why it exists.
from channel_config import cfg
EXTRA_LINES = cfg("metadata.description_extra_lines", {}) or {}


def desc_for(video_id: str, base: str) -> str:
    extra = EXTRA_LINES.get(video_id)
    return f"{base.rstrip()}\n\n{extra}" if extra else base


def iso_duration_seconds(iso: str) -> int:
    """'PT3H4M24S' -> 11064."""
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def all_channel_video_ids(yt) -> list:
    """Every upload on the authenticated channel, including private/scheduled."""
    ch = yt.channels().list(mine=True, part="contentDetails").execute()
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        resp = yt.playlistItems().list(playlistId=uploads, part="contentDetails",
                                       maxResults=50, pageToken=token).execute()
        ids += [it["contentDetails"]["videoId"] for it in resp["items"]]
        token = resp.get("nextPageToken")
        if not token:
            return ids


def main():
    ap = argparse.ArgumentParser(description="Apply the fixed description to all channel videos")
    ap.add_argument("--apply", action="store_true", help="actually update (default: dry run)")
    ap.add_argument("--include-shorts", action="store_true", help="also overwrite Shorts")
    args = ap.parse_args()

    new_desc = build_description(hook="", duration_hours=1)
    yt = get_client()
    ids = all_channel_video_ids(yt)

    videos = []
    for i in range(0, len(ids), 50):
        resp = yt.videos().list(id=",".join(ids[i:i + 50]),
                                part="snippet,contentDetails,status").execute()
        videos += resp["items"]

    todo, backup = [], {}
    for v in videos:
        secs = iso_duration_seconds(v["contentDetails"].get("duration", ""))
        is_short = 0 < secs <= SHORT_MAX_SECONDS
        title = v["snippet"]["title"]
        status = v["status"]["privacyStatus"]
        if is_short and not args.include_shorts:
            print(f"  skip (short)     {v['id']}  {title}")
            continue
        if v["snippet"].get("description", "").strip() == desc_for(v["id"], new_desc).strip():
            print(f"  skip (already)   {v['id']}  {title}")
            continue
        print(f"  UPDATE [{status:9}] {v['id']}  {title}")
        todo.append(v)
        backup[v["id"]] = {"title": title, "description": v["snippet"].get("description", "")}

    print(f"\n{len(todo)} video(s) to update, {len(videos)} total on channel.")
    if not args.apply:
        print("Dry run only. Re-run with --apply to update.")
        return

    backup_path = BASE_DIR / ".tmp" / f"description_backup_{datetime.now():%Y%m%d-%H%M%S}.json"
    backup_path.parent.mkdir(exist_ok=True)
    backup_path.write_text(json.dumps(backup, indent=2, ensure_ascii=False))
    print(f"Backup of old descriptions: {backup_path}")

    failed = 0
    for v in todo:
        snippet = v["snippet"]
        snippet["description"] = desc_for(v["id"], new_desc)
        # Read-only / derived fields the API rejects or ignores on update
        for k in ("thumbnails", "channelTitle", "localized", "publishedAt", "channelId"):
            snippet.pop(k, None)
        try:
            yt.videos().update(part="snippet", body={"id": v["id"], "snippet": snippet}).execute()
            print(f"  updated {v['id']}  {snippet['title']}")
        except Exception as e:
            failed += 1
            print(f"  FAILED  {v['id']}  {snippet['title']}: {e}")

    print(f"\nDone: {len(todo) - failed} updated, {failed} failed.")


if __name__ == "__main__":
    main()
