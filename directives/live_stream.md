# Directive: Run a long live stream

> SOP for an 8-hour (or any length) scheduled YouTube live stream that tours your visuals,
> from a laptop, without rendering hours of 4K. Skill: `/go-live`.

## Goal

A scheduled broadcast with a complete "Upcoming" page (title, thumbnail, description),
that goes live at the set time, survives network drops, and ends itself when the plan
runs out. Archived as a normal video afterwards (under ~12 h).

## Tools

| Script | Use |
|---|---|
| `execution/build_stream.py` | stream plan → stream-ready assets in `.tmp/stream/` (resumable) |
| `execution/setup_broadcast.py` | create the scheduled broadcast + reusable stream key, dress it |
| `execution/go_live.py` | wait for the start, push to YouTube, reconnect on drops, end it |

## Steps

1. **Plan.** Write `.tmp/stream/stream_plan.json` (format at the top of `build_stream.py`):
   the clips and stills to tour, each with its music, strongest visuals first. Run
   `score_loop_seam.py` on every clip and leave out the POOR ones: in a stream they
   visibly jump every few seconds for 20 minutes.
2. **Build.** `python execution/build_stream.py` (takes a while; it resumes if stopped).
3. **Test privately first, 10 minutes:**
   ```bash
   python execution/setup_broadcast.py --kind test --metadata .tmp/stream/meta_test.json \
       --start <in 15 min, UTC ISO> --privacy private
   python execution/go_live.py --kind test --duration 600
   ```
   Watch it on YouTube; check picture, sound and a visual boundary.
4. **Schedule the real one** with `--kind main --privacy public --thumbnail ...`, then
   start `go_live.py --kind main` on a computer that stays on, plugged in, with sleep off.

## Why it is built this way

- An 8-hour 4K file is ~65-70 GB. Instead each clip is one seamless loop unit played N
  times with `-c copy`, so disk is a few GB and live CPU is near zero.
- YouTube ingest wants a keyframe every 2-4 s; finished masters have one every ~10 s, so
  every asset is re-encoded with a 2 s GOP, identical settings, so concat never breaks.
- Auto-stop is OFF on the broadcast: with it on, YouTube can end the stream during a
  reconnect. `go_live.py` ends it explicitly; position comes from the wall clock, so after
  a drop it resumes at the right place and the end time never slides.
- The stream key is fetched from the API at connect time and never written to disk.
