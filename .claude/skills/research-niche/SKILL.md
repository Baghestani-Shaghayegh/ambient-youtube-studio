---
name: research-niche
description: Find and rank the YouTube channels growing in the user's ambient/background-music niche, tear down the best competitors, and write the channel strategy. Use when the user asks what works in their niche, who the competitors are, or how to start a channel.
---

# Research a niche

Follow `directives/research_niche.md`. Needs `YOUTUBE_API_KEY` in `.env`.

1. Read `channel/channel.yaml` (`channel.niche`, `research.*`) and `memory/channel_strategy.md`.
2. If `research.search_queries` is empty or generic, propose 4-6 viewer search phrases for
   the niche and write them in (show the user).
3. `python execution/youtube_channel_research.py` → read `.tmp/research_report.md`.
4. Propose 5-8 competitors (mostly risers); on a yes, paste the YAML block from the report
   into `research.competitors`.
5. `python execution/competitor_teardown.py --thumbs`; analyse `.tmp/competitors/videos.csv`
   with pandas-free Python (csv module): median length, uploads/month, top-vs-bottom title
   patterns. Look at the top thumbnails (Read the image files).
6. Fill `memory/channel_strategy.md` with numbers and sample sizes.

Report: the 3 most useful findings, each with its number, and one concrete next video idea.
Never state competitor CTR or watch time: they are not public.
