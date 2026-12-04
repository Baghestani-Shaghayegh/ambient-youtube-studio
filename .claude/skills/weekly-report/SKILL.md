---
name: weekly-report
description: Weekly check on the user's channel and competitors: what changed, which videos are breaking out, and what to do next. Use for "weekly report", "how are we doing", "what are competitors doing".
---

# Weekly report

1. `python execution/weekly_monitor.py` (sends alerts if configured; `--no-ai` skips Claude).
2. If `token_yt.json` exists (after `execution/authorize.py`): `python execution/your_channel_analytics.py`.
3. Read the new `memory/monitor_<date>.md`, `memory/your_channel_latest.md`,
   `memory/channel_strategy.md` and the end of `memory/upload_history.md`.

Report in under 15 lines: our numbers vs last week, the 1-2 competitor videos breaking out
and why (title, length, look), and **one** change to try next week. Add it to the
"testing now" table in `memory/channel_strategy.md`. Say when a change is too small to mean
anything. Mention `crontab` (line in `weekly_monitor.py`'s header) if it is not scheduled.
