---
name: setup
description: First-run setup for Ambient YouTube Studio. Use when the user is new, asks to set up or configure the studio, or a script fails for a missing key, credentials.json, ffmpeg or channel.yaml value.
---

# Setup

Get a new user from clone to a working preview video, then to uploads. Be a patient guide:
most users are creators, not developers. One step at a time; check each before the next.

1. **Check what exists** (run, don't ask): `python3 --version` (3.10+), `ffmpeg -version`,
   whether `.venv/`, `.env`, `credentials.json` exist, and what `channel/channel.yaml` holds.
2. **Python env**: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
   ffmpeg missing: macOS `brew install ffmpeg`, Ubuntu `sudo apt install ffmpeg`,
   Windows `winget install ffmpeg`.
3. **First win before any keys**: if `scenes/` has a folder with images and a music file,
   run `/make-video` with `--preview 60` on it. If not, tell them to drop 3+ images and one
   mp3 into `scenes/test/`. A working preview in minutes is the point of this step.
4. **channel.yaml**: ask for the channel name and niche in one sentence; fill
   `channel.name`, `channel.niche`, `channel.intro_name`. Leave the rest at defaults.
5. **Keys**, only for what they want next, following `docs/setup.md`:
   - research → `YOUTUBE_API_KEY` (free)
   - titles / insights → `ANTHROPIC_API_KEY` (or `ant auth login`)
   - uploads → `credentials.json` + `python execution/authorize.py`, then publish the OAuth
     app (step 4 of docs/setup.md) or the login expires every 7 days
   - `channel.channel_id`: YouTube Studio → Settings → Channel → Advanced settings (UC...)
   Never ask the user to paste a key into the chat; they edit `.env` themselves.
6. **Check**: `python execution/channel_config.py` prints the config it sees.

End with what works now and the next command to try (usually `/research-niche`).
