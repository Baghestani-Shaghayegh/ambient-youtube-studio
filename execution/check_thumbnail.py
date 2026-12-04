"""
check_thumbnail.py — refuse thumbnails that break the channel's thumbnail rule.

    python execution/check_thumbnail.py .tmp/thumbs/thumb_33.jpg
    python execution/check_thumbnail.py .tmp/thumbs/*.jpg        # check several

Exit code 0 = passes, 1 = breaks the rule. Run it before every thumbnail upload.

THE RULE (directives/make_video.md, step 5)
Thumbnails should show a PLACE — a valley, ruins, a shore, a city, cliffs, a planet seen
from the ground — with a foreground, a horizon and light. When we measured ours against
two fast-growing competitors, ours were 0.13 brightness with 56% near-black pixels while
theirs were 0.27-0.36 with 7-10%, and our median video got 114 views against their 2,900
and 101,000. (Plain star fields are not always bad: one huge 10-hour sleep video is a
near-black star field. Settle doubts with YouTube Studio's "Test & compare".)

WHAT THIS SCRIPT CAN AND CANNOT DO
It measures light and flatness, which is most of what went wrong. It cannot tell whether
the picture is a place; a human (or Claude, looking at it) still has to judge that, and
should describe the scene when proposing it.

  * brightness       mean luminance, target 0.25-0.35, hard floor 0.20
  * near-black       share of pixels below 0.08, must be under 25% (theirs: 7-10%)
  * structure        how different the tiles of the image are from each other. A star
                     field looks the same everywhere; a landscape has a bright sky and a
                     dark foreground. Low structure = texture, not a place.
  * size             YouTube stores 1280x720. Bigger is pointless, smaller is soft.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

TARGET_BRIGHT = (0.25, 0.35)
MIN_BRIGHT = 0.20
MAX_NEAR_BLACK = 0.25
MIN_STRUCTURE = 0.055


def pixels(path: Path, w: int = 640, h: int = 360) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    if len(raw) != w * h * 3:
        sys.exit(f"Could not read {path}")
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float64) / 255


def size_of(path: Path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return tuple(int(x) for x in out.split(",")[:2]) if out else (0, 0)


def check(path: Path) -> list:
    a = pixels(path)
    g = a.mean(2)
    bright = g.mean()
    near_black = (g < 0.08).mean()
    # structure: spread of tile brightness. A place has light sky + dark ground; a star
    # field is the same everywhere.
    tiles = g.reshape(6, 60, 8, 80).mean(axis=(1, 3))
    structure = tiles.std()
    w, h = size_of(path)

    fails, notes = [], []
    if bright < MIN_BRIGHT:
        fails.append(f"too dark: brightness {bright:.2f}, needs {MIN_BRIGHT:.2f}+ "
                     f"(aim {TARGET_BRIGHT[0]}-{TARGET_BRIGHT[1]})")
    elif not TARGET_BRIGHT[0] <= bright <= TARGET_BRIGHT[1]:
        notes.append(f"brightness {bright:.2f} is outside the usual {TARGET_BRIGHT[0]}-{TARGET_BRIGHT[1]}")
    if near_black > MAX_NEAR_BLACK:
        fails.append(f"{near_black * 100:.0f}% of the image is nearly black, limit {MAX_NEAR_BLACK * 100:.0f}% "
                     f"— it will vanish in the feed")
    if structure < MIN_STRUCTURE:
        fails.append(f"flat texture (structure {structure:.3f} < {MIN_STRUCTURE}) — looks like a star field "
                     f"or gas cloud, not a place. Needs a foreground and a horizon.")
    if (w, h) != (1280, 720):
        notes.append(f"{w}x{h}: YouTube stores 1280x720, so use exactly that")

    print(f"\n{path.name}")
    print(f"  brightness {bright:.2f}   near-black {near_black * 100:.0f}%   "
          f"structure {structure:.3f}   {w}x{h}")
    for n in notes:
        print(f"  note: {n}")
    for f in fails:
        print(f"  FAIL: {f}")
    if not fails:
        print("  PASSES the light/flatness checks — now confirm by eye that it shows a PLACE "
              "(foreground, horizon, scale), not just sky.")
    return fails


def main():
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        sys.exit(__doc__)
    bad = 0
    for p in paths:
        if not p.exists():
            sys.exit(f"Not found: {p}")
        if check(p):
            bad += 1
    print(f"\n{len(paths) - bad}/{len(paths)} pass. Rule: directives/make_video.md")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
