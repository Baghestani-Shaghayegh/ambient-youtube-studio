#!/usr/bin/env python3
"""
competitor_teardown.py — pull EVERY public long video from a set of competitor channels
(plus ours) so title / length / timing / thumbnail claims can be checked against real
numbers instead of guessed.

    python execution/competitor_teardown.py                 # pull all, write CSV
    python execution/competitor_teardown.py --thumbs        # also download thumbnails
                                                            # and measure them

Output: .tmp/competitors/videos.csv (one row per video) and, with --thumbs,
.tmp/competitors/thumbs/<id>.jpg plus thumbnail metrics columns in the CSV.

Only public data from the YouTube Data API (videos.list statistics). Impressions and CTR
of OTHER channels are private and cannot be measured — any claim about their CTR is
inferred from views, never measured.

Thumbnail metrics (computed on a 160x90 copy, so they're about the overall look, not detail):
  bright      mean luma 0-255
  dark_pct    % of pixels with luma < 40 ("near-black") — same measure as memory/thumbnails-too-dark
  sat         mean HSV saturation 0-1
  warm_pct    % of reasonably saturated pixels whose hue is red/orange/yellow
  contrast    std-dev of luma
"""
import argparse
import csv
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

BASE = Path(__file__).parent.parent
OUT = BASE / ".tmp" / "competitors"

# Competitors come from research.competitors in channel/channel.yaml; your own channel
# is added so every claim is checked against you too.
from channel_config import cfg, channel_id, channel_name
CHANNELS = dict(cfg("research.competitors", {}) or {})
if channel_id(required=False):
    CHANNELS = {f"{channel_name()} (you)": channel_id(), **CHANNELS}
LONG_MIN = 20 * 60


def secs(iso: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def client():
    from your_channel_analytics import get_oauth_creds
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=get_oauth_creds())


def all_videos(yt, channel_id: str) -> list:
    ch = yt.channels().list(part="contentDetails,statistics", id=channel_id).execute()["items"][0]
    pid = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50,
                                    pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        token = r.get("nextPageToken")
        if not token:
            break
    vids = []
    for i in range(0, len(ids), 50):
        vids += yt.videos().list(part="snippet,statistics,contentDetails,status",
                                 id=",".join(ids[i:i + 50])).execute()["items"]
    return vids, int(ch["statistics"].get("subscriberCount", 0))


def thumb_metrics(path: Path) -> dict:
    """Decoded with ffmpeg (already installed for the video pipeline) instead of Pillow."""
    import subprocess
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=160:90",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    rgb = np.frombuffer(raw, np.uint8).reshape(90, 160, 3).astype(float) / 255
    luma = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) * 255
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    d = np.maximum(mx - mn, 1e-6)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    hue = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    colored = sat > 0.25
    warm = colored & ((hue < 60) | (hue > 330))
    return {
        "bright": round(float(luma.mean()), 1),
        "dark_pct": round(float((luma < 40).mean() * 100), 1),
        "sat": round(float(sat.mean()), 3),
        "warm_pct": round(float(warm.sum() / max(colored.sum(), 1) * 100), 1),
        "contrast": round(float(luma.std()), 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thumbs", action="store_true")
    a = ap.parse_args()
    if not CHANNELS:
        sys.exit("No channels to tear down. Add competitors to research.competitors in "
                 "channel/channel.yaml\n(find them with: python execution/youtube_channel_research.py)")
    OUT.mkdir(parents=True, exist_ok=True)
    yt = client()
    now = datetime.now(timezone.utc)
    rows = []
    for name, cid in CHANNELS.items():
        vids, subs = all_videos(yt, cid)
        for v in vids:
            if v["status"]["privacyStatus"] != "public":
                continue
            s = secs(v["contentDetails"]["duration"])
            if s < LONG_MIN or "liveStreamingDetails" in v:
                continue
            pub = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            days = max((now - pub).total_seconds() / 86400, 1)
            st = v["statistics"]
            t = v["snippet"]["thumbnails"]
            rows.append({
                "channel": name, "subs": subs, "id": v["id"],
                "title": v["snippet"]["title"], "published": pub.date().isoformat(),
                "hours": round(s / 3600, 2), "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                "days_live": round(days, 1),
                "views_per_day": round(int(st.get("viewCount", 0)) / days, 1),
                "thumb_url": (t.get("maxres") or t.get("standard") or t.get("high"))["url"],
            })
        print(f"{name:22} {sum(r['channel'] == name for r in rows):4} long videos  subs={subs}")

    if a.thumbs:
        tdir = OUT / "thumbs"
        tdir.mkdir(exist_ok=True)
        for r in rows:
            p = tdir / f"{r['id']}.jpg"
            if not p.exists():
                urllib.request.urlretrieve(r["thumb_url"], p)
                time.sleep(0.05)
            r.update(thumb_metrics(p))

    with open(OUT / "videos.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(rows)} videos -> {OUT / 'videos.csv'}")


if __name__ == "__main__":
    main()
