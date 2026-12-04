"""
retitle_videos.py — rename many videos at once, safely.

    python execution/retitle_videos.py --titles .tmp/new_titles.json          # dry run
    python execution/retitle_videos.py --titles .tmp/new_titles.json --apply
    python execution/retitle_videos.py --restore .tmp/title_backup_2026....json

The titles file is {"VIDEO_ID": "New title", ...}.

Every old title is written to .tmp/title_backup_<timestamp>.json before anything is
changed, and --restore puts them all back.

It refuses a title that breaks the channel's title rule (set 2026-09-20, measured across
the competitors — see directives/video_assembly.md):

    [Place] — [Mood] Ambient Music & [what is on screen] — 4K

  * em dash separators, 2 or 3 segments
  * no duration ("3 Hours"): 0 of their 103 titles has one
  * no "for Sleep, Study & Relaxation" keyword stuffing — those words live in the tags
  * "4K" only on videos that really are 2160p, which the script verifies against YouTube
  * 100 characters max (YouTube's limit)

A video's title and description are updated together in one call, so the description must
be sent back unchanged — videos.update replaces the whole snippet, and leaving it out
would wipe the description.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from google.auth.transport.requests import Request  # noqa: E402
from google.oauth2.credentials import Credentials  # noqa: E402
from googleapiclient.discovery import build  # noqa: E402

ROOT = Path(__file__).parent.parent
WORK = ROOT / ".tmp"
SCOPES = ["https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/youtube.force-ssl"]
BANNED = re.compile(r"\b\d+\s*(hours?|hrs?|minutes?)\b|for sleep|study & relax", re.I)


def client():
    tok = ROOT / "token_manage.json"
    creds = Credentials.from_authorized_user_file(str(tok), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def check(title: str, is_4k: bool) -> list:
    problems = []
    if len(title) > 100:
        problems.append(f"{len(title)} characters (YouTube's limit is 100)")
    if BANNED.search(title):
        problems.append("mentions a duration or stuffs sleep/study keywords")
    parts = [p.strip() for p in title.split("—")]
    if not 2 <= len(parts) <= 3:
        problems.append(f"{len(parts)} segments; the rule is [Place] — [Sound & Sight] — 4K")
    if "&" not in title:
        problems.append("no '&' joining the sound and what is on screen")
    ends_4k = parts[-1].upper() == "4K"
    if ends_4k and not is_4k:
        problems.append("says 4K but the uploaded file is not 2160p")
    if is_4k and not ends_4k:
        problems.append("the video IS 4K — the title should end with '— 4K'")
    return problems


def main():
    ap = argparse.ArgumentParser(description="Bulk retitle with backup and rule check")
    ap.add_argument("--titles", help="JSON: {video_id: new title}")
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    ap.add_argument("--restore", default="", help="restore titles from a backup file")
    ap.add_argument("--skip-check", action="store_true", help="bypass the title rule (say why)")
    args = ap.parse_args()
    yt = client()

    if args.restore:
        old = json.loads(Path(args.restore).read_text())
        for vid, title in old.items():
            v = yt.videos().list(part="snippet", id=vid).execute()["items"][0]
            sn = v["snippet"]
            sn["title"] = title
            yt.videos().update(part="snippet", body={"id": vid, "snippet": sn}).execute()
            print(f"  restored {vid}  {title[:60]}")
        print(f"\nRestored {len(old)} titles.")
        return

    if not args.titles:
        sys.exit("Pass --titles or --restore")
    wanted = json.loads(Path(args.titles).read_text())
    ids = list(wanted)
    items = {}
    for i in range(0, len(ids), 50):
        for v in yt.videos().list(part="snippet,fileDetails,contentDetails",
                                  id=",".join(ids[i:i + 50])).execute()["items"]:
            items[v["id"]] = v

    backup, todo, bad = {}, [], 0
    for vid, title in wanted.items():
        v = items.get(vid)
        if not v:
            print(f"  MISSING  {vid} — not on this channel"); bad += 1; continue
        streams = v.get("fileDetails", {}).get("videoStreams") or [{}]
        h = streams[0].get("heightPixels")
        # YouTube drops fileDetails on older uploads; fall back to what the old title claimed
        is_4k = (h or 0) >= 2000 if h else "4K" in v["snippet"]["title"]
        problems = [] if args.skip_check else check(title, is_4k)
        old = v["snippet"]["title"]
        if old == title:
            print(f"  same     {vid}  {title[:66]}")
            continue
        print(f"\n  {vid}  {'4K' if is_4k else '  '}\n    old: {old}\n    new: {title}  ({len(title)} chars)")
        for p in problems:
            print(f"    REJECTED: {p}")
        if problems:
            bad += 1
            continue
        backup[vid] = old
        todo.append((vid, title, v))

    print(f"\n{len(todo)} to rename, {bad} rejected.")
    if not args.apply:
        print("Dry run only. Re-run with --apply.")
        return
    if not todo:
        return
    WORK.mkdir(exist_ok=True)
    path = WORK / f"title_backup_{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(backup, indent=1, ensure_ascii=False))
    print(f"Old titles saved to {path}")
    for vid, title, v in todo:
        sn = v["snippet"]
        sn["title"] = title                      # description/tags go back unchanged
        yt.videos().update(part="snippet", body={"id": vid, "snippet": sn}).execute()
        print(f"  renamed {vid}  {title[:66]}")
    print(f"\nDone: {len(todo)} renamed. Undo with:\n  python execution/retitle_videos.py --restore {path}")


if __name__ == "__main__":
    main()
