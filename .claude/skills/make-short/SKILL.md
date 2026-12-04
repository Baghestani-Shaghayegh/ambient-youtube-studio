---
name: make-short
description: Cut, check and schedule YouTube Shorts from an already uploaded long video, or find long videos that have no Shorts yet. Use for "make shorts", "missing shorts", "short from video X".
---

# Make Shorts

Shorts are normally made by `/publish`. Use this to add them later.

- `python execution/companion_short.py --audit` → long videos without Shorts.
- `python execution/companion_short.py --fix` → make them (needs the local render and
  scenes; tell the user which are missing if not).
- One specific clip: `python execution/make_short.py --help`, then schedule with
  `companion_short.py`'s options.

Short titles come from `channel/short_titles.txt` (lowercase feelings, never the place).
Remind the user to set **Related video** on each Short in Studio.
