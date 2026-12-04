"""
assemble_video.py

Assembles a YouTube-ready video by:
  1. Preprocessing the raw clip — optional upscale + creates seamless loop
  2. Looping the clean clip to target duration
  3. Looping the audio track
  4. Merging both into a final MP4

Usage:
  python execution/assemble_video.py \
    --video ".tmp/raw/video_01.mp4" \
    --audio ".tmp/raw/audio_01.mp3" \
    --duration 3600 \
    --title "Purple Nebula"

Output: .tmp/final/final_01.mp4

Requirements:
  ffmpeg installed (brew install ffmpeg / apt install ffmpeg)
"""

import os
import sys
import re
import math
import random
import subprocess
import argparse
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

OUTPUT_DIR = Path(__file__).parent.parent / ".tmp" / "final"
MEMORY_DIR = Path(__file__).parent.parent / "memory"
UPLOAD_HISTORY = MEMORY_DIR / "upload_history.md"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def check_ffmpeg() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def check_ffprobe() -> bool:
    try:
        subprocess.run(["ffprobe", "-version"], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def get_duration(file_path: Path) -> float:
    """Get duration of a media file in seconds using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            str(file_path)
        ],
        capture_output=True, text=True
    )
    if result.returncode != 0 or not result.stdout.strip():
        return 0.0
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def make_seamless_audio_loop(audio_path: Path, output: Path, crossfade: float = 3.0) -> Path:
    """Build a seamless, crossfade-looping audio unit.

    A plain -stream_loop concatenation produces an audible click/level-drop at
    every repeat because the track's end and start don't match. We fix that the
    same way the video is fixed: crossfade the tail back into the head so the
    unit's end flows continuously into its own start when looped.

    Unit = mid + acrossfade(tail, head):
      mid   = A[CF : DUR-CF]      (plays the steady middle)
      tail  = A[DUR-CF : DUR]     (continues smoothly out of mid)
      head  = A[0 : CF]           (fades in to where mid begins)
      acrossfade(tail, head) is an equal-power blend, so when the unit loops the
      end (~A[CF]) meets the start (A[CF]) with no jump.
    Loop unit length = DUR - CF.
    """
    duration = get_duration(audio_path)
    if duration <= 0:
        raise RuntimeError(f"Could not read duration of {audio_path.name}.")

    # keep the crossfade sane for short clips
    cf = min(crossfade, duration / 4)
    mid_end = duration - cf

    filtergraph = (
        f"[0:a]atrim={cf:.4f}:{mid_end:.4f},asetpts=N/SR/TB[mid];"
        f"[0:a]atrim={mid_end:.4f}:{duration:.4f},asetpts=N/SR/TB[tail];"
        f"[0:a]atrim=0:{cf:.4f},asetpts=N/SR/TB[head];"
        f"[tail][head]acrossfade=d={cf:.4f}:c1=tri:c2=tri[blend];"
        f"[mid][blend]concat=n=2:v=0:a=1[out]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(audio_path),
        "-filter_complex", filtergraph,
        "-map", "[out]",
        "-c:a", "pcm_s16le",   # lossless intermediate so repeated looping stays clean
        str(output),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Seamless audio loop failed:\n{result.stderr[-500:]}")
    return output


def format_duration(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


def get_video_dimensions(file_path: Path) -> tuple:
    """Return (width, height) of the first video stream."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=p=0",
            str(file_path)
        ],
        capture_output=True, text=True
    )
    if result.returncode != 0 or not result.stdout.strip():
        return (1920, 1080)  # safe fallback
    try:
        w, h = result.stdout.strip().split(",")
        return (int(w), int(h))
    except Exception:
        return (1920, 1080)


def preprocess_clip_boomerang(raw_clip: Path, output: Path) -> Path:
    """
    BOOMERANG (forward then reverse) for a guaranteed-seamless loop.

    Use this when the clip's motion accumulates (zoom-in, rotation, forward dolly) so its
    end frame doesn't match its start — a crossfade can't hide that "pop". Playing the clip
    forward then in reverse means the end of the reverse IS the start of the forward, so the
    loop is mathematically seamless with no blend. The motion gently "breathes" in and out,
    which looks natural on slow ambient space footage.
    """
    vid_w, vid_h = get_video_dimensions(raw_clip)
    print(f"  Boomerang mode (forward+reverse) for a seamless loop")

    clean_stage = "[0:v]null[clean];"

    filter_complex = (
        f"{clean_stage}"
        f"[clean]split[fwd][rev];"
        f"[rev]reverse[rrev];"
        f"[fwd][rrev]concat=n=2:v=1:a=0[out]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(raw_clip),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-an",
        str(output),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Boomerang preprocessing failed:\n{result.stderr[-700:]}")
    print(f"  Boomerang clip: {get_duration(output):.1f}s  →  {output.name}")
    return output


def build_clean_stage(raw_clip: Path, target_height: int):
    """
    Shared first stage: optional upscale, producing a [clean] label.

    Returns (filter_fragment, out_w, out_h). Factored out so every loop mode gets
    identical geometry handling; the upscale must happen in THIS pass (see the note
    in preprocess_clip).
    """
    vid_w, vid_h = get_video_dimensions(raw_clip)

    if target_height and target_height != vid_h:
        out_h = target_height
        out_w = round(vid_w * target_height / vid_h / 2) * 2
        frag = f"[0:v]scale={out_w}:{out_h}:flags=lanczos[clean];"
    else:
        out_w, out_h = vid_w, vid_h
        frag = "[0:v]null[clean];"
    return frag, out_w, out_h


def preprocess_clip_dip(raw_clip: Path, output: Path, dip: float = 0.6, crf: int = 18,
                        target_height: int = 0) -> Path:
    """
    FADE-DIP loop: fade down to black at the end of the clip and up from black at the
    start, then plain-concat copies. The reset is hidden IN DARKNESS instead of being
    blended through, so nothing ghosts and nothing doubles.

    Use when a crossfade smears — a one-way travelling object (video_07's light streak,
    2026-07-13) or lateral star drift that cross-dissolves each star into two.

    THE TRADE-OFF, and it is a real one: the screen dims once per loop unit. The unit
    here is the WHOLE clip (no bridge is consumed), so an 8s clip dips ~1,350 times
    across three hours. Global luminance change is very easy to notice, even with eyes
    half closed, so on sleep content this can read as a rhythmic blink. Video 07 used
    0.6s at a ~5.9s cycle and the note recorded the "breath" as the accepted cost.
    Judge it by watching, not by the numbers — the seam metrics cannot see it.
    """
    duration = get_duration(raw_clip)
    if duration <= 0:
        raise RuntimeError(f"Could not read duration of {raw_clip.name}.")
    dip = min(dip, duration / 4)

    clean_stage, out_w, out_h = build_clean_stage(raw_clip, target_height)
    print(f"  Clip: {duration:.1f}s  |  {out_w}x{out_h}  |  FADE-DIP {dip:.2f}s each side")

    filter_complex = (
        f"{clean_stage}"
        f"[clean]fade=t=in:st=0:d={dip:.4f},"
        f"fade=t=out:st={duration - dip:.4f}:d={dip:.4f}[out]"
    )

    cmd = ["ffmpeg", "-y", "-i", str(raw_clip),
           "-filter_complex", filter_complex, "-map", "[out]",
           "-c:v", "libx264", "-preset", "fast", "-crf", str(crf),
           "-pix_fmt", "yuv420p", "-an", str(output)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Dip preprocessing failed:\n{result.stderr[-700:]}")
    print(f"  Preprocessed clip: {get_duration(output):.1f}s  →  {output.name}")
    return output


def preprocess_clip(raw_clip: Path, output: Path, fade_duration: float = 2.0,
                     fade_curve: str = "fade", crf: int = 18,
                     target_height: int = 0) -> Path:
    """
    Fix the raw clip before looping:
      1. Optionally upscale (same pass, one encode)
      2. Create a mathematically seamless crossfade loop

    Seamless loop math (the key insight):
      The bridge crossfades from the ENDING into the BEGINNING of the clip.
      After the bridge, the video is at frame[fade_duration] — NOT frame[0].
      So main must ALSO start at frame[fade_duration], not frame[0].
      That way: end-of-bridge = start-of-main = same frame → truly seamless.

      Timeline of the processed clip:
        [fade_dur → fade_start] + [bridge: ending→beginning]
         ^starts at F             ^ends at frame[F]
      When looped: ...frame[F]...frame[fade_start]...bridge...frame[F]...  ✓

    Re-encodes the clip (required for filters). Fast because clips are short.
    """
    duration = get_duration(raw_clip)
    if duration <= 0:
        raise RuntimeError(f"Could not read duration of {raw_clip.name}. Is ffprobe installed?")

    # Cap fade to a quarter of the clip length
    fade_duration = min(fade_duration, duration / 4)
    fade_start = duration - fade_duration

    # Literal pixel dimensions — avoids iw/ih expression failures on newer ffmpeg
    vid_w, vid_h = get_video_dimensions(raw_clip)

    # Output resolution. UPSCALING IS DONE HERE, in the same pass as the loop
    # bridge, so the clip is encoded once rather than twice — a
    # separate upscale step would add a generation of loss before this encode.
    # Why upscale at all (2026-09-07): YouTube assigns its encoding ladder by
    # RESOLUTION TIER, not by how much real detail is present. A 2160p upload gets
    # VP9/AV1 at high bitrate; a 1080p upload gets the cheap H.264 tier. Our dense
    # star fields are the worst case for compression (thousands of tiny
    # high-contrast points = pure high-frequency detail), so the weaker tier is
    # exactly what was making them look soft. Upscaled 720p->2160p gains no real
    # detail but keeps far more of what it has. Verified: competitor channel
    # A competitor served 3840x2160; our 1080p uploads topped out at 1920x1080.
    if target_height and target_height != vid_h:
        out_h = target_height
        out_w = round(vid_w * target_height / vid_h / 2) * 2   # keep even for yuv420p
        print(f"  Clip: {duration:.1f}s  |  {vid_w}x{vid_h} -> {out_w}x{out_h} (lanczos)"
              f"  |  Crossfade: {fade_duration:.1f}s")
    else:
        out_w, out_h = vid_w, vid_h
        print(f"  Clip: {duration:.1f}s  |  Resolution: {vid_w}x{vid_h}  |  Crossfade: {fade_duration:.1f}s")

    if (out_w, out_h) != (vid_w, vid_h):
        clean_stage = f"[0:v]scale={out_w}:{out_h}:flags=lanczos[clean];"
    else:
        clean_stage = "[0:v]null[clean];"

    # ffmpeg filter chain:
    # [0:v] → clean (upscaled if asked) → split into 3 streams
    #   v1 → main body: from fade_duration to fade_start  ← starts at F, not 0
    #   v2 → ending: last fade_duration seconds
    #   v3 → beginning: first fade_duration seconds (used in bridge only)
    # xfade(ending → beginning) = smooth bridge, ends at frame[fade_duration]
    # concat(main, bridge) → starts at frame[F], ends at frame[F] → seamless ✓
    filter_complex = (
        f"{clean_stage}"
        # Split into 3 copies
        f"[clean]split=3[v1][v2][v3];"
        # Main body: fade_duration → fade_start (NOT from 0 — this is the loop fix)
        f"[v1]trim={fade_duration:.4f}:{fade_start:.4f},setpts=PTS-STARTPTS[main];"
        # Ending: last fade_duration seconds
        f"[v2]trim={fade_start:.4f}:{duration:.4f},setpts=PTS-STARTPTS[ending];"
        # Beginning: first fade_duration seconds (bridge fades into these frames)
        f"[v3]trim=0:{fade_duration:.4f},setpts=PTS-STARTPTS[beginning];"
        # Crossfade ending → beginning. fade_curve: 'fade' = linear blend;
        # 'fadeslow' = eased blend that enters/exits the transition more gently
        # (use when the fade START is what viewers notice, e.g. slow-zoom footage)
        f"[ending][beginning]xfade=transition={fade_curve}:duration={fade_duration:.4f}:offset=0[bridge];"
        # Concat: main starts at frame[F], bridge ends at frame[F] → seamless
        f"[main][bridge]concat=n=2:v=1:a=0[out]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(raw_clip),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", str(crf),    # 18 = nearly lossless; raise to shrink the file.
                             # The final 2-3h master is a -c:v copy concat of this
                             # unit, so THIS value sets the master's bitrate/size.
                             # YouTube re-encodes to ~8 Mbps for 1080p24 anyway, so
                             # CRF 20-22 costs nothing a viewer sees but cuts the
                             # upload 20-40% (2026-08-06: 3h went 14.4GB -> 11.4GB).
        "-pix_fmt", "yuv420p",
        "-an",               # no audio — handled separately later
        str(output)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Clip preprocessing failed:\n{result.stderr[-700:]}")

    processed_duration = get_duration(output)
    print(f"  Preprocessed clip: {processed_duration:.1f}s  →  {output.name}")
    return output


def assemble_video(
    video_path: Path,
    audio_path: Path,
    target_duration: int,
    title: str,
    output_path: Path = None,
    fade_duration: float = 2.0,
    audio_crossfade: float = 15.0,
    loop_mode: str = "crossfade",
    fade_curve: str = "fade",
    crf: int = 18,
    target_height: int = 0,
) -> Path:
    """
    Full pipeline:
      Step 0 — Preprocess: create seamless loop
      Step 1 — Loop the clean clip to target duration (stream copy, fast)
      Step 2 — Loop audio to target duration (encode to AAC)
      Step 3 — Merge video + audio into final MP4
    """

    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Output filename: number from video file (video_01 → final_01)
    num_match = re.search(r"(\d+)", video_path.stem)
    if num_match:
        slug = num_match.group(1).zfill(2)
    elif title:
        slug = slugify(title)
    else:
        slug = datetime.now().strftime("%Y%m%d-%H%M%S")

    if output_path is None:
        output_path = OUTPUT_DIR / f"final_{slug}.mp4"

    print(f"\n{'='*60}")
    print("Video Assembly")
    print(f"{'='*60}")
    print(f"Video : {video_path.name}")
    print(f"Audio : {audio_path.name}")
    print(f"Target: {format_duration(target_duration)}")
    print(f"Output: {output_path}")
    print(f"{'='*60}\n")

    # --- Step 0: Preprocess — seamless loop ---
    clean_clip = OUTPUT_DIR / f"_tmp_clean_{slug}.mp4"
    print("Step 0/3: Preprocessing clip (seamless loop)...")
    if loop_mode == "boomerang":
        preprocess_clip_boomerang(video_path, clean_clip)
    elif loop_mode == "dip":
        preprocess_clip_dip(video_path, clean_clip, dip=fade_duration,
                            crf=crf, target_height=target_height)
    else:
        preprocess_clip(video_path, clean_clip, fade_duration=fade_duration, fade_curve=fade_curve,
                        crf=crf, target_height=target_height)

    # --- Steps 1-3 combined: loop video + loop audio + mux, in ONE ffmpeg pass ---
    # This used to be three steps writing a full-size video-only intermediate
    # (_tmp_video_NN.mp4) and then copying it again into the final, so TWO copies of a
    # multi-GB master existed at once. At 1080p that was merely wasteful; at 4K it is
    # fatal — a 36 GB master needs 72 GB of headroom and the 2026-09-08 render of
    # video 29 died with "No space left on device" after filling the disk to 100%,
    # leaving a corrupt file with no moov atom. Muxing straight from the concat
    # playlist halves the peak requirement and skips a 36 GB write plus read.
    print("Step 1/2: Building loop playlist and seamless audio...")

    clip_duration = get_duration(clean_clip)
    if clip_duration <= 0:
        raise RuntimeError("Could not read preprocessed clip duration.")

    repeat_count = math.ceil(target_duration / clip_duration) + 2  # +2 safety margin
    playlist_path = OUTPUT_DIR / f"_playlist_{slug}.txt"
    with open(playlist_path, "w") as f:
        for _ in range(repeat_count):
            f.write(f"file '{clean_clip.resolve()}'\n")

    # Seamless audio loop unit — a long crossfade so repeats don't click. 15s is the
    # sweet spot for ambient drone (tonal morph gentler than the track's own movement).
    seamless_unit = OUTPUT_DIR / f"_tmp_audioloop_{slug}.wav"
    make_seamless_audio_loop(audio_path, seamless_unit, crossfade=audio_crossfade)
    print(f"  {repeat_count} video repeats  |  audio unit {get_duration(seamless_unit):.1f}s")

    print("Step 2/2: Muxing to final (video stream-copied, audio encoded)...")
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(playlist_path),
        "-stream_loop", "-1", "-i", str(seamless_unit),
        "-t", str(target_duration),
        "-c:v", "copy",                        # loop unit already encoded — no re-encode
        "-af", "afade=t=in:st=0:d=3",          # ease the very start in
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(output_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    playlist_path.unlink(missing_ok=True)
    seamless_unit.unlink(missing_ok=True)
    if result.returncode != 0:
        # A partial file is worse than none — it looks like a render but has no moov atom.
        output_path.unlink(missing_ok=True)
        raise RuntimeError(f"Mux failed (partial output removed):\n{result.stderr[-700:]}")

    # Clean up temp files
    clean_clip.unlink(missing_ok=True)

    size_mb = output_path.stat().st_size / 1024 / 1024
    print(f"  Done — {size_mb:.0f} MB")

    # --- Verify with ffprobe ---
    if check_ffprobe():
        actual_duration = get_duration(output_path)
        if actual_duration > 0:
            print(f"\nVerification: {format_duration(int(actual_duration))} (target: {format_duration(target_duration)})")
            if abs(actual_duration - target_duration) > 10:
                print(f"  WARNING: Duration off by {abs(actual_duration - target_duration):.0f}s")

    print(f"\n✓ Final video ready: {output_path}")
    print(f"  Size: {size_mb:.0f} MB ({size_mb / 1024:.1f} GB)")
    return output_path


def log_to_history(video_path: Path, audio_path: Path, title: str,
                   target_duration: int, output_path: Path):
    """Append this assembly to memory/upload_history.md."""
    MEMORY_DIR.mkdir(exist_ok=True)

    entry = (
        f"\n## {datetime.now().strftime('%Y-%m-%d')}\n"
        f"- **Title**: {title}\n"
        f"- **Video clip**: {video_path.name}\n"
        f"- **Audio track**: {audio_path.name}\n"
        f"- **Duration**: {format_duration(target_duration)}\n"
        f"- **Output**: {output_path}\n"
        f"- **Uploaded**: no\n"
    )

    if UPLOAD_HISTORY.exists():
        existing = UPLOAD_HISTORY.read_text()
        UPLOAD_HISTORY.write_text(existing + entry)
    else:
        UPLOAD_HISTORY.write_text(
            "# Upload History\n\nEvery assembled and uploaded video.\n" + entry
        )

    print(f"  Logged to {UPLOAD_HISTORY}")


def main():
    parser = argparse.ArgumentParser(description="Assemble a long looped YouTube video")
    parser.add_argument("--video", required=True, help="Path to raw video clip")
    parser.add_argument("--audio", required=True, help="Path to music track")
    parser.add_argument("--duration", type=int, default=3600,
                        help="Target duration in seconds (default: 3600 = 1 hour)")
    parser.add_argument("--title", default="",
                        help="Video title (used for filename slug)")
    parser.add_argument("--output", default=None,
                        help="Custom output path (optional)")
    parser.add_argument("--fade", type=float, default=2.0,
                        help="Video crossfade duration in seconds for seamless loop (default: 2.0)")
    parser.add_argument("--audio-crossfade", type=float, default=15.0,
                        help="Audio loop crossfade in seconds; tune per track (default: 15.0)")
    parser.add_argument("--loop-mode", choices=["crossfade", "boomerang", "dip"], default="crossfade",
                        help="Video loop method. 'boomerang' (forward+reverse) for clips whose "
                             "motion accumulates (zoom/rotation) so the end doesn't match the start.")
    parser.add_argument("--fade-curve", default="fade", choices=["fade", "fadeslow", "fadefast"],
                        help="xfade transition curve for the loop bridge. 'fadeslow' eases in/out "
                             "more gently — use when the start of the fade is what viewers notice.")
    parser.add_argument("--random-length", action="store_true",
                        help="Add a random 0-7 minutes to --duration so uploads are not "
                             "all identical in length. Standing rule since 2026-09-08 "
                             "(user request). Never subtracts, so a video titled "
                             "'3 Hours' is always at least 3 hours.")
    parser.add_argument("--random-extra-max", type=int, default=420,
                        help="Upper bound in seconds for --random-length (default 420 = 7 min)")
    parser.add_argument("--target-height", type=int, default=0,
                        help="Upscale output to this height in the same pass as the "
                             "loop (e.g. 2160 for 4K). 0 = keep source. "
                             "Standing rule since 2026-09-07: use 2160 for every long "
                             "video — YouTube picks its encoding ladder by resolution "
                             "tier, so a 2160p upload gets VP9/AV1 at high bitrate "
                             "while 1080p gets the cheap H.264 tier.")
    parser.add_argument("--crf", type=int, default=18,
                        help="x264 CRF for the loop unit, which sets the final master's "
                             "bitrate (18=default/largest, 20-22 shrink the upload 20-40%% "
                             "with no visible loss after YouTube's own re-encode).")
    args = parser.parse_args()

    # Randomised length. Every upload had been exactly 3h00m00s because the pipeline
    # targets a fixed 10800s; the user asked (2026-09-08) for varied lengths so the
    # catalogue is not uniform. Only ever ADDS time — a "3 Hours" title must stay true.
    if args.random_length:
        extra = random.randint(0, max(0, args.random_extra_max))
        args.duration += extra
        print(f"Random length: +{extra}s → {format_duration(args.duration)}")

    if not check_ffmpeg():
        print("ERROR: ffmpeg is not installed.")
        print("  Mac:   brew install ffmpeg")
        print("  VPS:   sudo apt install -y ffmpeg")
        sys.exit(1)

    if not check_ffprobe():
        print("ERROR: ffprobe is not installed (comes with ffmpeg).")
        sys.exit(1)

    video_path = Path(args.video).expanduser().resolve()
    audio_path = Path(args.audio).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve() if args.output else None
    title = args.title or video_path.stem

    output = assemble_video(
        video_path=video_path,
        audio_path=audio_path,
        target_duration=args.duration,
        crf=args.crf,
        target_height=args.target_height,
        title=title,
        output_path=output_path,
        fade_duration=args.fade,
        audio_crossfade=args.audio_crossfade,
        loop_mode=args.loop_mode,
        fade_curve=args.fade_curve,
    )

    log_to_history(video_path, audio_path, title, args.duration, output)

    print(f"\nNext steps:")
    print(f"  1. Generate thumbnail: python execution/generate_thumbnail.py \"{title}\"")
    print(f"  2. Upload to YouTube")


if __name__ == "__main__":
    main()
