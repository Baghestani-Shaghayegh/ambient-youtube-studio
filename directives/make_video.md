# Directive: Make a long ambient video

> SOP for turning scenes + music into an upload-ready 1-3 hour video. Living document:
> update it when you learn something. Skill: `/make-video`.

## Goal

A 4K (2160p) MP4 in `.tmp/final/`, H.264 + AAC, the requested length, with no visible
loop seam, plus 3-5 thumbnail candidates. Logged in `memory/upload_history.md`.

## Inputs

- **A scenes folder** (the normal path): `scenes/<video-name>/` holding images and/or
  short clips, made in ANY tool (Midjourney, ChatGPT images, Kling, Runway, Sora, Veo,
  Higgsfield, your own footage), plus **one music file** (mp3/wav/m4a).
  Scenes play in file-name order: name them `01.png`, `02.mp4`, ...
- **Length**: default 1 hour (`--duration 3600 --random-length`, so 60-67 min).
- Optional: one single clip to loop for the whole video (`assemble_video.py`).

If the folder is empty, offer to write scene prompts (step 1) or, if `HIGGSFIELD_API_KEY_ID`
is set, to generate clips with `execution/generate_clips.py` (paid, ask first, quote cost).

## Tools

| Script | Use |
|---|---|
| `execution/assemble_slideshow.py` | many scenes (stills and/or clips) → seamless cycle → full length. **Default.** |
| `execution/assemble_video.py` | one clip looped (crossfade / boomerang / dip loop modes) |
| `execution/score_loop_seam.py` | will this clip loop cleanly? Scores it and recommends a fade |
| `execution/analyze_video.py` | Claude looks at a clip: describe it, or critique its motion (`--motion`) |
| `execution/add_intro.py` | fade the channel name in over the opening (~1 min, no full re-encode) |
| `execution/make_thumbnails.py`, `check_thumbnail.py`, `add_4k_badge.py` | thumbnail candidates, checks, 4K badge |
| `execution/generate_clips.py` | optional, paid: generate clips via the Higgsfield API |

## Steps

### 1. Scene prompts (only if the user has no scenes yet)

Write `.tmp/scene_prompts/<video-name>.md` with **8 scenes on ONE theme**: an image prompt
and a motion prompt for each, ready to paste into whatever tool the user uses. Rules that
made our scenes work (details in `docs/lessons-learned.md`):

- **One theme and palette per video**, a different subject or viewpoint per scene.
- **A place, not a texture**: a named somewhere + a foreground object + a horizon +
  **one strong light source** + a warm/cool contrast. Never "a nebula" or "a star field"
  alone; never text, logos or close-up faces.
- Large, detailed subject; no big empty areas; "natural cinematic color grading" rather
  than "vivid".
- **Motion prompts: one slow camera move + one gentle natural motion.** Low motion loops;
  big motion never does.
- **Phrase motion positively** ("stars stay as fixed tiny points"). Kling-style models
  reject prompts stacked with negatives.
- Generate 2-3 per scene and keep the best. About half of all generations are unusable.

Then wait for the user to drop the results into `scenes/<video-name>/`.

### 2. Check the scenes

- For each clip: `python execution/score_loop_seam.py scenes/<name>/*.mp4`.
  POOR = it zooms or drifts one way and will jump; tell the user which ones, suggest
  regenerating with less motion. Look at any clip with a one-way mover (shooting star,
  comet, light streak); metrics miss those and they always break the loop.
- For stills: bigger than 3840x2160 is best (real 4K detail, smoother zoom). Smaller
  works but is upscaled; the script warns.

### 3. Preview, then render

```bash
python execution/assemble_slideshow.py --folder scenes/<name> --preview 60
# user checks the preview: drift, dissolves, colours
python execution/assemble_slideshow.py --folder scenes/<name> --duration 3600 --random-length
```

- Stills get a slow zoom-in (`--motion zoom-in`, default) or pan (`--motion pan|up|mixed`).
- With clips, scene length defaults to the shortest clip so nothing loops inside its scene.
  Fast scene changes (4-9 s) of moving clips are what the biggest channels in our niche do.
- `--random-length` adds 0-7 min so lengths vary naturally. It only adds, so a "1 Hour"
  claim stays true.
- 4K is the default (`--target-height 2160`). A 1-hour 4K render is ~3.5 GB and ~20 min.

### 4. Intro (if the channel uses one)

```bash
python execution/add_intro.py --video .tmp/final/final_<name>.mp4
```
Upload the `_intro.mp4`. The script cuts on a keyframe and **refuses its own output** if
the length is off by more than 1.5 s. Never loosen that check (a repeated 10 s of video
once shipped because of it).

### 5. Thumbnail candidates

```bash
python execution/make_thumbnails.py --video .tmp/final/final_<name>.mp4   # or --folder scenes/<name>
python execution/check_thumbnail.py .tmp/thumbs/<name>/cand_1.jpg          # exits 1 and says why
python execution/add_4k_badge.py .tmp/thumbs/<name>/cand_1.jpg             # only for real 2160p videos
```
Look at every candidate yourself (Read the image) before proposing it: the score cannot
tell a place from glare. `refresh_thumbnails.py` is a different tool, for re-cropping
thumbnails of videos that are already published.
Thumbnails are always 1280x720 (YouTube's stored size; there is no "4K thumbnail"),
60 KB - 2 MB, bright enough (mean luma 0.25-0.35, under ~15% near-black).
Show the user 3 candidates and say what is in each.

### 6. Hand-off

Report: file path, length, size, the scene list, the thumbnail candidates. Next step is
`/publish`. **Keep the render and the scenes folder until the companion Shorts exist**:
Shorts are cut from them.

## Quality checklist (before saying "done")

- [ ] Duration matches the target (the script verifies with ffprobe)
- [ ] 2160p, has an audio track
- [ ] Watched the preview's dissolves and at least one full cycle boundary
- [ ] Logged in `memory/upload_history.md` (automatic)
- [ ] 3 thumbnail candidates that pass `check_thumbnail.py`

## Edge cases

- **ffmpeg missing**: macOS `brew install ffmpeg`, Ubuntu `sudo apt install ffmpeg`,
  Windows `winget install ffmpeg`.
- **Disk**: a 3-hour 4K master at CRF 18 is ~50 GB; CRF 20 ~40 GB. Check free space first.
- **Several audio files in the folder**: keep one, or pass `--audio`.
- **Clip has a generator watermark**: don't hide or crop it. Use a plan or export that
  comes without one, or a different clip.
- **A clip will not loop** after trimming and fade tuning: replace the clip. Do not spend
  an hour on fades; the footage decides the seam, not the fade.

## Changelog

- 2026-12 — generalized for public release: one-folder input, any scene source.
