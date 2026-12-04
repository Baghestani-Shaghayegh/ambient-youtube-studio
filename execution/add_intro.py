"""
add_intro.py — fade the channel name in over the opening of a finished video.

    python execution/add_intro.py --video .tmp/final/final_33.mp4
    python execution/add_intro.py --video x.mp4 --output y.mp4 --hold 10 --preview

Style: a serif font with wide letter spacing, bottom left, the channel name (in capitals)
over a tagline ("AMBIENT · DEEP SPACE · SLEEP"), with a soft dark gradient behind so the
text reads over a bright scene. Name, tagline and font come from channel/channel.yaml
(channel.intro_name, channel.intro_tagline, fonts.serif). It fades in, holds, and fades out — like Obsiverse and
VIATMOS, who both brand the opening of every video.

WHY IT DOESN'T RE-ENCODE THE WHOLE FILM
A three-hour 4K master takes an hour to encode. The intro only touches the first ~20 s, so
this cuts the file at a keyframe, re-encodes just that opening with the overlay, and
stream-copies the rest. A three-hour video is done in about a minute, and every frame
after the intro is bit-identical to the master.

The segment is re-encoded at the same CRF as the master (--crf), so the seam is invisible.
ffmpeg's drawtext filter is not in every build, so the text is drawn with Pillow instead.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from channel_config import cfg, channel_name, serif_font

FONT = serif_font()
NAME = (cfg("channel.intro_name", "") or channel_name()).upper()
TAGLINE = cfg("channel.intro_tagline", "")


def run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{what} failed:\n{r.stderr[-700:]}")
    return r


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,r_frame_rate", "-show_entries", "format=duration",
               "-of", "json", str(path)], "ffprobe").stdout
    d = json.loads(out)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"w": s["width"], "h": s["height"], "fps": float(num) / float(den),
            "dur": float(d["format"]["duration"])}


def make_overlay(w: int, h: int, out: Path) -> Path:
    """Transparent PNG: the wordmark plus a soft corner gradient, at video resolution."""
    scale = h / 1080
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:h, 0:w]
    grad = np.clip(1.6 - ((xx / (w * 0.62)) ** 2 + ((h - yy) / (h * 0.55)) ** 2), 0, 1) * 0.55
    veil = np.dstack([np.zeros((h, w, 3), np.float32), grad])
    lay = Image.alpha_composite(lay, Image.fromarray((veil * 255).astype(np.uint8)))

    text = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(text)
    f1 = ImageFont.truetype(FONT, int(80 * scale))
    f2 = ImageFont.truetype(FONT, int(29 * scale))

    def track(xy, s, font, spacing, alpha):
        x, y = xy
        for ch in s:
            d.text((x, y), ch, font=font, fill=(255, 255, 255, alpha))
            x += d.textlength(ch, font=font) + spacing

    x0, y0 = int(110 * scale), h - int(250 * scale)
    track((x0, y0), NAME, f1, 17 * scale, 245)
    track((x0 + 4 * scale, y0 + int(120 * scale)), TAGLINE, f2, 8 * scale, 225)
    glow = text.filter(ImageFilter.GaussianBlur(18 * scale))
    Image.alpha_composite(lay, Image.alpha_composite(glow, text)).save(out)
    return out


def keyframe_at_or_after(path: Path, t: float) -> float:
    """
    First keyframe at or after t. The cut MUST land exactly on a keyframe: the tail is
    stream-copied with -ss, and ffmpeg can only start a copy at a keyframe, so a cut
    between them silently rewinds to the previous one and replays those seconds.

    That is exactly what happened on video 34 (2026-09-30): cut at 18.0s with keyframes
    at 0 / 10.4 / 20.8 replayed 7.6 s right after the intro text faded — the file came out
    7.7 s longer than its source, which is the tell.
    """
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
               "-show_entries", "frame=pts_time", "-read_intervals", f"%{t + 60}",
               "-of", "csv=p=0", str(path)], "keyframe scan").stdout
    times = sorted(float(x) for x in out.replace(",", " ").split() if x)
    after = [x for x in times if x >= t - 0.001]
    if not after:
        sys.exit(f"No keyframe found at or after {t:.1f}s — cannot cut cleanly.")
    return after[0]


def main():
    ap = argparse.ArgumentParser(description="Add the channel-name intro to a finished video")
    ap.add_argument("--video", required=True)
    ap.add_argument("--output", default="", help="default: <name>_intro.mp4")
    ap.add_argument("--start", type=float, default=3.0, help="seconds before the text appears")
    ap.add_argument("--fade", type=float, default=1.5)
    ap.add_argument("--hold", type=float, default=10.0, help="seconds fully visible")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preview", action="store_true", help="only render the intro segment")
    args = ap.parse_args()

    src = Path(args.video)
    if not src.exists():
        sys.exit(f"Not found: {src}")
    info = probe(src)
    out = Path(args.output) if args.output else src.with_name(src.stem + "_intro.mp4")
    work = src.parent / f"_intro_{src.stem}"
    ends = args.start + args.fade + args.hold + args.fade          # text gone by here
    cut = keyframe_at_or_after(src, ends + 2.0)
    if cut >= info["dur"]:
        cut = info["dur"]

    print(f"{src.name}: {info['w']}x{info['h']} {info['fps']:.0f}fps {info['dur'] / 60:.1f} min")
    print(f"  text {args.start:.0f}s → fade {args.fade}s → hold {args.hold:.0f}s → fade out")
    print(f"  re-encoding the first {cut:.1f}s, copying the remaining {(info['dur'] - cut) / 60:.1f} min")

    png = make_overlay(info["w"], info["h"], work.with_suffix(".png"))
    # The still is looped for the length of the segment and its ALPHA is faded up and down
    # (fade=...:alpha=1). Doing it with an if() expression instead needs commas, which the
    # filtergraph parser reads as filter separators.
    fade_out_at = args.start + args.fade + args.hold
    head = work.with_name(work.name + "_head.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-t", f"{cut:.6f}", "-i", str(src),
         "-loop", "1", "-t", f"{cut:.6f}", "-i", str(png),
         "-filter_complex",
         f"[1:v]format=rgba,fade=t=in:st={args.start}:d={args.fade}:alpha=1,"
         f"fade=t=out:st={fade_out_at}:d={args.fade}:alpha=1[ov];"
         f"[0:v][ov]overlay=0:0:format=auto[v]",
         "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium",
         "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-c:a", "copy",
         "-video_track_timescale", "90000", str(head)], "Rendering the intro segment")

    if args.preview:
        head.replace(out)
        png.unlink(missing_ok=True)
        print(f"\n✓ Preview (intro only): {out}")
        return

    tail = work.with_name(work.name + "_tail.mp4")
    # Seek a hair PAST the keyframe: -ss snaps BACK to the nearest keyframe at or before
    # the given time, so "20.833" for a keyframe at 20.833333 rewinds a whole GOP and
    # replays ~10 s. Printing 3 decimals cost exactly that on video 34.
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{cut + 0.002:.6f}", "-i", str(src),
         "-c", "copy", "-avoid_negative_ts", "make_zero",
         "-video_track_timescale", "90000", str(tail)], "Splitting the rest")
    lst = work.with_name(work.name + "_list.txt")
    lst.write_text(f"file '{head.resolve()}'\nfile '{tail.resolve()}'\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", "-movflags", "+faststart", str(out)], "Joining")

    for f in (head, tail, lst, png):
        f.unlink(missing_ok=True)
    new = probe(out)
    drift = new["dur"] - info["dur"]
    print(f"\n✓ {out}  —  {new['dur'] / 60:.1f} min, {out.stat().st_size / 1024 ** 3:.1f} GB")

    # HARD CHECK, do not soften this. If the cut misses the keyframe, ffmpeg rewinds the
    # stream-copied tail to the previous one and those seconds play TWICE, right after the
    # intro text fades. It is invisible in a spot check and the only reliable tell is that
    # the file is longer than its source — video 34 shipped +10.6 s (one whole GOP) and had
    # to be re-rendered and re-uploaded twice. A warning was not enough; this now fails.
    if abs(drift) > 1.5:
        out.unlink(missing_ok=True)
        sys.exit(f"  FAILED: output was {drift:+.1f}s vs the source, so the join repeated or\n"
                 f"  dropped footage. The cut must land exactly on a keyframe. Output deleted —\n"
                 f"  nothing half-broken gets uploaded by accident.")
    print(f"  length matches the source ({drift:+.2f}s) — join is clean")


if __name__ == "__main__":
    main()
