---
name: go-live
description: Plan, build, test and run a long scheduled YouTube live stream (e.g. 8 hours) that tours the user's existing visuals and music. Use for "live stream", "go live", "24/7 stream".
---

# Go live

Follow `directives/live_stream.md`. Order matters:

1. Help write `.tmp/stream/stream_plan.json` from the user's scenes and clips (score clips
   with `score_loop_seam.py`; leave out POOR ones).
2. `build_stream.py` (background; resumable).
3. **Always a 10-minute private test first** (`--kind test`), and the user watches it.
4. Then the real broadcast with `setup_broadcast.py --kind main`, and `go_live.py --kind main`
   on a machine that stays awake for the whole stream.

Never start a public stream without the test passing.
