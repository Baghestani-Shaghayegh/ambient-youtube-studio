"""
setup_broadcast.py

Create a scheduled YouTube live broadcast, bind it to our reusable stream key, and
dress it (thumbnail, category, AI disclosure) so its "Upcoming" page is complete.

The stream key is created and read through the API and stored ONLY as an id in
.tmp/stream/state.json — the key itself is never written to disk or printed. go_live.py
fetches it fresh from the API when it connects.

Settings chosen for a long sleep stream:
  * latencyPreference=normal — best picture quality; chat delay does not matter here.
  * enableAutoStart=True     — goes live as soon as go_live.py starts sending.
  * enableAutoStop=False     — a brief network drop must NOT end the broadcast; with
                               auto-stop on, YouTube can close it during a reconnect.
                               go_live.py ends it explicitly when the plan finishes.
  * enableDvr + recordFromStart — so a stream under ~12 h is archived as a normal video.

Usage:
  python execution/setup_broadcast.py --kind test --metadata .tmp/stream/meta_test.json \
      --start 2026-09-15T13:00:00Z --privacy private
  python execution/setup_broadcast.py --kind main --metadata .tmp/stream/meta_main.json \
      --start 2026-09-17T00:00:00Z --privacy public --thumbnail .tmp/thumbs/thumb_live.jpg
"""
import argparse, json, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).parent.parent
STATE = ROOT / ".tmp" / "stream" / "state.json"

import sys
sys.path.insert(0, str(Path(__file__).parent))
from channel_config import channel_name


def client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    tok = ROOT / "token_manage.json"
    # Request the scopes explicitly rather than trusting the file's "scopes" label:
    # older scripts re-save token_manage.json with a narrower list (2026-09-17 it was
    # found saying only youtube.force-ssl) even though the grant itself still has all four.
    scopes = ["https://www.googleapis.com/auth/youtube",
              "https://www.googleapis.com/auth/youtube.force-ssl"]
    return build("youtube", "v3",
                 credentials=Credentials.from_authorized_user_file(str(tok), scopes))


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def ensure_stream(yt, state):
    """One reusable RTMP stream key for every broadcast."""
    if state.get("stream_id"):
        got = yt.liveStreams().list(part="id", id=state["stream_id"]).execute().get("items")
        if got:
            return state["stream_id"]
    s = yt.liveStreams().insert(part="snippet,cdn,contentDetails", body={
        "snippet": {"title": f"{channel_name()} — ambient stream"},
        "cdn": {"frameRate": "variable", "resolution": "variable", "ingestionType": "rtmp"},
        "contentDetails": {"isReusable": True},
    }).execute()
    state["stream_id"] = s["id"]
    return s["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["test", "main"])
    ap.add_argument("--metadata", required=True)
    ap.add_argument("--start", required=True, help="ISO time, UTC, e.g. 2026-09-17T00:00:00Z")
    ap.add_argument("--end", default="", help="optional scheduled end, ISO UTC")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--thumbnail", default="")
    args = ap.parse_args()

    meta = json.loads(Path(args.metadata).read_text())
    yt = client()
    state = load_state()
    stream_id = ensure_stream(yt, state)

    snippet = {"title": meta["title"], "description": meta["description"],
               "scheduledStartTime": args.start}
    if args.end:
        snippet["scheduledEndTime"] = args.end
    b = yt.liveBroadcasts().insert(part="snippet,status,contentDetails", body={
        "snippet": snippet,
        "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
        "contentDetails": {"enableAutoStart": True, "enableAutoStop": False,
                           "latencyPreference": "normal", "enableDvr": True,
                           "recordFromStart": True, "enableEmbed": True},
    }).execute()
    bid = b["id"]
    yt.liveBroadcasts().bind(part="id,contentDetails", id=bid, streamId=stream_id).execute()

    # Category, tags and the AI disclosure live on the video resource behind the broadcast.
    v = yt.videos().list(part="snippet,status", id=bid).execute()["items"][0]
    sn = v["snippet"]
    sn["categoryId"] = "10"
    sn["tags"] = meta.get("tags", [])
    # 2026-09-17: user removed the AI label from the catalogue; broadcasts follow suit.
    st = {"privacyStatus": v["status"]["privacyStatus"], "selfDeclaredMadeForKids": False,
          "containsSyntheticMedia": False}
    yt.videos().update(part="snippet,status",
                       body={"id": bid, "snippet": sn, "status": st}).execute()

    if args.thumbnail:
        from googleapiclient.http import MediaFileUpload
        yt.thumbnails().set(videoId=bid, media_body=MediaFileUpload(args.thumbnail)).execute()

    state.setdefault("broadcasts", {})[args.kind] = {
        "id": bid, "start": args.start, "privacy": args.privacy, "title": meta["title"]}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1))
    print(f"{args.kind} broadcast {bid}  ({args.privacy})  starts {args.start}")
    print(f"  watch page: https://www.youtube.com/watch?v={bid}")


if __name__ == "__main__":
    main()
