"""
build_stream.py

Build the assets for a long YouTube LIVE stream that tours many of your visuals
back to back, without rendering (or storing) hours of 4K video.

Why this shape (learned building our first 8-hour stream):

* A plain 8-hour 4K file at stream bitrate is ~65-70 GB. Too much disk, and a full
  4K zoompan render of stills took ~9 hours for 21 minutes on a laptop.
* Instead every clip is ONE seamless loop unit (5-6 s) encoded with live-stream
  settings, and the stream plays it N times via the concat demuxer with -c copy. The
  stills reuse zoom segments already rendered inside a finished video. Total disk is a
  few GB; streaming costs almost no CPU because nothing is re-encoded live.
* Live ingest needs a keyframe at least every 4 s (YouTube recommends 2 s). Our finished
  masters have one every ~10 s, so every asset here is re-encoded with -g 48 at 24 fps.
* Every asset must share IDENTICAL encoder settings, resolution and timebase, or
  `-c copy` across the concat breaks. Everything is forced to 3840x2160, 24 fps, the
  same x264 profile/level/GOP, and the same track timescale.
* Visuals change with a 1 s fade through black. A dissolve would need bridge renders
  between every pair; a fade keeps each visual an independent file. Every 17 minutes
  between two DIFFERENT scenes it reads as a normal scene change — unlike the 8-second
  dip we tried once, which repeated inside one clip and looked broken.
* Audio rotates with the picture: each visual carries its own music track,
  looped seamlessly, with a 3 s fade at every boundary, so sync is exact.

What goes in the stream is a plan file you write (or ask Claude to write):

  .tmp/stream/stream_plan.json
  {
    "hours": 8,
    "visuals": [
      {"clip": ".tmp/raw/aurora.mp4", "audio": ".tmp/raw/aurora.mp3", "fade": 2.0},
      {"clip": ".tmp/raw/nebula.mp4", "audio": ".tmp/raw/nebula.mp3"},
      {"still_from": ".tmp/final/final_07.mp4", "start": 0, "length": 176,
       "audio": ".tmp/raw/audio_07.mp3"}
    ]
  }

  * "clip": a short loopable clip. "fade" is its loop crossfade in seconds; take it from
    score_loop_seam.py's recommendation (default 1.0). Clips that score POOR there
    (zoom growth, one-way motion) should be left out: they jump every few seconds.
  * "still_from": reuse a slow zoom segment already rendered inside a finished video
    (start/length in seconds), so stills cost no new rendering.
  * Put your strongest visuals first: the first hour is when most people tune in.
  * Only use visuals you have the rights to stream.

Usage:
  python execution/build_stream.py                       # uses .tmp/stream/stream_plan.json
  python execution/build_stream.py --plan my_plan.json   # builds .tmp/stream/, resumable
"""
import argparse, json, math, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from assemble_video import (  # noqa: E402
    preprocess_clip, make_seamless_audio_loop, get_duration,
)

ROOT = Path(__file__).parent.parent
OUT = ROOT / ".tmp" / "stream"
ASSETS = OUT / "assets"

FPS = 24
W, H = 3840, 2160
FADE_V = 1.0               # picture fade through black at each visual boundary
FADE_A = 3.0               # audio fade at each visual boundary

ENC = ["-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level:v", "5.1",
       "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "48", "-keyint_min", "48",
       "-sc_threshold", "0", "-bf", "2", "-b:v", "18M", "-maxrate", "25M",
       "-bufsize", "50M", "-video_track_timescale", "24000", "-an"]
FIT = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])


def path(p):
    q = Path(p).expanduser()
    q = q if q.is_absolute() else ROOT / q
    if not q.exists():
        raise FileNotFoundError(f"not found: {p}")
    return q


def encode(src, dst, vf):
    run(["ffmpeg", "-y", "-i", str(src), "-vf", vf, *ENC, str(dst)])


def build_clip(k, v):
    """Seamless 4K loop unit + fade-in and fade-out variants, all stream-encoded."""
    unit, fin, fout = (ASSETS / f"c{k}_{x}.mp4" for x in ("unit", "in", "out"))
    if not (unit.exists() and fin.exists() and fout.exists()):
        clean = ASSETS / f"_clean_{k}.mp4"
        preprocess_clip(path(v["clip"]), clean, fade_duration=float(v.get("fade", 1.0)),
                        crf=16, target_height=H)
        encode(clean, unit, FIT)
        d = get_duration(unit)
        encode(clean, fin, f"{FIT},fade=t=in:st=0:d={FADE_V}")
        encode(clean, fout, f"{FIT},fade=t=out:st={d - FADE_V:.3f}:d={FADE_V}")
        clean.unlink(missing_ok=True)
    return get_duration(unit)


def build_still(k, v):
    dst = ASSETS / f"s{k}.mp4"
    length = float(v.get("length", 176.0))
    if not dst.exists():
        run(["ffmpeg", "-y", "-ss", str(v.get("start", 0)), "-t", str(length),
             "-i", str(path(v["still_from"])), "-vf",
             f"{FIT},fade=t=in:st=0:d={FADE_V},fade=t=out:st={length - FADE_V}:d={FADE_V}",
             *ENC, str(dst)])
    return get_duration(dst)


def main():
    ap = argparse.ArgumentParser(description="Build the assets for a long live stream")
    ap.add_argument("--plan", default=str(OUT / "stream_plan.json"))
    args = ap.parse_args()
    plan_file = Path(args.plan)
    if not plan_file.exists():
        sys.exit(f"No plan at {plan_file}. See the top of this file for the format.")
    spec = json.loads(plan_file.read_text())
    visuals = spec["visuals"]
    total = float(spec.get("hours", 8)) * 3600

    ASSETS.mkdir(parents=True, exist_ok=True)
    clips = [v for v in visuals if "clip" in v]
    stills = [v for v in visuals if "still_from" in v]
    per_clip = (total - sum(float(v.get("length", 176)) for v in stills)) / max(len(clips), 1)

    plan, lines, t = [], [], 0.0
    for k, v in enumerate(visuals):
        if "still_from" in v:
            d = build_still(k, v)
            lines.append(f"file '{(ASSETS / f's{k}.mp4').resolve()}'")
            plan.append({"visual": v["still_from"], "start": t, "duration": d, "audio": v["audio"]})
            print(f"  {k:3d} still   {d:7.1f}s", flush=True)
        else:
            u = build_clip(k, v)
            reps = max(3, round(per_clip / u))
            lines.append(f"file '{(ASSETS / f'c{k}_in.mp4').resolve()}'")
            lines += [f"file '{(ASSETS / f'c{k}_unit.mp4').resolve()}'"] * (reps - 2)
            lines.append(f"file '{(ASSETS / f'c{k}_out.mp4').resolve()}'")
            d = u * reps
            plan.append({"visual": v["clip"], "start": t, "duration": d,
                         "audio": v["audio"], "unit": u, "reps": reps})
            print(f"  {k:3d} clip    {d:7.1f}s  ({reps} x {u:.2f}s)", flush=True)
        t += d

    (OUT / "stream_list.txt").write_text("\n".join(lines) + "\n")
    print(f"video total: {t:.0f}s ({t / 3600:.2f} h)", flush=True)

    # --- Audio: every visual's own track, looped seamlessly, faded at each boundary.
    units, cmd, filt = {}, ["ffmpeg", "-y"], []
    for i, p in enumerate(plan):
        a = path(p["audio"])
        if str(a) not in units:
            u = OUT / f"_aloop_{len(units)}_{a.stem}.wav"
            if not u.exists():
                make_seamless_audio_loop(a, u, crossfade=15.0)
            units[str(a)] = u
        cmd += ["-stream_loop", "-1", "-i", str(units[str(a)])]
        D = p["duration"]
        filt.append(f"[{i}:a]atrim=0:{D:.4f},asetpts=PTS-STARTPTS,aresample=48000,"
                    f"afade=t=in:st=0:d={FADE_A},afade=t=out:st={D - FADE_A:.4f}:d={FADE_A}[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(len(plan))) + f"concat=n={len(plan)}:v=0:a=1[aout]")
    cmd += ["-filter_complex", ";".join(filt), "-map", "[aout]",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            str(OUT / "stream_audio.m4a")]
    if not (OUT / "stream_audio.m4a").exists():
        run(cmd)
    for u in units.values():
        u.unlink(missing_ok=True)

    json.dump({"total": t, "fps": FPS, "resolution": f"{W}x{H}", "plan": plan},
              open(OUT / "plan.json", "w"), indent=1)
    print(f"audio: {get_duration(OUT / 'stream_audio.m4a'):.0f}s", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
