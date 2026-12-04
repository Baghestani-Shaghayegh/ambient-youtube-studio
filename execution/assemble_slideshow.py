"""
assemble_slideshow.py

Build a long ambient video from MANY scenes (stills and/or clips) that cycle,
instead of ONE clip looped for three hours.

Why this exists (from studying a competitor that grew fast with this format):

  1. It ends the loop-seam problem outright. Every "it stretches" complaint since
     video 16 is a property of looping ONE moving clip: the camera drifts or
     zooms, and the end state cannot match the start state. A still has no motion
     to mismatch, and a change between two DIFFERENT scenes reads as deliberate
     editing rather than as a glitch.
  2. Stills can be generated at real 4K. Most video generators hand out 720p-1080p,
     so "4K" videos made from clips are upscales — better encoding tier, no new
     detail. An oversized still gives genuine detail at 2160p.
  3. It yields 15-20 thumbnail candidates per video instead of one.
  4. It moves us off the "templated, replicable-at-scale" profile that YouTube's
     inauthentic-content policy targets.

## How the seamless cycle works

Same trick as preprocess_clip() in assemble_video.py, but arranged so we never
have to trim a long stream (which would force ffmpeg to buffer ~an hour of 4K
frames — impossible in RAM).

Scene 1 is rendered TWICE, as two different parts of its own pan:

    s1_tail  = scene 1 from pan-time F to L   (length L-F)
    s2 .. sN = scenes 2..N, full              (length L each)
    s1_head  = scene 1 from pan-time 0 to F   (length F)

Chain them with N crossfades of length F:

    s1_tail -> s2 -> ... -> sN -> s1_head

The final crossfade consumes all of s1_head, so the last frame of the cycle is
scene 1 at pan position F — which is exactly the first frame of s1_tail. The
cycle therefore concatenates with itself seamlessly, and its length is:

    cycle = N*L - N*F

That unit is then stream-copied to the target duration, exactly like the
single-clip pipeline.

## Motion

Stills get a slow linear PAN, not a zoom. Two reasons:
  * zoompan steps in integer pixels while scaling UP, which is what caused the
    judder we rejected on video 13.
  * Here the pan window is cropped from an OVERSIZED source and then scaled DOWN
    to the output. Downscaling makes a 1px source step land as a sub-pixel output
    step, so the drift is smooth for free. The bigger the source image relative to
    3840x2160, the smoother the motion — generate images larger than the output.

If a source is smaller than the output it is upscaled to the working size first;
this still works, but the motion is less smooth and the detail is not real. The
script warns when it happens.

## Usage

Easiest: put your scenes (images and/or short clips, from ANY tool: Midjourney, Kling,
Runway, Sora, Veo, your own footage...) and ONE music file in a folder, then:

    python execution/assemble_slideshow.py --folder scenes/my-first-video --preview 60
    python execution/assemble_slideshow.py --folder scenes/my-first-video --duration 3600

Scenes play in file-name order (name them 01.png, 02.mp4, ...), or add --shuffle-seed 7.

Full control:

    python execution/assemble_slideshow.py \
      --scenes ".tmp/raw/scenes_29/*.png" \
      --audio ".tmp/raw/audio_29.mp3" \
      --duration 10800 \
      --scene-len 180 --fade 2.0 \
      --target-height 2160 --crf 18 \
      --output ".tmp/final/final_29.mp4" \
      --title "video_29_final"

Add --preview 90 to render a short sample of the first few scenes before
committing to the full render. Always do this first — the full 4K render is slow.
"""

import argparse
import glob
import math
import random
import subprocess
import sys
from pathlib import Path

# Reuse the proven audio-loop / probing helpers rather than reimplementing them.
sys.path.insert(0, str(Path(__file__).parent))
from assemble_video import (  # noqa: E402
    check_ffmpeg, check_ffprobe, get_duration, get_video_dimensions,
    make_seamless_audio_loop, format_duration, log_to_history, OUTPUT_DIR,
)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def resolve_folder(folder: Path) -> tuple:
    """--folder: every image/clip in it is a scene (file-name order); the one audio file
    in it is the music. Lets people bring scenes from any tool with zero flags."""
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")
    audio = sorted(f for f in folder.iterdir() if f.suffix.lower() in AUDIO_EXTS)
    if not audio:
        sys.exit(f"No music in {folder}. Add one .mp3/.wav/.m4a file, or pass --audio.")
    if len(audio) > 1:
        sys.exit(f"{len(audio)} audio files in {folder}: "
                 f"{', '.join(a.name for a in audio)}. Keep one, or pass --audio.")
    return [str(folder)], str(audio[0])

# Pan directions as (x0, y0) -> (x1, y1) in normalised travel-room coordinates,
# where 0 = one edge of the available margin and 1 = the other. Cycled across
# scenes so the movement does not feel mechanical.
PAN_DIRECTIONS = [
    (0.0, 0.5, 1.0, 0.5),   # left  -> right
    (1.0, 0.5, 0.0, 0.5),   # right -> left
    (0.5, 0.0, 0.5, 1.0),   # top   -> bottom
    (0.5, 1.0, 0.5, 0.0),   # bottom-> top
    (0.0, 0.0, 1.0, 1.0),   # diagonal down-right
    (1.0, 1.0, 0.0, 0.0),   # diagonal up-left
    (1.0, 0.0, 0.0, 1.0),   # diagonal down-left
    (0.0, 1.0, 1.0, 0.0),   # diagonal up-right
]


def get_image_dimensions(path: Path) -> tuple:
    """Width/height of a still. ffprobe reads images fine, so reuse it."""
    return get_video_dimensions(path)


def build_scene_filter(idx: int, src_w: int, src_h: int, out_w: int, out_h: int,
                       duration: float, seg_start: float, pan_span: float,
                       pan_margin: float, direction: tuple, is_video: bool,
                       fps: int, sharpen: float = 0.0, motion: str = "zoom-in",
                       zoom: float = 1.10) -> str:
    """
    Filter chain for one scene, producing a stream labelled [v<idx>].

    seg_start is where in this scene's OWN pan the segment begins — non-zero only
    for the s1_tail segment, which starts F seconds into scene 1's pan so the
    cycle can close on itself.

    pan_span is ALWAYS the full scene length, never the segment length. Scene 1 is
    split across two segments (s1_head = pan seconds 0..F, s1_tail = pan seconds
    F..L) and both must sample the SAME pan line, or the cycle will not close:
    s1_head would race through the whole travel in F seconds and end nowhere near
    where s1_tail begins. Getting this wrong measured a 23.6x-baseline seam on the
    first test render.
    """
    if is_video:
        # Clips keep their own motion; just fit them to the output frame.
        return (f"[{idx}:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase:"
                f"flags=lanczos,crop={out_w}:{out_h},setsar=1,fps={fps},"
                f"format=yuv420p[v{idx}];")

    out_ar = out_w / out_h

    # --- ZOOM-IN: a slow push into the picture, so it reads as moving INTO the scene
    # rather than sliding across it.
    #
    # This is the motion that juddered on video 13, and the fix is supersampling.
    # zoompan picks its crop window on integer pixels, so if the source is barely
    # larger than the output the picture sits still for several frames and then jumps
    # a whole pixel. Feeding it a source ~1.2x larger than the widest crop it will ever
    # take makes every step land sub-pixel after the downscale. Measured on a real
    # scene: coefficient of variation 0.295 with zero stalled frames, where anything
    # above ~0.35 reads as visible judder.
    #
    # The zoom is a function of ABSOLUTE scene time (on/fps + seg_start), not of
    # segment time, for the same reason the pan is: scene 1 is split across the head
    # and tail segments and both must sample the same curve or the cycle will not close.
    if motion == "zoom-in":
        work_w = int(round(out_w * zoom * 1.2 / 2) * 2)
        work_h = int(round(out_h * zoom * 1.2 / 2) * 2)
        span = max(pan_span, 0.001)
        z_expr = (f"min(1+{zoom - 1.0:.4f}*((on/{fps})+{seg_start:.3f})/{span:.3f},"
                  f"{zoom:.4f})")
        sharp = f",unsharp=5:5:{sharpen:.2f}:5:5:0.0" if sharpen > 0 else ""
        return (f"[{idx}:v]scale={work_w}:{work_h}:flags=lanczos,"
                f"zoompan=z='{z_expr}':d=1"
                f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":s={out_w}x{out_h}:fps={fps}{sharp},"
                f"setsar=1,format=yuv420p[v{idx}];")

    # --- Working size: the source must be at least pan_margin larger than the
    # output in both axes, or there is no room to travel. Only upscale when the
    # source is too small; never downscale first (that would throw away detail
    # we could have panned within).
    need_w, need_h = out_w * pan_margin, out_h * pan_margin
    if src_w >= need_w and src_h >= need_h:
        work_w, work_h = src_w, src_h
        scale_stage = ""
    else:
        factor = max(need_w / src_w, need_h / src_h)
        work_w = int(round(src_w * factor / 2) * 2)
        work_h = int(round(src_h * factor / 2) * 2)
        scale_stage = f"scale={work_w}:{work_h}:flags=lanczos,"

    # --- Crop window: largest rect of the output aspect ratio that fits inside
    # the working image, shrunk by pan_margin to leave travel room.
    if work_w / work_h >= out_ar:
        win_h = work_h / pan_margin
        win_w = win_h * out_ar
    else:
        win_w = work_w / pan_margin
        win_h = win_w / out_ar
    win_w = int(win_w // 2 * 2)
    win_h = int(win_h // 2 * 2)

    room_x = max(0, work_w - win_w)
    room_y = max(0, work_h - win_h)

    fx0, fy0, fx1, fy1 = direction
    x0, y0 = fx0 * room_x, fy0 * room_y
    x1, y1 = fx1 * room_x, fy1 * room_y

    # The pan is defined over the scene's FULL length; a segment starting partway
    # through samples the same line, so both halves of scene 1 stay continuous.
    span = max(pan_span, 0.001)
    x_expr = f"{x0:.3f}+({x1:.3f}-{x0:.3f})*(t+{seg_start:.3f})/{span:.3f}"
    y_expr = f"{y0:.3f}+({y1:.3f}-{y0:.3f})*(t+{seg_start:.3f})/{span:.3f}"

    # Light unsharp AFTER the final downscale/upscale. An image generated below the
    # output size (e.g. ChatGPT app images at 1672x941, 2.4x under 4K) comes out clean
    # but soft; a small amount of sharpening restores apparent detail without the
    # halos a heavier setting would put around every star. Only applied when asked —
    # a source that is already larger than the output does not need it.
    sharp_stage = f",unsharp=5:5:{sharpen:.2f}:5:5:0.0" if sharpen > 0 else ""

    return (f"[{idx}:v]{scale_stage}"
            f"crop={win_w}:{win_h}:x='{x_expr}':y='{y_expr}',"
            f"scale={out_w}:{out_h}:flags=lanczos{sharp_stage},setsar=1,fps={fps},"
            f"format=yuv420p[v{idx}];")


def build_cycle(scenes: list, cycle_path: Path, out_w: int, out_h: int,
                scene_len: float, fade: float, crf: int, fps: int,
                pan_margin: float, sharpen: float = 0.0,
                motion: str = "zoom-in", zoom: float = 1.10) -> Path:
    """
    Render the seamless cycle: s1_tail, s2..sN, s1_head chained with crossfades.
    Returns the cycle file; its duration is N*scene_len - N*fade.
    """
    n = len(scenes)
    if n < 2:
        raise ValueError("Need at least 2 scenes for a slideshow.")
    if fade >= scene_len / 2:
        raise ValueError(f"--fade {fade} is too long for --scene-len {scene_len}.")

    # Segment plan: (source, own_length, pan_start_offset)
    plan = [(scenes[0], scene_len - fade, fade)]           # s1_tail
    plan += [(s, scene_len, 0.0) for s in scenes[1:]]      # s2..sN
    plan += [(scenes[0], fade, 0.0)]                       # s1_head

    cmd = ["ffmpeg", "-y"]
    filters = []
    small_sources = []

    for i, (src, seg_len, seg_start) in enumerate(plan):
        is_video = src.suffix.lower() in VIDEO_EXTS
        if is_video:
            # Scene 1 is split across the cycle (s1_tail at the start, s1_head at the end),
            # so the tail must START seg_start seconds into the clip. Without this -ss the
            # clip restarts from 0:00 in BOTH halves and the picture visibly jumps back to
            # the opening frame partway through the first scene — reported on video 34.
            cmd += ["-ss", f"{seg_start:.4f}"] if seg_start > 0 else []
            cmd += ["-stream_loop", "-1", "-t", f"{seg_len:.4f}", "-i", str(src)]
        else:
            cmd += ["-loop", "1", "-t", f"{seg_len:.4f}", "-i", str(src)]

        sw, sh = get_video_dimensions(src)
        if not is_video and (sw < out_w or sh < out_h):
            small_sources.append((src.name, sw, sh))

        # Scene 1 appears twice and must pan along one continuous line, so both
        # of its segments share direction slot 0.
        if motion == "up":
            direction = (0.5, 1.0, 0.5, 0.0)          # bottom -> top, every scene
        else:
            direction = PAN_DIRECTIONS[0] if (i == 0 or i == len(plan) - 1) \
                else PAN_DIRECTIONS[i % len(PAN_DIRECTIONS)]

        # 'mixed' alternates: even scenes push in, odd scenes rise. Scene 1's two
        # segments (first and last in the plan) must use the SAME motion or the cycle
        # will not close.
        scene_motion = motion
        if motion == "mixed":
            k = 0 if (i == 0 or i == len(plan) - 1) else i
            scene_motion = "zoom-in" if k % 2 == 0 else "up"
            if scene_motion == "up":
                direction = (0.5, 1.0, 0.5, 0.0)

        # Sharpen only the scenes that had to be upscaled to reach the output size.
        needs_sharpen = (not is_video) and (sw < out_w or sh < out_h)
        filters.append(build_scene_filter(i, sw, sh, out_w, out_h, seg_len,
                                          seg_start, scene_len, pan_margin,
                                          direction, is_video, fps,
                                          sharpen=sharpen if needs_sharpen else 0.0,
                                          motion=scene_motion, zoom=zoom))

    if small_sources:
        print(f"  WARNING: {len(small_sources)} source(s) smaller than {out_w}x{out_h} "
              f"— these are upscaled, so their detail is not real and their drift "
              f"is less smooth:")
        for name, w, h in small_sources[:6]:
            print(f"    {name}  {w}x{h}")

    # Crossfade chain. Each xfade's offset is where the transition STARTS in the
    # accumulating output: previous total minus this fade.
    prev = "v0"
    acc = plan[0][1]
    for i in range(1, len(plan)):
        offset = acc - fade
        label = f"x{i}" if i < len(plan) - 1 else "out"
        filters.append(f"[{prev}][v{i}]xfade=transition=fade:"
                       f"duration={fade:.4f}:offset={offset:.4f}[{label}];")
        acc += plan[i][1] - fade
        prev = label

    filter_complex = "".join(filters).rstrip(";")

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), "-an",
        str(cycle_path),
    ]

    expected = n * scene_len - n * fade
    if sharpen > 0:
        print(f"  Sharpen: {sharpen:.2f} on upscaled scenes")
    print(f"  Cycle: {n} scenes x {scene_len:.0f}s, {fade:.1f}s dissolves "
          f"→ {format_duration(int(expected))} per cycle")
    print(f"  Encoding at {out_w}x{out_h} CRF {crf} — this is the slow part...")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Cycle render failed:\n{result.stderr[-1500:]}")

    actual = get_duration(cycle_path)
    print(f"  Cycle done — {format_duration(int(actual))}, "
          f"{cycle_path.stat().st_size / 1024 / 1024:.0f} MB")
    if abs(actual - expected) > 2:
        print(f"  WARNING: cycle is {actual:.1f}s, expected {expected:.1f}s")
    return cycle_path


def collect_scenes(patterns: list, shuffle_seed: int) -> list:
    """Expand globs/dirs into an ordered scene list."""
    found = []
    for pat in patterns:
        p = Path(pat)
        if p.is_dir():
            for f in sorted(p.iterdir()):
                if f.suffix.lower() in IMAGE_EXTS | VIDEO_EXTS:
                    found.append(f)
        else:
            for m in sorted(glob.glob(pat)):
                f = Path(m)
                if f.suffix.lower() in IMAGE_EXTS | VIDEO_EXTS:
                    found.append(f)
    # De-duplicate, preserving order
    seen, scenes = set(), []
    for f in found:
        if f.resolve() not in seen:
            seen.add(f.resolve())
            scenes.append(f)
    if shuffle_seed >= 0:
        random.Random(shuffle_seed).shuffle(scenes)
    return scenes


def main():
    ap = argparse.ArgumentParser(description="Assemble a multi-scene ambient video.")
    ap.add_argument("--folder", default="",
                    help="One folder holding your scenes (images and/or clips, used in "
                         "file-name order) and ONE music file. Easiest way to start.")
    ap.add_argument("--scenes", nargs="+",
                    help="Directories and/or globs of images and clips, in order")
    ap.add_argument("--audio")
    # 3600 since 2026-09-20: both competitors (VIATMOS, Obsiverse) sit at 1-2 h, most
    # around 60-75 min, and almost never on a round number. Use with --random-length.
    ap.add_argument("--duration", type=int, default=3600, help="Target seconds")
    ap.add_argument("--scene-len", type=float, default=None,
                    help="Seconds per scene. Default: 180 for stills; with clips, the "
                         "shortest clip's length, so a clip never loops inside its scene")
    ap.add_argument("--fade", type=float, default=2.0, help="Dissolve length")
    ap.add_argument("--target-height", type=int, default=2160,
                    help="Output height (default 2160 — 4K is the standard)")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--motion", choices=["zoom-in", "up", "pan", "mixed"],
                    default="zoom-in",
                    help="Scene motion. 'zoom-in' pushes slowly into the picture, "
                         "'up' drifts bottom-to-top, 'pan' uses varied directions, "
                         "'mixed' alternates zoom-in and up.")
    ap.add_argument("--zoom", type=float, default=1.10,
                    help="How far zoom-in travels over a scene (1.10 = 10%%).")
    ap.add_argument("--sharpen", type=float, default=0.5,
                    help="Unsharp amount applied to scenes that had to be upscaled "
                         "(0 = off). 0.5 is a light lift that suits generated stills "
                         "below 4K; above ~1.0 stars start to halo.")
    ap.add_argument("--pan-margin", type=float, default=1.12,
                    help="How much larger the crop source is than the window; "
                         "1.12 = 12%% of travel room. Higher = more movement.")
    ap.add_argument("--random-length", action="store_true",
                    help="Add a random 0-7 min to --duration (standing rule 2026-09-08). "
                         "Only ever adds, so a '3 Hours' title stays true.")
    ap.add_argument("--random-extra-max", type=int, default=420)
    ap.add_argument("--audio-crossfade", type=float, default=15.0)
    ap.add_argument("--shuffle-seed", type=int, default=-1,
                    help="Shuffle scene order with this seed (-1 = keep file order)")
    ap.add_argument("--preview", type=float, default=0,
                    help="Render only this many seconds as a sample and stop")
    ap.add_argument("--output", default=None)
    ap.add_argument("--title", default="")
    args = ap.parse_args()

    if args.folder:
        folder = Path(args.folder)
        scenes_arg, audio_arg = resolve_folder(folder) if not args.audio else ([str(folder)], args.audio)
        args.scenes = args.scenes or scenes_arg
        args.audio = audio_arg
        args.title = args.title or folder.name
    if not args.scenes or not args.audio:
        sys.exit("Pass --folder DIR (scenes + one music file inside), or --scenes and --audio.")

    if not check_ffmpeg() or not check_ffprobe():
        sys.exit("ffmpeg/ffprobe not found. Install it: macOS `brew install ffmpeg`, "
                 "Ubuntu `sudo apt install ffmpeg`, Windows `winget install ffmpeg`.")

    if args.random_length:
        extra = random.randint(0, max(0, args.random_extra_max))
        args.duration += extra
        print(f"Random length: +{extra}s → {format_duration(args.duration)}")

    scenes = collect_scenes(args.scenes, args.shuffle_seed)
    if len(scenes) < 2:
        sys.exit(f"Found {len(scenes)} scene(s); need at least 2.")

    audio_path = Path(args.audio)
    if not audio_path.exists():
        sys.exit(f"Audio not found: {audio_path}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    slug = args.title or "slideshow"
    output_path = Path(args.output) if args.output else OUTPUT_DIR / f"final_{slug}.mp4"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Output geometry from the first scene's aspect, snapped to 16:9.
    out_h = args.target_height
    out_w = int(round(out_h * 16 / 9 / 2) * 2)

    scene_len = args.scene_len
    if scene_len is None:
        clip_lens = [get_duration(s) for s in scenes if s.suffix.lower() in VIDEO_EXTS]
        scene_len = 180.0
        if clip_lens:
            # A 5-s clip stretched over a 180-s scene would visibly restart 36 times.
            scene_len = max(args.fade * 2 + 1, min(clip_lens))
            print(f"Clips found: scene length set to {scene_len:.1f}s (shortest clip). "
                  f"Slow clips down first, or pass --scene-len, for longer scenes.")
    if args.preview:
        # Preview: a few scenes at a short length so the shape is visible fast.
        scene_len = max(args.fade * 3, args.preview / max(3, min(len(scenes), 4)))
        scenes = scenes[:min(4, len(scenes))]

    print(f"\n{'='*62}")
    print("Multi-Scene Assembly")
    print(f"{'='*62}")
    print(f"Scenes : {len(scenes)}")
    for s in scenes[:20]:
        w, h = get_video_dimensions(s)
        print(f"         {s.name}  {w}x{h}")
    if len(scenes) > 20:
        print(f"         ... and {len(scenes) - 20} more")
    print(f"Audio  : {audio_path.name}")
    print(f"Output : {output_path}  ({out_w}x{out_h}, CRF {args.crf})")
    print(f"{'='*62}\n")

    cycle = OUTPUT_DIR / f"_tmp_cycle_{slug}.mp4"
    print("Step 1/4: Rendering seamless scene cycle...")
    build_cycle(scenes, cycle, out_w, out_h, scene_len, args.fade,
                args.crf, args.fps, args.pan_margin, sharpen=args.sharpen,
                motion=args.motion, zoom=args.zoom)

    if args.preview:
        preview_out = output_path.with_name(output_path.stem + "_preview.mp4")
        cycle.replace(preview_out)
        print(f"\n✓ Preview ready: {preview_out}")
        print("  Check the drift and the dissolves, then re-run without --preview.")
        return

    # --- Loop the cycle to target duration (stream copy) ---
    print("Step 2/4: Looping cycle to target duration (concat)...")
    cycle_len = get_duration(cycle)
    repeats = math.ceil(args.duration / cycle_len) + 1
    playlist = OUTPUT_DIR / f"_playlist_{slug}.txt"
    playlist.write_text("".join(f"file '{cycle.resolve()}'\n" for _ in range(repeats)))
    looped = OUTPUT_DIR / f"_tmp_video_{slug}.mp4"
    r = subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(playlist), "-t", str(args.duration),
                        "-c:v", "copy", "-an", str(looped)],
                       capture_output=True, text=True)
    playlist.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f"Loop failed:\n{r.stderr[-500:]}")
    print(f"  Done — {looped.stat().st_size / 1024 / 1024:.0f} MB "
          f"({repeats} cycles)")

    # --- Audio (identical treatment to the single-clip pipeline) ---
    print("Step 3/4: Looping audio (seamless crossfade loop)...")
    unit = OUTPUT_DIR / f"_tmp_audioloop_{slug}.wav"
    make_seamless_audio_loop(audio_path, unit, crossfade=args.audio_crossfade)
    looped_audio = OUTPUT_DIR / f"_tmp_audio_{slug}.m4a"
    r = subprocess.run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(unit),
                        "-t", str(args.duration), "-af", "afade=t=in:st=0:d=3",
                        "-c:a", "aac", "-b:a", "192k", "-vn", str(looped_audio)],
                       capture_output=True, text=True)
    unit.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f"Audio loop failed:\n{r.stderr[-500:]}")
    print(f"  Done — {looped_audio.stat().st_size / 1024 / 1024:.0f} MB")

    print("Step 4/4: Merging...")
    r = subprocess.run(["ffmpeg", "-y", "-i", str(looped), "-i", str(looped_audio),
                        "-c:v", "copy", "-c:a", "copy", "-shortest", str(output_path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Merge failed:\n{r.stderr[-500:]}")

    cycle.unlink(missing_ok=True)
    looped.unlink(missing_ok=True)
    looped_audio.unlink(missing_ok=True)

    size_mb = output_path.stat().st_size / 1024 / 1024
    actual = get_duration(output_path)
    print(f"\nVerification: {format_duration(int(actual))} "
          f"(target: {format_duration(args.duration)})")
    print(f"\n✓ Final video ready: {output_path}")
    print(f"  Size: {size_mb:.0f} MB ({size_mb / 1024:.1f} GB)")

    try:
        log_to_history(scenes[0], audio_path, args.title or "slideshow",
                       int(actual), output_path)
    except Exception as e:
        print(f"  (history log skipped: {e})")


if __name__ == "__main__":
    main()
