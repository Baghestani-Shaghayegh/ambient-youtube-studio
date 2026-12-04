"""
set_ai_disclosure.py

Set YouTube's "altered or synthetic content" disclosure on your videos.

Why: YouTube requires disclosure when synthetic content is realistic enough to be
mistaken for a real person, place or event. Abstract visuals (star fields, soft
nebulas) are a grey area; a real place shown in a state that never existed (say, Mars
with oceans) is a clear case.
Disclosure costs nothing for monetization; it is a transparency label, NOT a
route to monetizing AI content (the inauthentic-content policy is a separate
gate).

API NOTE — the field cannot be verified by read-back:
  status.containsSyntheticMedia is accepted by videos.update and echoed in the
  update RESPONSE, but videos.list does NOT return it afterwards. So this script
  reports what it sent, not what persisted. Spot-check one video in YouTube
  Studio (Details -> "Altered or synthetic content") to confirm.

SAFETY: only status is touched. privacyStatus and publishAt are read first and
sent back unchanged, so a scheduled private video keeps its schedule and cannot
be published early by this script.

Your call, video by video. We removed the label from abstract videos (large competitors
carry none) and kept it on the one video that showed a real planet as it never was.
Creators who repeatedly skip a REQUIRED disclosure risk removals / YPP suspension.

Usage:
  python execution/set_ai_disclosure.py --off --exclude VIDEOID_TO_KEEP_LABELLED
  python execution/set_ai_disclosure.py --dry-run
  python execution/set_ai_disclosure.py
  python execution/set_ai_disclosure.py --ids VIDEOID1,VIDEOID2
"""
import argparse, json, warnings
warnings.filterwarnings("ignore")
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ROOT = Path(__file__).parent.parent
TOKEN = ROOT / "token_manage.json"


def client():
    d = json.loads(TOKEN.read_text())
    return build("youtube", "v3",
                 credentials=Credentials.from_authorized_user_file(str(TOKEN), d.get("scopes")))


def all_video_ids(yt):
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    up = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=up,
                                    maxResults=50, pageToken=tok).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="Comma-separated video IDs (default: every upload)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--off", action="store_true",
                    help="REMOVE the disclosure instead of setting it (user decision 2026-09-17)")
    ap.add_argument("--exclude", default="",
                    help="Comma-separated IDs to leave untouched")
    args = ap.parse_args()

    yt = client()
    ids = args.ids.split(",") if args.ids else all_video_ids(yt)
    skip = set(filter(None, args.exclude.split(",")))
    ids = [i for i in ids if i not in skip]
    value = not args.off
    print(f"{len(ids)} video(s) to {'UNFLAG' if args.off else 'flag'}"
          f"{f' ({len(skip)} excluded)' if skip else ''}\n")

    ok = failed = 0
    for i in range(0, len(ids), 50):
        batch = yt.videos().list(part="snippet,status", id=",".join(ids[i:i + 50])).execute()
        for v in batch["items"]:
            vid = v["id"]
            st = v["status"]
            title = v["snippet"]["title"][:46]
            status = {
                "privacyStatus": st["privacyStatus"],
                "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False),
                "containsSyntheticMedia": value,
            }
            # Preserve a pending schedule exactly; never publish anything early.
            if st["privacyStatus"] == "private" and st.get("publishAt"):
                status["publishAt"] = st["publishAt"]

            if args.dry_run:
                print(f"  [dry] {vid}  {title}")
                ok += 1
                continue
            try:
                yt.videos().update(part="status",
                                   body={"id": vid, "status": status}).execute()
                print(f"  set   {vid}  {title}")
                ok += 1
            except HttpError as e:
                print(f"  FAIL  {vid}  {title}  — {str(e)[:120]}")
                failed += 1

    print(f"\n{'would set' if args.dry_run else 'set'}: {ok}   failed: {failed}")
    if not args.dry_run:
        print("\nVerify one video in YouTube Studio (Details -> 'Altered or synthetic "
              "content') — the API does not return this field on read.")


if __name__ == "__main__":
    main()
