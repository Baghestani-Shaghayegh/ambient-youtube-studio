"""
add_4k_badge.py — stamp the gold 4K ULTRA HD badge on a thumbnail, top right.

    python execution/add_4k_badge.py .tmp/thumbs/thumb_33.jpg              # in place
    python execution/add_4k_badge.py thumb_33.jpg --output thumb_33_4k.jpg
    python execution/add_4k_badge.py thumb_33.jpg --width 200              # bigger

The badge is assets/badge_4k.png. Put your own design there; if it is missing, a simple
gold "4K ULTRA HD" badge is drawn the first time and saved there.

TOP RIGHT, always. YouTube draws its own duration label over the bottom-right corner, so a
badge there would be half covered. Neither competitor uses a badge at all — theirs say 4K in
the title only — so this is the channel's own choice.

ONLY ON VIDEOS THAT REALLY ARE 2160p. A badge on a 1080p video is a lie to the viewer.

The output stays 1280x720, the size YouTube stores, and under the 2 MB upload limit.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
BADGE = ROOT / "assets" / "badge_4k.png"


def draw_default_badge() -> None:
    """A plain gold rounded badge, used until you add your own assets/badge_4k.png."""
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, str(Path(__file__).parent))
    from channel_config import serif_font
    W, H = 600, 300
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((6, 6, W - 6, H - 6), radius=40, fill=(18, 14, 8, 215),
                        outline=(222, 184, 96, 255), width=10)
    big, small = ImageFont.truetype(serif_font(), 150), ImageFont.truetype(serif_font(), 52)
    for text, font, y in (("4K", big, 28), ("ULTRA HD", small, 200)):
        w = d.textlength(text, font=font)
        d.text(((W - w) / 2, y), text, font=font, fill=(236, 200, 112, 255))
    BADGE.parent.mkdir(exist_ok=True)
    img.save(BADGE)
    print(f"  (drew a default badge at {BADGE}; replace it with your own design any time)")


def stamp(image: Path, out: Path, width: int, margin: int) -> Path:
    if not BADGE.exists():
        draw_default_badge()
    tmp = out.with_name(out.stem + "__tmp.jpg")
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(image), "-i", str(BADGE),
         "-filter_complex",
         f"[0]scale=1280:720[bg];[1]scale={width}:-1[b];[bg][b]overlay=W-w-{margin}:{margin}",
         "-q:v", "2", str(tmp)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Could not stamp the badge:\n{r.stderr[-500:]}")
    tmp.replace(out)
    kb = out.stat().st_size / 1024
    print(f"  {out}  ({kb:.0f} KB)" + ("   WARNING: over YouTube's 2 MB limit" if kb > 2048 else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description="Add the 4K badge to a thumbnail (top right)")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--output", default="", help="only with a single image; default: in place")
    ap.add_argument("--width", type=int, default=150, help="badge width in px (thumb is 1280 wide)")
    ap.add_argument("--margin", type=int, default=34)
    args = ap.parse_args()
    if args.output and len(args.images) > 1:
        sys.exit("--output works with one image at a time")
    for p in args.images:
        src = Path(p)
        if not src.exists():
            sys.exit(f"Not found: {src}")
        stamp(src, Path(args.output) if args.output else src, args.width, args.margin)


if __name__ == "__main__":
    main()
