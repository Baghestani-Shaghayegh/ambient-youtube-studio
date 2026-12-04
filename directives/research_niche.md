# Directive: Research a niche and track competitors

> SOP for finding the channels that are growing in a niche, learning what they do, and
> watching them every week. Living document. Skills: `/research-niche`, `/weekly-report`.

## Goal

1. A ranked list of channels in the niche, with the **rising** ones (young, high recent
   views) separated from the merely big ones.
2. A short written strategy in `memory/channel_strategy.md`: title pattern, video length,
   upload rhythm, thumbnail style and visual concept, taken from the top risers.
3. Competitors saved in `channel/channel.yaml` so weekly reports track them.

## Tools

| Script | Cost | Use |
|---|---|---|
| `execution/youtube_channel_research.py` | ~100 quota units per query | find + rank channels → `.tmp/research_report.md` |
| `execution/competitor_teardown.py --thumbs` | ~1 unit per 50 videos | every long video of every competitor → `.tmp/competitors/videos.csv` |
| `execution/weekly_monitor.py` | a few units + one Claude call | weekly changes + insights → `memory/monitor_<date>.md` + alerts |
| `execution/your_channel_analytics.py` | OAuth | your own stats incl. watch time → `memory/your_channel_latest.md` |
| `execution/performance_snapshot.py` | OAuth | dated snapshot of traffic sources → `memory/channel_analysis_<date>.md` |
| `execution/export_to_sheets.py` | OAuth | push any CSV to a Google Sheet |

The YouTube Data API is free: 10,000 units a day. Search is the expensive call (100);
everything else here is 1 unit.

## Steps

1. **Queries.** Ask what the channel is about, then write 4-6 search phrases a viewer
   would type ("rain sounds for sleep", "dark academia study music"). Put them in
   `research.search_queries`, or pass `--query` for a quick try.
2. **Run** `python execution/youtube_channel_research.py`. Read `.tmp/research_report.md`.
3. **Pick 5-8 competitors**: mostly risers (under ~2 years old, high recent views per
   subscriber), plus one or two giants as the long-term blueprint. Paste the generated
   YAML block into `research.competitors`.
4. **Teardown**: `python execution/competitor_teardown.py --thumbs`. From the CSV, measure
   (don't guess):
   - median video length; share that mention the duration in the title
   - uploads per month over the last 90 days
   - the title pattern of their top 10 vs bottom 10 videos
   - the visual concept they repeat (look at the top thumbnails)
   - the scene rhythm of their biggest video (`docs/lessons-learned.md` has the cheap
     yt-dlp command that downloads only the first 2 minutes)
5. **Write the strategy** to `memory/channel_strategy.md` (template is there): the pattern,
   the numbers behind it, and what you will do differently. `examples/space-ambient/`
   shows a full worked example.
6. **Weekly**: `python execution/weekly_monitor.py` (cron line in its header). The first
   run is a baseline; changes show from the second.

## Honesty rules

- **Competitors' CTR, impressions and watch time are not public.** Only views, likes,
  length, dates, titles and thumbnails are. Never state a competitor CTR.
- Say how many videos a pattern rests on. "3 of 4" is an anecdote; "44 of 50" is a pattern.
- Check whether a pattern is just time (newer videos get a fresh-upload boost) before
  calling it a cause.

## Edge cases

- **429 rate limit**: the script backs off and retries; don't remove the sleeps.
- **Hidden subscriber counts** (under 1,000): handled; they rank on recent views.
- **Quota exhausted**: resets at midnight Pacific time.
