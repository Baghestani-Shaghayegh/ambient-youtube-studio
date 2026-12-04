"""
weekly_monitor.py

Weekly competitor report. For every channel in research.competitors
(channel/channel.yaml) it fetches subscribers and views, compares them with last
week's snapshot, lists their newest videos, asks Claude for 5-7 concrete insights,
saves the report to memory/monitor_<date>.md and sends it to your alert channels
(Slack, ntfy, Telegram, KakaoTalk; whichever are set up, see alert.py).

Needs YOUTUBE_API_KEY (and ANTHROPIC_API_KEY or `ant auth login` for the insights;
without it the report is numbers only).

  python execution/weekly_monitor.py            # full report
  python execution/weekly_monitor.py --no-ai    # numbers only, no Claude call

Run it every Monday with cron (macOS/Linux):
  0 9 * * 1 cd /path/to/ambient-youtube-studio && .venv/bin/python execution/weekly_monitor.py

The first run only records a baseline; changes appear from the second run on.
"""

import os
import sys
import json
import time
import argparse
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from channel_config import cfg, channel_name, channel_id, claude_model

ROOT = Path(__file__).parent.parent
MEMORY_DIR = ROOT / "memory"
SNAPSHOT = MEMORY_DIR / "competitor_snapshot.json"


def fetch_current_stats(yt, channel_ids: list) -> dict:
    """channel id -> API channel item (snippet + statistics). 50 ids per call."""
    out = {}
    for i in range(0, len(channel_ids), 50):
        resp = yt.channels().list(id=",".join(channel_ids[i:i + 50]),
                                  part="snippet,statistics").execute()
        out.update({item["id"]: item for item in resp.get("items", [])})
    return out


def fetch_recent_videos(yt, cid: str, max_results: int = 3) -> list:
    """Newest uploads via the uploads playlist (1 quota unit, vs 100 for search)."""
    try:
        resp = yt.playlistItems().list(playlistId="UU" + cid[2:], part="snippet",
                                       maxResults=max_results).execute()
        return [{"title": v["snippet"]["title"], "published_at": v["snippet"]["publishedAt"]}
                for v in resp.get("items", [])]
    except HttpError:
        return []


def ai_summary(changes: list, new_videos: dict) -> str:
    try:
        import anthropic
        client = anthropic.Anthropic()
    except Exception as e:
        return f"(no AI insights: {e})"

    strategy_file = MEMORY_DIR / "channel_strategy.md"
    strategy = strategy_file.read_text() if strategy_file.exists() else "(no strategy written yet)"
    changes_text = "\n".join(
        f"- {c['name']}: {c['curr_subs']:,} subs ({c['sub_delta']:+,}), "
        f"{c['view_delta']:+,} views since last report" for c in changes)
    videos_text = "\n".join(
        f"- {ch}: " + " | ".join(f"{v['title'][:70]} ({v['published_at'][:10]})" for v in vids)
        for ch, vids in new_videos.items() if vids)

    prompt = f"""You are a YouTube growth analyst for "{channel_name()}", a channel about:
{cfg('channel.niche', '')}

The owner's strategy notes:
{strategy}

Competitor changes since the last report:
{changes_text}

Their newest videos:
{videos_text}

Write 5-7 short bullet points:
1. Which competitor is growing fastest and what is probably driving it
2. New videos worth studying (title patterns, themes, length)
3. ONE specific action for this week
4. Any trend or opening you see

Be direct and specific; use real names and numbers. No preamble."""
    try:
        resp = client.messages.create(model=claude_model(), max_tokens=2000,
                                      messages=[{"role": "user", "content": prompt}])
        return "\n".join(b.text for b in resp.content if b.type == "text").strip()
    except Exception as e:
        return f"(no AI insights: {e})"


def main():
    ap = argparse.ArgumentParser(description="Weekly competitor report")
    ap.add_argument("--no-ai", action="store_true", help="skip the Claude insights")
    args = ap.parse_args()

    competitors = dict(cfg("research.competitors", {}) or {})
    if channel_id(required=False):
        competitors[f"{channel_name()} (you)"] = channel_id()
    if not competitors:
        sys.exit("No competitors in channel/channel.yaml (research.competitors). Find some with:\n"
                 "  python execution/youtube_channel_research.py")
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        sys.exit("Set YOUTUBE_API_KEY in .env (Google Cloud > APIs & Services > Credentials).")

    print(f"[{datetime.now():%Y-%m-%d %H:%M}] Weekly monitor: {len(competitors)} channels")
    yt = build("youtube", "v3", developerKey=key)
    stats = fetch_current_stats(yt, list(competitors.values()))
    previous = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else {}

    changes, snapshot = [], {}
    for name, cid in competitors.items():
        if cid not in stats:
            print(f"  ⚠ {name}: channel id {cid} not found, check channel.yaml")
            continue
        s = stats[cid]["statistics"]
        subs, views = int(s.get("subscriberCount", 0)), int(s.get("viewCount", 0))
        prev = previous.get(cid, {})
        snapshot[cid] = {"name": name, "subs": subs, "views": views,
                         "videos": int(s.get("videoCount", 0)), "date": f"{datetime.now():%Y-%m-%d}"}
        changes.append({"name": name, "channel_id": cid, "curr_subs": subs,
                        "sub_delta": subs - prev.get("subs", subs),
                        "view_delta": views - prev.get("views", views)})
    changes.sort(key=lambda c: c["sub_delta"], reverse=True)

    new_videos = {}
    for c in changes[:6]:
        new_videos[c["name"]] = fetch_recent_videos(yt, c["channel_id"])
        time.sleep(0.2)

    date_str = f"{datetime.now():%Y-%m-%d}"
    since = next(iter(previous.values()), {}).get("date", "")
    msg = f"📡 Weekly channel monitor — {date_str}" + (f" (vs {since})" if since else " (baseline)") + "\n\n"
    for c in changes:
        arrow = "📈" if c["sub_delta"] > 0 else ("📉" if c["sub_delta"] < 0 else "➡️")
        msg += (f"{arrow} {c['name']} — {c['curr_subs']:,} subs ({c['sub_delta']:+,})"
                f" | {c['view_delta']:+,} views\n")
    if not args.no_ai and previous:
        print("Asking Claude for insights...")
        msg += f"\nInsights:\n{ai_summary(changes, new_videos)}\n"

    print("\n" + msg)
    MEMORY_DIR.mkdir(exist_ok=True)
    (MEMORY_DIR / f"monitor_{date_str}.md").write_text(msg)
    SNAPSHOT.write_text(json.dumps(snapshot, indent=1, ensure_ascii=False))
    print(f"Saved memory/monitor_{date_str}.md")

    from alert import alert
    alert(msg)


if __name__ == "__main__":
    main()
