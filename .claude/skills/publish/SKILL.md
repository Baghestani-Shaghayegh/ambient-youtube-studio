---
name: publish
description: Upload a finished video to YouTube, scheduled at the next slot, with Claude-written title and tags, thumbnail, playlist and companion Shorts. Use for "upload", "publish", "schedule" a finished video.
---

# Publish

Follow `directives/publish.md`. Needs `credentials.json` + tokens from `execution/authorize.py`
and `ANTHROPIC_API_KEY`.

1. Find the video (newest in `.tmp/final/`, prefer `_intro.mp4`) and the chosen thumbnail;
   confirm both with the user.
2. `generate_metadata.py` → show title, hook, tags. **Wait for an explicit yes.** Edit the
   JSON if they want changes.
3. `next_publish_time.py` → slot.
4. `upload_to_youtube.py --video ... --metadata ... --schedule <slot> --thumbnail ...`
   (long upload: run in the background).
5. Report the URL, time, Shorts, and the two manual Studio steps (end screen with a
   playlist element; related video on each Short) with direct Studio links.

Never upload public immediately, never skip the quality gate without the user saying why.
