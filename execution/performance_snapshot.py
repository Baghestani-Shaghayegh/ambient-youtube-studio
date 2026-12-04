"""
performance_snapshot.py

Writes a dated performance snapshot to memory/channel_analysis_<date>.md.

Why this exists: improvements to the channel (end screens, playlists, titles,
thumbnails) only matter if we can tell afterwards whether they worked. Taking
the same measurements the same way each time is the only way to compare, so the
query set lives here rather than being rebuilt by hand each time.

Usage:
  python execution/performance_snapshot.py                 # today, 28 + 90 day windows
  python execution/performance_snapshot.py --label "30 days after end screens"
  python execution/performance_snapshot.py --stdout        # print, do not write

The first baseline is memory/channel_analysis_2026-09-20.md, taken the day end
screens went on all 32 long-form videos. Compare PLAYLIST and END_SCREEN traffic
against it.

OAuth: reuses your_channel_analytics.get_oauth_creds (needs yt-analytics.readonly).
"""

import sys
import argparse
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).parent))
from your_channel_analytics import get_oauth_creds, YOUR_CHANNEL_ID
from googleapiclient.discovery import build

BASE_DIR = Path(__file__).parent.parent

# Traffic sources we explicitly want a row for even when YouTube returns none,
# because "absent" and "zero" look identical in a report but mean the same thing
# here and a missing row silently breaks a diff against an older snapshot.
ALWAYS_REPORT = ("END_SCREEN", "PLAYLIST")


def build_report(label: str = "") -> str:
    creds = get_oauth_creds()
    yt = build("youtube", "v3", credentials=creds)
    ya = build("youtubeAnalytics", "v2", credentials=creds)
    END = date.today()

    def q(start, metrics, dims=None, sort=None, maxr=None):
        kw = dict(ids=f"channel=={YOUR_CHANNEL_ID}", startDate=str(start),
                  endDate=str(END), metrics=metrics)
        if dims: kw["dimensions"] = dims
        if sort: kw["sort"] = sort
        if maxr: kw["maxResults"] = maxr
        return ya.reports().query(**kw).execute()

    out, w = [], lambda s: out.append(s)

    ch = yt.channels().list(id=YOUR_CHANNEL_ID, part="snippet,statistics").execute()["items"][0]
    st = ch["statistics"]
    w(f"# Performance snapshot — {END}\n")
    if label:
        w(f"**{label}**\n")
    w("## Channel totals\n")
    w(f"- Channel: **{ch['snippet']['title']}**")
    w(f"- Subscribers: **{int(st['subscriberCount']):,}**")
    w(f"- Total views: **{int(st['viewCount']):,}**")
    w(f"- Videos: **{st['videoCount']}**\n")

    for name, days in [("Last 28 days", 28), ("Last 90 days", 90)]:
        start = END - timedelta(days=days)
        r = q(start, "views,estimatedMinutesWatched,averageViewDuration,"
                     "averageViewPercentage,subscribersGained,subscribersLost")
        if not r.get("rows"):
            continue
        v, m, avd, avp, sg, sl = r["rows"][0]
        w(f"## {name} ({start} .. {END})\n")
        w(f"- Views: **{int(v):,}**")
        w(f"- Watch time: **{int(m):,} min** ({int(m)/60:,.0f} h)")
        w(f"- Avg view duration: **{int(avd)//60}m {int(avd)%60}s**")
        w(f"- Avg view percentage: **{avp:.1f}%**")
        w(f"- Subs: **+{int(sg)} / -{int(sl)}** (net {int(sg)-int(sl):+d})\n")

    start90 = END - timedelta(days=90)
    w(f"## Traffic sources — last 90 days ({start90} .. {END})\n")
    w("| Source | Views | % | Watch time (min) |")
    w("|---|---:|---:|---:|")
    rows = q(start90, "views,estimatedMinutesWatched",
             "insightTrafficSourceType", "-views").get("rows", [])
    total = sum(x[1] for x in rows) or 1
    seen = set()
    for src, v, m in rows:
        seen.add(src)
        w(f"| {src} | {int(v):,} | {100*v/total:.1f}% | {int(m):,} |")
    for src in ALWAYS_REPORT:
        if src not in seen:
            w(f"| {src} | 0 | 0.0% | 0 |")
    w("")
    w("**Watch `PLAYLIST` and `END_SCREEN`** — those are what end screens move.")
    w("Baseline 2026-09-20: PLAYLIST 82 views / 0.8%, END_SCREEN absent.\n")

    w("## Top 15 videos by watch time — last 90 days\n")
    vrows = q(start90, "views,estimatedMinutesWatched,averageViewDuration",
              "video", "-estimatedMinutesWatched", maxr=15).get("rows", [])
    titles = {}
    ids = [x[0] for x in vrows]
    if ids:
        for v in yt.videos().list(id=",".join(ids), part="snippet").execute()["items"]:
            titles[v["id"]] = v["snippet"]["title"]
    w("| Video | Views | Watch time (min) | Avg view |")
    w("|---|---:|---:|---:|")
    for vid, v, m, avd in vrows:
        w(f"| {titles.get(vid, vid)[:45]} | {int(v):,} | {int(m):,} | "
          f"{int(avd)//60}m{int(avd)%60}s |")
    w("")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Write a dated performance snapshot")
    ap.add_argument("--label", default="", help="One line of context for this snapshot")
    ap.add_argument("--stdout", action="store_true", help="Print instead of writing the file")
    a = ap.parse_args()

    text = build_report(a.label)
    if a.stdout:
        print(text)
        return
    path = BASE_DIR / "memory" / f"channel_analysis_{date.today()}.md"
    path.write_text(text)
    print(text)
    print(f"Written to {path.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
