#!/usr/bin/env python3
"""
companion_short.py

Makes and schedules the companion Short for a long video, with no manual steps.

Why this exists: "every long video gets a Short" was a checklist step, so it kept
getting skipped, and on our channel Shorts were about 28% of all views, so each gap
showed up in the numbers straight away. upload_to_youtube.py now calls this after
every long upload, and --audit catches anything that still slips.

What it does for one long video:
  1. Finds every scene in one cycle of the video, scores each for how it works as a
     Short (bright, a clear subject in the centre 9:16 crop, start ≈ end frame for the
     autoloop), and cuts up to 3 Shorts from the best ones — one per scene, never across
     a scene change. Weak scenes are skipped even if that means fewer Shorts.
  2. Writes metadata in the house style: a lowercase FEELING title from
     channel/short_titles.txt (never the place name or "more of ..."), and
     "Full N hour version on the channel" + link + hashtags as the description.
  3. Schedules it on the next free day from schedule.short_weekdays in
     channel/channel.yaml, never on a day that already has an upload.
  4. If Instagram is set up (IG_USER_ID in .env), queues the same clip as a Reel.

Usage:
  python execution/companion_short.py --video-id VIDEOID --final .tmp/final/final_35.mp4
  python execution/companion_short.py --audit          # list long videos with no Short
  python execution/companion_short.py --audit --fix    # ...and make + schedule them
  add --dry-run to any of these to print the plan without uploading

The Studio-only step is still manual: Short -> Details -> Related video -> pick
the long video (the API has no field for it). The script prints the link.
"""

import os
import re
import sys
import json
import argparse
import subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

BASE_DIR = Path(__file__).parent.parent
TMP = BASE_DIR / ".tmp"
SHORT_SECONDS = 12.0          # 10-13s sweet spot from the 2026-07-20 Shorts research
MIN_SHORT_SECONDS = 8.0       # shortest scene window still worth a Short
from channel_config import cfg, weekdays, config_path
SHORTS_PER_VIDEO = int(cfg("schedule.shorts_per_video", 3))   # one Short per distinct scene, up to this many
SHORT_HOUR_UTC = int(cfg("schedule.short_hour_utc", 13))
SHORT_WEEKDAYS = weekdays("schedule.short_weekdays", ("mon", "tue", "wed", "thu", "fri", "sat", "sun"))
# Older note: 2026-07-17 data had weekday Shorts beating weekend ones (Mon 267 vs Sun 0) on a
# 6-Short sample. With 3 Shorts per video there are not enough weekday slots, so every day is
# used; re-check weekday vs weekend Short views in a month and narrow this if weekends stay flat.
LONG_MIN_SECONDS = 20 * 60    # anything shorter is a Short itself
HASHTAGS = cfg("metadata.short_hashtags", "#ambientmusic #sleepmusic")
TAGS = cfg("metadata.short_tags", None) or ["4k space", "space ambient", "sleep music", "study music", "focus music",
        "deep space", "ambient music", "space music", "relaxing music", "cosmic"]


def parse_iso_duration(iso: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def read_client():
    from your_channel_analytics import get_oauth_creds
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=get_oauth_creds())


def recent_uploads(yt, n: int = 30) -> list:
    """Most recent uploads with snippet/status/contentDetails, newest first."""
    up = yt.channels().list(part="contentDetails", mine=True).execute()
    pid = up["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=pid,
                                    maxResults=min(n, 50)).execute()["items"]
    ids = [i["contentDetails"]["videoId"] for i in items]
    vids = yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids)).execute()["items"]
    for v in vids:
        v["_seconds"] = parse_iso_duration(v["contentDetails"]["duration"])
        v["_when"] = v["status"].get("publishAt") or v["snippet"]["publishedAt"]
    return sorted(vids, key=lambda v: v["_when"], reverse=True)


def count_shorts(video_id: str, uploads: list) -> int:
    """Companion Shorts link to their long video in the description. A private Short with
    no publish date has been pulled (e.g. a bad cut waiting to be deleted) and doesn't count."""
    return sum(1 for v in uploads
               if v["_seconds"] < LONG_MIN_SECONDS and video_id in v["snippet"]["description"]
               and not (v.get("status", {}).get("privacyStatus") == "private"
                        and not v["status"].get("publishAt")))


def has_short(video_id: str, uploads: list) -> bool:
    return count_shorts(video_id, uploads) > 0


def pick_slot(after: datetime, uploads: list) -> datetime:
    """Next Tue-Thu day after `after` (and after now) with no upload already on it."""
    taken = {v["_when"][:10] for v in uploads}
    now = datetime.now(timezone.utc)
    day = after + timedelta(days=1)
    for _ in range(30):
        slot = day.replace(hour=SHORT_HOUR_UTC, minute=0, second=0, microsecond=0)
        if slot.weekday() in SHORT_WEEKDAYS and slot > now + timedelta(hours=1) \
                and slot.strftime("%Y-%m-%d") not in taken:
            return slot
        day += timedelta(days=1)
    raise RuntimeError("no free Tue-Thu slot in the next 30 days")


def _gray_frames(src: Path, extra: list, length: float | None = None):
    """Decode to 64x36 grayscale. Returns (frames[n,36,64], ffmpeg stderr)."""
    import numpy as np
    cmd = ["ffmpeg", "-hide_banner", "-hwaccel", "videotoolbox", *extra, "-i", str(src)]
    if length:
        cmd += ["-t", f"{length:.2f}"]
    r = subprocess.run(cmd + ["-vf", "scale=64:36,format=gray,showinfo", "-an", "-vsync", "0",
                              "-f", "rawvideo", "-"], capture_output=True)
    f = np.frombuffer(r.stdout, np.uint8).reshape(-1, 36, 64).astype(float)
    return f, r.stderr.decode(errors="ignore")


def cycle_length(src: Path) -> float | None:
    """Long videos are one rendered cycle stream-copied end to end, so keyframes repeat
    exactly once per cycle. Finding that period means only ONE cycle has to be decoded
    in full (decoding a whole hour of 4K at 2 fps took ~13 min; one cycle takes 1-5)."""
    import numpy as np
    k, err = _gray_frames(src, ["-skip_frame", "nokey"], 3600)
    times = [float(t) for t in re.findall(r"pts_time:([0-9.]+)", err)]
    n = min(len(k), len(times))
    for p in range(2, n // 2):
        if np.abs(k[1:n - p] - k[1 + p:n]).mean() < 2.0:  # skip frame 0 (intro fade)
            return times[1 + p] - times[1]
    return None


def scene_windows(src: Path) -> list:
    """One clean window per scene (no scene change inside it), with quality scores.

    Why: the first version only checked ffmpeg's scene score at one spot, and missed
    the 2s dissolves this channel uses — 2 of the first 3 auto Shorts (2026-10-08) cut
    to a different scene halfway through. This measures frame-to-frame change at 2 fps
    across one full cycle and treats spikes well above the footage's own motion as cuts.
    Cached in .tmp/scenes_<name>.json because it takes minutes.
    """
    import numpy as np
    cache = TMP / f"scenes_{src.stem}.json"
    if cache.exists():
        wins = json.loads(cache.read_text())
        if wins and isinstance(wins[0], dict):
            return wins

    cyc = cycle_length(src) or 1800.0
    span = min(cyc, 1800.0) + 5
    f, _ = _gray_frames(src, [], span)
    f = f[::max(1, round(24 / 2))]  # ~2 fps from 24 fps
    d = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))
    thresh = max(1.8 * float(np.median(d)), 6.0)
    hits = [i / 2 for i, x in enumerate(d) if x > thresh]
    cuts = []
    for t in hits:  # a dissolve gives several hits in a row — keep one per cluster
        if cuts and t - cuts[-1][-1] <= 3.0:
            cuts[-1].append(t)
        else:
            cuts.append([t])
    edges = [0.0] + [sum(c) / len(c) for c in cuts] + [span]
    wins = []
    for a, b in zip(edges, edges[1:]):
        a, b = max(a + 1.5, 5.0), b - 1.5   # keep clear of dissolves and the intro fade
        if b - a >= MIN_SHORT_SECONDS:
            ln = min(SHORT_SECONDS, b - a)
            st = a + (b - a - ln) / 2        # centre of the scene
            # Score what the viewer actually sees: the centre 9:16 slice (20 of 64 columns).
            i0, i1 = int(st * 2), min(int((st + ln) * 2), len(f) - 1)
            crop = f[i0:i1 + 1, :, 22:42]
            wins.append({
                "start": round(st, 2), "length": round(ln, 2),
                "bright": round(float(crop.mean()), 1),        # dark Shorts get swiped
                "contrast": round(float(crop[len(crop) // 2].std()), 1),  # a subject, not mush
                "seam": round(float(np.abs(crop[0] - crop[-1]).mean()), 1),  # loop jump
            })
    cache.write_text(json.dumps(wins, indent=1))
    return wins


def cut_is_clean(short: Path) -> tuple[bool, str]:
    """Last check on the FINISHED Short, right before upload: no scene change inside it.

    Why: on 2026-10-08 two Shorts were uploaded that cut to a different scene halfway
    through, because the scene detector of the day missed 2s dissolves and nothing looked
    at the result before it went up. Scene detection can be wrong again; this checks the
    actual file, independently of how the window was picked. Same measure as
    scene_windows (frame-to-frame change at 2 fps vs the clip's own motion), plus a
    first-vs-middle-vs-last comparison that catches a slow dissolve the spike test misses.
    """
    import numpy as np
    f, _ = _gray_frames(short, [])
    if len(f) < 24:
        return False, "Short is too short to check"
    f = f[::12]
    d = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))
    base = float(np.median(d))
    spike = float(d.max())
    drift = max(float(np.abs(f[0] - f[len(f) // 2]).mean()),
                float(np.abs(f[len(f) // 2] - f[-1]).mean()))
    if spike > max(2.5 * base, 12.0):
        return False, f"scene change inside the Short (spike {spike:.0f} vs normal {base:.0f})"
    if drift > 45:
        return False, f"picture changes too much from start to end ({drift:.0f}) — likely a dissolve"
    return True, f"clean (spike {spike:.0f}, normal {base:.0f}, drift {drift:.0f})"


def clip_windows(final: Path) -> list:
    """Short-scene videos (8-s clips, 2026-10-10 on): score each SOURCE clip instead.

    Why: scene_windows looks for >= 8 s of one scene inside the finished video, but the
    new format shows each scene ~6.9 s between 1-s dissolves, so it found nothing and
    video 36 got no Shorts. The source clips in .tmp/raw/scens_NN/build/ are the same
    scenes, clean and uncut, so cut the Short from them.
    Returns [] when there is no build folder (older single-scene videos).
    """
    import re as _re
    m = _re.search(r"final_(\d+)", final.name)
    folder = TMP / "raw" / f"scens_{m.group(1)}" / "build" if m else None
    if not folder or not folder.exists():
        return []
    import numpy as np
    wins = []
    for clip in sorted(folder.glob("[0-9]*.mp4")):
        f, _ = _gray_frames(clip, [])
        if len(f) < 48:
            continue
        f = f[::12]                                   # ~2 fps at 24 fps
        dur = len(f) / 2
        ln = min(SHORT_SECONDS, dur - 0.6)
        crop = f[:, :, 22:42]                         # centre 9:16 slice, as in scene_windows
        wins.append({
            "src": str(clip), "start": 0.3, "length": round(ln, 2),
            "bright": round(float(crop.mean()), 1),
            "contrast": round(float(crop[len(crop) // 2].std()), 1),
            "seam": round(float(np.abs(crop[0] - crop[-1]).mean()), 1),
        })
    return wins


MIN_BRIGHT = 55     # mean luma of the centre crop; below this it reads as near-black on a phone
MAX_SEAM = 35       # first-vs-last frame difference; above this the autoloop visibly jumps


def short_score(w: dict) -> float:
    """Higher = better Short. Bright and clear matter most (same lesson as the thumbnails:
    ours were 56% near-black vs 7-10% for competitors); a clean loop is the tie-breaker."""
    return w["bright"] / 255 + 0.7 * min(w["contrast"], 70) / 70 - 0.5 * min(w["seam"], 60) / 60


def good_scenes(wins: list, k: int) -> list:
    """The k best-scoring scenes that clear the minimum bar, in video order."""
    ok = [w for w in wins if w["bright"] >= MIN_BRIGHT and w["seam"] <= MAX_SEAM]
    best = sorted(ok, key=short_score, reverse=True)[:k]
    return sorted(best, key=lambda w: w["start"])


# Shorts ALWAYS get a feeling title, not a place or scene description.
# Lowercase, calm, one breath long. Hand-written so it costs nothing and never sounds like
# a template; pick_feeling_title() skips any already used on the channel, so add more here
# when it warns the list is running low. The long video's place name stays in the
# description link, so the Short still points to it.
def _load_titles() -> tuple:
    """channel/short_titles.txt, one per line; '#' lines are comments."""
    path = config_path("metadata.short_titles", "channel/short_titles.txt")
    if not path.exists():
        sys.exit(f"Missing {path}: add some hand-written Shorts titles, one per line.")
    lines = (l.strip() for l in path.read_text(encoding="utf-8").splitlines())
    return tuple(l for l in lines if l and not l.startswith("#"))


FEELING_TITLES = _load_titles()


def pick_feeling_title(used: set) -> str:
    """First feeling title not already used on the channel (case-insensitive)."""
    used = {t.strip().lower() for t in used}
    free = [t for t in FEELING_TITLES if t not in used]
    if len(free) <= 6:
        print(f"  ⚠ only {len(free)} unused feeling titles left — add more to channel/short_titles.txt")
    return free[0] if free else FEELING_TITLES[len(used) % len(FEELING_TITLES)]


def short_title(long_title: str) -> str:
    """'Where the Planets Rise — Dream Space…' -> 'where the planets rise'."""
    return long_title.split(" — ")[0].strip().lower()


def find_final(long_title: str) -> Path | None:
    """Match the long video to its local render via .tmp/metadata_NN.json."""
    for meta in sorted(TMP.glob("metadata_[0-9]*.json")):
        try:
            if json.loads(meta.read_text())["title"].strip() == long_title.strip():
                nn = meta.stem.split("_")[1]
                for name in (f"final_{nn}.mp4", f"final_{nn}_intro.mp4"):
                    for folder in (TMP / "final", TMP):
                        if (folder / name).exists():
                            return folder / name
        except (KeyError, json.JSONDecodeError):
            continue
    return None


def make_and_schedule(video_id: str, final: Path, yt=None, uploads=None,
                      dry_run: bool = False, count: int = SHORTS_PER_VIDEO) -> list:
    """Make + schedule up to `count` Shorts for one long video, one per distinct scene."""
    yt = yt or read_client()
    uploads = uploads if uploads is not None else recent_uploads(yt)
    have = count_shorts(video_id, uploads)
    if have >= count:
        print(f"• {video_id} already has {have} Short(s) — skipping")
        return []

    info = yt.videos().list(part="snippet,status,contentDetails", id=video_id).execute()["items"][0]
    seconds = parse_iso_duration(info["contentDetails"]["duration"])
    after = datetime.fromisoformat(
        (info["status"].get("publishAt") or info["snippet"]["publishedAt"]).replace("Z", "+00:00"))
    hours = max(1, round(seconds / 3600))
    place = short_title(info["snippet"]["title"])

    # Only scenes that make a good Short, best first — a video may get fewer than `count`.
    wins = good_scenes(clip_windows(final) or scene_windows(final), count)
    if not wins:
        print(f"✗ {video_id}: no scene in {final.name} is bright/clean enough for a Short")
        if not dry_run:
            from alert import alert
            alert(f"No Shorts made for \"{place}\": no scene was bright/clean enough. "
                  "Pick one by hand or loosen MIN_BRIGHT/MAX_SEAM.")
        return []
    made = []
    for i in range(have, min(count, len(wins))):
        start, length = wins[i]["start"], wins[i]["length"]
        source = Path(wins[i].get("src", final))
        title = pick_feeling_title({v["snippet"].get("title", "") for v in uploads})
        slot = pick_slot(after, uploads)
        after = slot
        slug = re.sub(r"[^a-z0-9]+", "_", title).strip("_")
        out = TMP / "final" / "shorts" / f"short_{slug}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "title": title,
            "description": (f"Full {hours} hour version on the channel for sleep, study & deep focus 🌌"
                            f"\n\n▶ Watch the full video: https://www.youtube.com/watch?v={video_id}"
                            f"\n\n{HASHTAGS}"),
            "tags": TAGS,
        }
        print(f"• \"{title}\"  {final.name} @ {start:.0f}s for {length:.0f}s  ->  "
              f"{slot:%a %Y-%m-%d %H:%M} UTC")
        if dry_run:
            uploads.append({"_when": slot.isoformat(), "_seconds": 0,
                            "snippet": {"description": "", "title": title}})
            continue

        subprocess.run([sys.executable, str(Path(__file__).parent / "make_short.py"),
                        "--video", str(source), "--output", str(out), "--loop-native",
                        "--duration", str(length), "--start", str(start)], check=True)
        ok, why = cut_is_clean(out)
        print(f"  cut check: {why}")
        if not ok:
            print(f"  ✗ NOT uploading \"{title}\" — {why}")
            from alert import alert
            alert(f"Short \"{title}\" was NOT uploaded: {why}. Nothing bad went public.")
            continue
        (TMP / f"metadata_short_{slug}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))

        from upload_to_youtube import upload_video
        res = upload_video(video_path=out, title=meta["title"], description=meta["description"],
                           tags=meta["tags"], publish_at=slot.strftime("%Y-%m-%dT%H:%M:%S"))
        sid = res["video_id"]
        uploads.append({"_when": slot.isoformat(), "_seconds": int(length),
                        "snippet": {"description": meta["description"], "title": title},
                        "status": {}})
        with open(BASE_DIR / "memory" / "upload_history.md", "a") as f:
            f.write(f"\n- **Short (auto)**: {sid} \"{title}\" for {video_id}, scheduled "
                    f"{slot:%a %Y-%m-%d %H:%M} UTC — Related video still to set in Studio\n")
        print(f"  ✓ Short {sid} scheduled. Set Related video -> {video_id}:"
              f"  https://studio.youtube.com/video/{sid}/edit")
        # Same clip becomes an Instagram Reel, the day after it is live on YouTube.
        # Never fatal: the YouTube Short is already scheduled by this point.
        try:
            if os.environ.get("IG_USER_ID"):
                from queue_reel import queue_reel
                queue_reel(out, title, slot, hours)
        except Exception as e:
            print(f"  ⚠ could not queue the Instagram Reel ({e})")
            from alert import alert
            alert(f"Reel not queued for \"{title}\": {str(e)[:80]}")
        made.append(sid)
    return made


def audit(fix: bool, dry_run: bool):
    yt = read_client()
    uploads = recent_uploads(yt)
    missing = [v for v in uploads
               if v["_seconds"] >= LONG_MIN_SECONDS and v["_seconds"] < 6 * 3600
               and v["status"]["privacyStatus"] != "unlisted"
               and "Stream" not in v["snippet"]["title"]
               and count_shorts(v["id"], uploads) < SHORTS_PER_VIDEO]
    todo = []
    for v in reversed(missing):  # oldest first, so Shorts go out in the same order
        final = find_final(v["snippet"]["title"])
        n = count_shorts(v["id"], uploads)
        if not final and n > 0:
            continue  # has its Short, and the render is gone, so nothing more can be made
        todo.append(v)
        print(f"✗ {v['id']} {v['_when'][:10]}  {v['snippet']['title'][:50]}"
              f"  {n}/{SHORTS_PER_VIDEO} Shorts  [{final.name if final else 'NO LOCAL RENDER'}]")
    if not todo:
        print("✓ Every recent long video has its Shorts.")
        return
    for v in todo:
        final = find_final(v["snippet"]["title"])
        if fix and final:
            make_and_schedule(v["id"], final, yt=yt, uploads=uploads, dry_run=dry_run)


def main():
    p = argparse.ArgumentParser(description="Make + schedule a long video's companion Short")
    p.add_argument("--video-id")
    p.add_argument("--final", help="Local render of the long video")
    p.add_argument("--audit", action="store_true", help="List long videos with no Short")
    p.add_argument("--fix", action="store_true", help="With --audit: make + schedule them")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    if a.audit:
        audit(a.fix, a.dry_run)
    elif a.video_id and a.final:
        make_and_schedule(a.video_id, Path(a.final).expanduser().resolve(), dry_run=a.dry_run)
    else:
        p.error("pass --video-id and --final, or --audit")


if __name__ == "__main__":
    main()
