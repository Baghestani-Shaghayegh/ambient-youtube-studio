#!/usr/bin/env python3
"""
make_thumbnails.py — pick thumbnail candidates from a finished video or a scenes folder.

    python execution/make_thumbnails.py --video .tmp/final/final_my-video.mp4
    python execution/make_thumbnails.py --folder scenes/my-video          # from the source stills/clips
    python execution/make_thumbnails.py --video x.mp4 --count 5 --minutes 20

Samples frames, scores each with the same light/flatness measures as check_thumbnail.py
(brightness near 0.30, little near-black, enough structure), drops near-duplicates, and
writes the best as 1280x720 JPEGs (quality 2, the size YouTube stores) to
.tmp/thumbs/<name>/cand_N.jpg. Then LOOK at them: the score cannot tell whether a frame
shows a place with a subject, and a blown-out frame can score well. Pick one, then:

    python execution/check_thumbnail.py .tmp/thumbs/<name>/cand_1.jpg
    python execution/add_4k_badge.py .tmp/thumbs/<name>/cand_1.jpg     # only for real 2160p videos

Frames come from the source, never a screenshot, so they are as sharp as possible.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from check_thumbnail import pixels, TARGET_BRIGHT, MAX_NEAR_BLACK, MIN_STRUCTURE  # noqa: E402

ROOT = Path(__file__).parent.parent
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
FIT = "scale=1280:720:force_original_aspect_ratio=increase:flags=lanczos,crop=1280:720"


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


def grab(src: Path, t: float, dst: Path) -> bool:
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if src.suffix.lower() in VIDEO_EXTS:
        cmd += ["-ss", f"{t:.2f}"]
    cmd += ["-i", str(src), "-frames:v", "1", "-vf", FIT, "-q:v", "2", str(dst)]
    return subprocess.run(cmd).returncode == 0 and dst.exists()


def score(path: Path) -> tuple:
    """Higher is better. Returns (score, small grey image for de-duplication)."""
    a = pixels(path, 320, 180)
    g = a.mean(2)
    bright = g.mean()
    near_black = (g < 0.08).mean()
    structure = g.reshape(6, 30, 8, 40).mean(axis=(1, 3)).std()
    target = sum(TARGET_BRIGHT) / 2
    s = (1.0 - abs(bright - target) * 4
         - max(0.0, near_black - MAX_NEAR_BLACK) * 3
         + min(structure, 0.15) * 4
         + a.std(axis=2).mean() * 2)          # some colour beats grey
    if bright > 0.6:
        s -= 2                                 # blown out
    return s, g[::6, ::6]


def main():
    ap = argparse.ArgumentParser(description="Pick thumbnail candidates")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--video", help="finished video")
    src.add_argument("--folder", help="scenes folder (stills and/or clips)")
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--samples", type=int, default=48, help="frames to consider (video)")
    ap.add_argument("--minutes", type=float, default=15,
                    help="only sample the first N minutes (one scene cycle is enough)")
    args = ap.parse_args()

    if args.video:
        video = Path(args.video)
        if not video.exists():
            sys.exit(f"Not found: {video}")
        span = min(duration(video), args.minutes * 60)
        sources = [(video, span * (i + 0.5) / args.samples) for i in range(args.samples)]
        name = video.stem
    else:
        folder = Path(args.folder)
        files = sorted(f for f in folder.iterdir() if f.suffix.lower() in IMAGE_EXTS | VIDEO_EXTS)
        if not files:
            sys.exit(f"No images or clips in {folder}")
        sources = []
        for f in files:
            if f.suffix.lower() in VIDEO_EXTS:
                d = duration(f)
                sources += [(f, d * x) for x in (0.2, 0.5, 0.8)]
            else:
                sources.append((f, 0.0))
        name = folder.name

    out = ROOT / ".tmp" / "thumbs" / name
    out.mkdir(parents=True, exist_ok=True)
    scored = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (src_file, t) in enumerate(sources):
            p = Path(tmp) / f"f{i:03d}.jpg"
            if grab(src_file, t, p):
                s, small = score(p)
                scored.append((s, small, p, src_file, t))
        scored.sort(key=lambda x: x[0], reverse=True)

        picked = []
        for s, small, p, src_file, t in scored:
            if all(np.abs(small - o[1]).mean() > 0.04 for o in picked):   # skip near-duplicates
                picked.append((s, small, p, src_file, t))
            if len(picked) == args.count:
                break
        for n, (s, _, p, src_file, t) in enumerate(picked, 1):
            dst = out / f"cand_{n}.jpg"
            dst.write_bytes(p.read_bytes())
            where = f"{src_file.name} @ {t:.0f}s" if src_file.suffix.lower() in VIDEO_EXTS else src_file.name
            print(f"  {dst.relative_to(ROOT)}   score {s:.2f}   ({where})")
    print(f"\n{len(picked)} candidates. Look at them, then run check_thumbnail.py on your pick.")


if __name__ == "__main__":
    main()
