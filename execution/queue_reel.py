#!/usr/bin/env python3
"""
queue_reel.py — add a Short to the Instagram Reel queue (memory/reel_queue.json).

companion_short.py calls queue_reel() for every Short it schedules when Instagram is
set up (IG_USER_ID in .env), so each YouTube Short also becomes an Instagram Reel.
execution/post_due_reels.py then posts whatever is due; run it once a day (cron, or
by hand).

What it does:
  1. adds a share line ("send this to someone who can't sleep") over the first ~4 s,
     from instagram.share_lines in channel/channel.yaml. Styles A (send) and B (save)
     alternate, half the Reels are Trial Reels, so you can compare what works.
  2. saves the Instagram version under .tmp/final/shorts/ig/ and adds
     {file, post_at, caption} to the queue. post_at = the first free day (one Reel a day
     at instagram.post_hour_utc) at least one day after the Short is live on YouTube,
     so YouTube gets it first.

    python execution/queue_reel.py --video .tmp/final/shorts/x.mp4 --title "feeling title" \
        --after 2026-10-14T13:00:00 [--hours 1] [--dry-run]
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()
from channel_config import cfg, channel_name, serif_font

QUEUE = Path(__file__).parent.parent / "memory" / "reel_queue.json"
POST_HOUR_UTC = int(cfg("instagram.post_hour_utc", 12))
HASHTAGS = cfg("instagram.hashtags", "")

# Why share lines: Instagram's head (Mosseri, Jan 2025) said sends per reach weigh most
# for reaching non-followers, so each Reel asks for a send (A) or a save (B).
SHARE_LINES = cfg("instagram.share_lines", None) or {
    "A": ["send this to someone who can't sleep"],
    "B": ["save this for tonight"],
}


def pick_share(queue: list) -> tuple:
    """Alternate styles A/B and trial/normal; least-recently-used line within the style."""
    tagged = [e for e in queue if e.get("share_style")]
    n = len(tagged)
    # 2x2 pattern A-trial, B-trial, A-normal, B-normal, ... so style and trial never move
    # together (the first version tied every A to trial, which made the comparison useless).
    style = "A" if n % 2 == 0 else "B"
    trial = (n // 2) % 2 == 0
    used = [e["share_line"] for e in tagged if e["share_style"] == style]
    last = {l: i for i, l in enumerate(used)}          # position of each line's last use
    line = min(SHARE_LINES[style], key=lambda l: last.get(l, -1))   # never used first, then oldest
    # Trial Reels are shown to non-followers first and graduate on their own if they perform;
    # they stay off the profile grid until then, which is why only half are trials.
    return style, line, trial


def add_share_text(video: Path, line: str) -> Path:
    """Soft Didot line in the lower third for the first ~4 s (fade in/out), Instagram only."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    out = video.parent / "ig" / video.name
    out.parent.mkdir(exist_ok=True)
    png = out.with_suffix(".text.png")
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    font = ImageFont.truetype(serif_font(), 64)
    d = ImageDraw.Draw(img)
    tw = d.textlength(line, font=font)
    x, y = (W - tw) / 2, int(H * 0.70)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x, y + 3), line, font=font, fill=(0, 0, 0, 215))
    img = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8)), img)
    ImageDraw.Draw(img).text((x, y), line, font=font, fill=(255, 255, 255, 235))
    img.save(png)
    fade = "fade=t=in:st=0.3:d=0.6:alpha=1,fade=t=out:st=3.6:d=0.8:alpha=1"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-loop", "1", "-t", "5",
                    "-i", str(png), "-filter_complex",
                    f"[1:v]format=rgba,{fade}[t];[0:v][t]overlay=0:0:eof_action=pass[v]",
                    "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "16",
                    "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    png.unlink()
    return out


def caption_for(title: str, hours: int) -> str:
    tpl = cfg("instagram.caption", "{title}\n\nfrom the full {hours}-hour version on YouTube — {channel}\n\n{hashtags}")
    return tpl.format(title=title, hours=hours, channel=channel_name(), hashtags=HASHTAGS).strip()


def next_free_day(queue: list, after: datetime) -> datetime:
    taken = {e["post_at"][:10] for e in queue}
    now = datetime.now(timezone.utc)
    day = max(after + timedelta(days=1), now + timedelta(hours=2))
    slot = day.replace(hour=POST_HOUR_UTC, minute=0, second=0, microsecond=0)
    if slot < day:
        slot += timedelta(days=1)
    while slot.strftime("%Y-%m-%d") in taken:
        slot += timedelta(days=1)
    return slot


def load_queue() -> list:
    return json.loads(QUEUE.read_text()) if QUEUE.exists() else []


def save_queue(queue: list) -> None:
    QUEUE.parent.mkdir(exist_ok=True)
    queue.sort(key=lambda e: e["post_at"])
    QUEUE.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n")


def queue_reel(video: Path, title: str, after: datetime, hours: int = 1,
               dry_run: bool = False) -> dict:
    video = Path(video)
    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)
    queue = load_queue()
    if any(e.get("source") == video.name for e in queue):
        print(f"  • {video.name} is already in the Reel queue — skipping")
        return {}
    slot = next_free_day(queue, after)
    style, line, trial = pick_share(queue)
    entry = {"post_at": slot.strftime("%Y-%m-%dT%H:%M:%SZ"),
             "caption": caption_for(title, hours), "source": video.name,
             "share_style": style, "share_line": line, "trial": trial}
    print(f"  Reel: \"{title}\" -> Instagram {slot:%a %Y-%m-%d %H:%M} UTC"
          f"  [{style}: {line}{' · trial' if trial else ''}]")
    if dry_run:
        return entry
    entry["file"] = str(add_share_text(video, line).resolve())
    queue.append(entry)
    save_queue(queue)
    print(f"  ✓ queued in {QUEUE.relative_to(QUEUE.parent.parent)}")
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--after", required=True, help="when the Short goes live on YouTube (UTC ISO)")
    ap.add_argument("--hours", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    queue_reel(Path(a.video), a.title, datetime.fromisoformat(a.after), a.hours, a.dry_run)


if __name__ == "__main__":
    main()
