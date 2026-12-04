---
name: make-video
description: Turn a folder of scenes (images and/or clips from any tool) plus a music file into an upload-ready seamless 4K ambient video with thumbnail candidates. Also writes scene prompts when the user has no scenes yet. Use for "make a video", "render", "assemble", or a scenes folder name.
---

# Make a video

Follow `directives/make_video.md` exactly. Argument: a folder name under `scenes/` (optional).

- No folder or empty folder → offer scene prompts (step 1 of the directive), stop and wait.
- Otherwise: check clips with `score_loop_seam.py`, run a 60 s `--preview`, ask the user to
  watch it, then render the full length (`--duration 3600 --random-length` unless told).
- Intro if `channel.intro_name` is set → `add_intro.py`.
- Thumbnails: `make_thumbnails.py`, Read each candidate, run `check_thumbnail.py`, badge
  only real 2160p videos.

A 1-hour 4K render takes ~20 minutes: run it in the background and say so.
End with: file, length, size, 3 thumbnail candidates described, and "next: /publish".
