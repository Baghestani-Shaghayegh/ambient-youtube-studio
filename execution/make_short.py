#!/usr/bin/env python3
"""
Make a vertical Short (1080x1920, default 30s) from a finished long video.

Takes the assembled long-form video (already looped, audio polished with fade-in),
center-crops it to 9:16, cuts the first N seconds, and adds an audio fade-out at
the end so the clip closes cleanly. Output is YouTube Shorts / Instagram Reels /
TikTok compatible (H.264 + AAC, 1080x1920).

Usage:
    python execution/make_short.py \
        --video .tmp/final/final_04.mp4 \
        --output .tmp/short_04.mp4 \
        [--duration 30] [--fade-out 2]

Notes:
    - Source must be 16:9 (1920x1080). The center 608x1080 slice is cropped and
      scaled up to 1080x1920. On slow ambient footage the upscale is invisible.
    - Uses the macOS hardware encoder (h264_videotoolbox) for speed.
    - Starting from the assembled final (not the raw clip) means the Short
      inherits the seamless video loop and the 3s audio fade-in for free.
"""
import argparse
import subprocess
import sys
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description="Make a 9:16 Short from a finished video")
    p.add_argument("--video", required=True, help="Path to assembled long-form video")
    p.add_argument("--output", required=True, help="Output path for the Short")
    p.add_argument("--duration", type=float, default=30.0, help="Short length in seconds (default 30)")
    p.add_argument("--fade-out", type=float, default=2.0, help="Audio fade-out length in seconds (default 2)")
    p.add_argument("--loop-native", action="store_true",
                   help="Shorts-algorithm mode (2026-07-20 research): cut from the MIDDLE of "
                        "the video (skips the 3s intro fade so the first frame is full "
                        "brightness/volume), no audio fade-out, and length matched to the "
                        "video's loop cycle so YouTube's autoloop replays it near-seamlessly. "
                        "Loop replays count as views and >100% retention is the strongest "
                        "Shorts ranking signal for sensory content. Use --duration for the "
                        "cycle length (1-2 loop units, ~10-13s ideal per the 35B-view study).")
    p.add_argument("--start", type=float, default=None,
                   help="Explicit start offset in seconds (loop-native default: 60.0 — deep "
                        "enough into the hour to be past the intro fade, and an exact "
                        "loop-unit boundary keeps start/end frames matching)")
    args = p.parse_args()

    src = Path(args.video)
    out = Path(args.output)
    if not src.exists():
        sys.exit(f"ERROR: file not found: {src}")

    # crop=floor(ih*9/16/2)*2 keeps the crop width even (required by yuv420p)
    if args.loop_native:
        # Start mid-video at full brightness/volume; no fades at all. For the loop
        # to be (near-)seamless when YouTube autoloops, --duration should be an
        # integer multiple of the final video's loop-unit length.
        start = args.start if args.start is not None else 60.0
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{start}",
            "-i", str(src),
            "-t", f"{args.duration}",
            "-vf", "crop='floor(ih*9/16/2)*2:ih',scale=1080:1920:flags=lanczos",
            "-c:v", "h264_videotoolbox", "-b:v", "10M",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out),
        ]
    else:
        fade_start = max(0.0, args.duration - args.fade_out)
        # --start applies here too. It used to be honoured ONLY in --loop-native mode, so
        # every Short silently came from 0:00 — on 2026-09-25 that produced eight Instagram
        # clips of the same opening scene (and the intro wordmark) before it was noticed.
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{args.start or 0}",
            "-i", str(src),
            "-t", f"{args.duration}",
            "-vf", "crop='floor(ih*9/16/2)*2:ih',scale=1080:1920:flags=lanczos",
            "-c:v", "h264_videotoolbox", "-b:v", "10M",
            "-pix_fmt", "yuv420p",
            "-af", f"afade=t=out:st={fade_start}:d={args.fade_out}",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out),
        ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"ffmpeg failed:\n{result.stderr[-800:]}")

    size_mb = out.stat().st_size / 1e6
    print(f"✓ Short ready: {out}  ({size_mb:.0f} MB, {args.duration:.0f}s, 1080x1920)")


if __name__ == "__main__":
    main()
