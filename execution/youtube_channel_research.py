"""
youtube_channel_research.py — find and rank the channels in a niche. Your first win.

    python execution/youtube_channel_research.py                       # queries from channel.yaml
    python execution/youtube_channel_research.py --query "rain sounds for sleep" \
        --query "thunderstorm ambience"                                # try any niche

Needs only YOUTUBE_API_KEY in .env (free; see docs/setup.md).

Outputs:
  .tmp/channel_research.csv        every channel with stats (open in any spreadsheet)
  .tmp/research_report.md          ranked, readable: who is growing NOW, not who is big,
                                   plus a ready-to-paste competitors block for channel.yaml

Quota: YouTube gives 10,000 units a day. Each search query costs 100; everything else
here costs 1 unit per call, so 5 queries is about 600 units.
"""

import os
import sys
import csv
import re
import time
import argparse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()
from googleapiclient.discovery import build
from channel_config import cfg

SEARCH_QUERIES = cfg("research.search_queries", None) or ["ambient music for sleep"]

MAX_CHANNELS_PER_QUERY = 10   # YouTube returns at most 50
RECENT_VIDEOS_TO_SAMPLE = 10  # for computing recent avg views
ROOT = Path(__file__).parent.parent
OUTPUT_PATH = ROOT / ".tmp" / "channel_research.csv"
REPORT_PATH = ROOT / ".tmp" / "research_report.md"
# ---------------------------------------------------------------------------


def get_youtube_client():
    api_key = os.getenv("YOUTUBE_API_KEY")
    if not api_key:
        sys.exit("YOUTUBE_API_KEY is not set. Copy .env.example to .env and add a key:\n"
                 "  docs/setup.md > Step 1 (free, about 5 minutes)")
    return build("youtube", "v3", developerKey=api_key)


def api_call_with_backoff(request, max_retries: int = 5):
    """Execute an API request, retrying with backoff on 429 rate-limit errors."""
    from googleapiclient.errors import HttpError
    delay = 10
    for attempt in range(max_retries):
        try:
            return request.execute()
        except HttpError as e:
            if e.resp.status == 429 and attempt < max_retries - 1:
                print(f"    Rate limited — waiting {delay}s before retry {attempt+1}/{max_retries-1}...")
                time.sleep(delay)
                delay *= 2
            else:
                raise


def search_channels(yt, query: str, max_results: int) -> list[str]:
    """Return a list of channel IDs matching the query."""
    resp = api_call_with_backoff(
        yt.search().list(
            q=query,
            type="channel",
            part="id",
            maxResults=max_results,
            relevanceLanguage="en",
        )
    )
    return [item["id"]["channelId"] for item in resp.get("items", [])]


def fetch_channel_stats(yt, channel_ids: list[str]) -> dict:
    """Fetch snippet + statistics for up to 50 channel IDs at once."""
    resp = api_call_with_backoff(
        yt.channels().list(
            id=",".join(channel_ids),
            part="snippet,statistics,contentDetails",
        )
    )

    channels = {}
    for item in resp.get("items", []):
        cid = item["id"]
        stats = item.get("statistics", {})
        snippet = item.get("snippet", {})
        channels[cid] = {
            "channel_id": cid,
            "name": snippet.get("title", ""),
            "description": snippet.get("description", "")[:200].replace("\n", " "),
            "url": f"https://www.youtube.com/channel/{cid}",
            "published_at": snippet.get("publishedAt", ""),
            "subscribers": stats.get("subscriberCount", "hidden"),
            "total_views": stats.get("viewCount", 0),
            "video_count": stats.get("videoCount", 0),
        }
    return channels


def fetch_recent_videos(yt, channel_id: str, max_results: int) -> list[dict]:
    """Recent uploads via the channel's uploads playlist (1 quota unit; search costs 100)."""
    from googleapiclient.errors import HttpError
    try:
        resp = api_call_with_backoff(
            yt.playlistItems().list(playlistId="UU" + channel_id[2:], part="snippet",
                                    maxResults=max_results))
    except HttpError:
        return []
    return [
        {
            "video_id": item["snippet"]["resourceId"]["videoId"],
            "published_at": item["snippet"]["publishedAt"],
            "title": item["snippet"]["title"],
        }
        for item in resp.get("items", [])
    ]


def fetch_video_stats(yt, video_ids: list[str]) -> dict:
    """Return view counts keyed by video ID."""
    if not video_ids:
        return {}
    resp = api_call_with_backoff(
        yt.videos().list(
            id=",".join(video_ids),
            part="statistics",
        )
    )
    return {
        item["id"]: int(item["statistics"].get("viewCount", 0))
        for item in resp.get("items", [])
    }


def parse_yt_date(s: str) -> datetime:
    # Python 3.9 fromisoformat only handles 0 or 6 decimal digits — normalize
    s = re.sub(r"\.(\d+)([+\-Z])", lambda m: f".{m.group(1)[:6].ljust(6,'0')}{m.group(2)}", s)
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def compute_upload_frequency(publish_dates: list[str]) -> float:
    """Videos per month based on the sampled date range."""
    if len(publish_dates) < 2:
        return 0.0
    dates = sorted(parse_yt_date(d) for d in publish_dates)
    span_days = (dates[-1] - dates[0]).days or 1
    return round(len(dates) / (span_days / 30), 1)


def channel_age_years(published_at: str) -> float:
    if not published_at:
        return 0.0
    created = parse_yt_date(published_at)
    now = datetime.now(timezone.utc)
    return round((now - created).days / 365.25, 1)


def write_report(rows: list, queries: list) -> None:
    """Rank by momentum: recent views per subscriber and per year of age, so a young
    channel that is taking off ranks above an old giant that has stalled."""
    def num(x):
        return int(x) if str(x).isdigit() else 0

    active = [r for r in rows if r["Last Upload"] and r["Recent Avg Views (last 10)"] > 0]
    for r in active:
        subs = max(num(r["Subscribers"]), 100)
        age = max(r["Channel Age (yrs)"], 0.25)
        r["_momentum"] = r["Recent Avg Views (last 10)"] / subs * 100 / age ** 0.5
    rising = sorted(active, key=lambda r: r["_momentum"], reverse=True)[:12]
    big = sorted(active, key=lambda r: r["Recent Avg Views (last 10)"], reverse=True)[:8]

    L = [f"# Niche research — {datetime.now():%Y-%m-%d}", "",
         f"Queries: {', '.join(queries)}  ·  {len(rows)} channels found", "",
         "## Rising now (recent views vs. size and age)", "",
         "| Channel | Subs | Recent avg views | Uploads/mo | Age (yrs) | Best recent video |",
         "|---|---:|---:|---:|---:|---|"]
    for r in rising:
        L.append(f"| [{r['Channel Name']}]({r['URL']}) | {num(r['Subscribers']):,} | "
                 f"{r['Recent Avg Views (last 10)']:,} | {r['Upload Frequency (videos/mo)']} | "
                 f"{r['Channel Age (yrs)']} | {r['Top Recent Video'][:60]} |")
    L += ["", "## Biggest recent audiences", "",
          "| Channel | Subs | Recent avg views | Uploads/mo |", "|---|---:|---:|---:|"]
    for r in big:
        L.append(f"| [{r['Channel Name']}]({r['URL']}) | {num(r['Subscribers']):,} | "
                 f"{r['Recent Avg Views (last 10)']:,} | {r['Upload Frequency (videos/mo)']} |")
    L += ["", "## How to read this", "",
          "- A channel under 2 years old with high recent views is your blueprint: the "
          "algorithm is pushing that format right now.",
          "- Many uploads a month with low recent views is a warning: volume without quality.",
          "- Open the top 3 rising channels and write down their title pattern, video length, "
          "thumbnail style and upload days. That is your starting strategy.", "",
          "## Paste into channel/channel.yaml (research.competitors)", "", "```yaml",
          "  competitors:"]
    for r in rising[:8]:
        name = r["Channel Name"].replace('"', "'")
        L.append(f'    "{name}": "{r["URL"].rsplit("/", 1)[-1]}"')
    L += ["```", ""]
    REPORT_PATH.write_text("\n".join(L), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Find and rank the channels in a niche")
    ap.add_argument("--query", action="append", help="search query (repeatable); "
                    "default: research.search_queries in channel/channel.yaml")
    ap.add_argument("--max-channels", type=int, default=MAX_CHANNELS_PER_QUERY,
                    help="channels per query (max 50)")
    args = ap.parse_args()
    queries = args.query or SEARCH_QUERIES

    yt = get_youtube_client()
    OUTPUT_PATH.parent.mkdir(exist_ok=True)

    # --- Step 1: discover channels across all queries ---
    print(f"Searching {len(queries)} queries...")
    seen_ids: set[str] = set()
    ordered_ids: list[str] = []

    for i, query in enumerate(queries):
        print(f"  '{query}'")
        ids = search_channels(yt, query, min(args.max_channels, 50))
        for cid in ids:
            if cid not in seen_ids:
                seen_ids.add(cid)
                ordered_ids.append(cid)
        if i < len(queries) - 1:
            time.sleep(3)  # stay under search-queries-per-minute quota

    print(f"Found {len(ordered_ids)} unique channels.\n")

    # --- Step 2: fetch channel stats in batches of 50 ---
    all_channel_data = {}
    for i in range(0, len(ordered_ids), 50):
        batch = ordered_ids[i : i + 50]
        all_channel_data.update(fetch_channel_stats(yt, batch))

    # --- Step 3: fetch recent videos + compute metrics per channel ---
    rows = []
    for cid, ch in all_channel_data.items():
        print(f"  Sampling videos: {ch['name']}")
        recent = fetch_recent_videos(yt, cid, RECENT_VIDEOS_TO_SAMPLE)
        time.sleep(0.2)

        video_ids = [v["video_id"] for v in recent]
        view_map = fetch_video_stats(yt, video_ids)

        view_counts = [view_map.get(vid, 0) for vid in video_ids]
        recent_avg = int(sum(view_counts) / len(view_counts)) if view_counts else 0

        # best video in sample
        best = max(zip(video_ids, view_counts), key=lambda x: x[1], default=(None, 0))
        best_title = next((v["title"] for v in recent if v["video_id"] == best[0]), "")

        pub_dates = [v["published_at"] for v in recent]
        last_upload = pub_dates[0] if pub_dates else ""
        upload_freq = compute_upload_frequency(pub_dates)

        subs = ch["subscribers"]
        total_views = int(ch["total_views"])
        vid_count = int(ch["video_count"]) or 1
        avg_views_all = int(total_views / vid_count)

        rows.append({
            "Channel Name": ch["name"],
            "URL": ch["url"],
            "Subscribers": subs,
            "Total Views": total_views,
            "Video Count": ch["video_count"],
            "Avg Views / Video (all time)": avg_views_all,
            "Recent Avg Views (last 10)": recent_avg,
            "Upload Frequency (videos/mo)": upload_freq,
            "Channel Age (yrs)": channel_age_years(ch["published_at"]),
            "Last Upload": last_upload[:10] if last_upload else "",
            "Top Recent Video": best_title,
            "Top Recent Video Views": best[1],
            "Description": ch["description"],
        })

    # sort by subscribers descending (hidden = last)
    rows.sort(
        key=lambda r: int(r["Subscribers"]) if str(r["Subscribers"]).isdigit() else -1,
        reverse=True,
    )

    # --- Step 4: write CSV ---
    if not rows:
        print("No results to write.")
        return

    fieldnames = list(rows[0].keys())
    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    write_report(rows, queries)
    print(f"\nDone. {len(rows)} channels.")
    print(f"  Spreadsheet: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"  Report:      {REPORT_PATH.relative_to(ROOT)}   <- start here")


if __name__ == "__main__":
    main()
