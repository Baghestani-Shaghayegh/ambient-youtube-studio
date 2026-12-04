# Directive: Let Claude watch a clip

> Claude looks at sampled frames of a local video, so it can describe a scene before
> writing metadata, or critique an AI-generated clip's motion before you regenerate it.

## Tool

`execution/analyze_video.py`: extracts evenly spaced frames with ffmpeg (640x360, cheap on
tokens), sends them to Claude (model from `CLAUDE_MODEL`, see `.env.example`), prints the
result.

## Modes

**Describe** (default), before metadata:
```bash
python execution/analyze_video.py scenes/my-video/03.mp4
```
JSON with `scene_type`, `dominant_colors`, `mood`, `visual_details`, `suggested_titles`.
Titles still follow `channel/metadata_style.md`.

**Motion critique**, for AI-generated clips (Kling, Runway, Sora, Veo, ...):
```bash
python execution/analyze_video.py clip.mp4 --motion
```
Does the camera really move, or zoom/pulse/rotate? Is there depth? Does anything morph?
How well will it loop? Plus concrete prompt fixes. `--frames N` samples more (default 8).

## When

- The user drops scenes and you don't know what is in them: describe.
- A clip "feels off": motion critique, then a better prompt.
- Pair with `score_loop_seam.py`: that measures the seam with numbers, this explains why.

## Learnings

- Same start and end keyframe in some generators gives a "breathing zoom" (in, then back
  out) that reads as fake. Use a single start frame and a slow forward move, and let the
  assembler's crossfade make the loop.
- Needs `ANTHROPIC_API_KEY` in `.env` and ffmpeg.
