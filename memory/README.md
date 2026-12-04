# memory/

Claude's notebook for **your** channel. Scripts write here, and Claude reads it at the start of
a task, so it remembers what was made, what was learned and what the competitors are doing.

| File | Written by | What |
|---|---|---|
| `channel_strategy.md` | you + Claude (`/research-niche`) | the plan: title pattern, length, rhythm, look |
| `upload_history.md` | the assemblers and the uploader | every render and upload |
| `competitor_snapshot.json`, `monitor_<date>.md` | `weekly_monitor.py` | weekly competitor changes |
| `your_channel_latest.md`, `channel_analysis_<date>.md` | analytics scripts | your own numbers |
| `reel_queue.json`, `instagram_history.md` | Instagram scripts (optional) | the Reel queue and log |

These files are about your channel. The `.gitignore` keeps everything here except this
README and the strategy template out of git, so a public fork never publishes your stats.
Files are created the first time a script writes them. Remove those lines if you want
your notes versioned in a **private** repo.
