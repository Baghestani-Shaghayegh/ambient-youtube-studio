"""
refresh_thumbnails.py

Rebuild thumbnails for already-published long videos: best frame, cropped in on the
most interesting region, light grade. Current thumbnails are backed up first so any
change can be reverted.

Why (2026-09-15): the competitor teardown (memory/channel_analysis_2026-09-07.md)
showed our thumbnails are evenly scattered stars with no focal point, which reads as
static at sidebar size. The footage is a single looped 8s clip, so a "better frame"
barely exists — scoring every frame of the three top videos returned frames almost
identical to the current thumbnails. The real room is composition: a 1280x720 crop
taken at 1:1 pixels from a 1080p frame (no upscaling) makes stars larger and puts the
band or nebula front and centre, plus a light contrast/saturation lift.

Frames come from the PUBLISHED video (yt-dlp section download), never from local
masters — the upload log warns titles and local files do not always match, and this
guarantees the thumbnail shows what viewers actually get.

YouTube displays thumbnails at 1280x720 max, so there is nothing to gain from larger.

RESULT OF THE FIRST RUN (2026-09-15) — READ BEFORE USING --apply ON A BATCH:
Built 25, reviewed every one by eye against the old thumbnail, and only 8 were better
(A Billion Stars, Ten Thousand Stars, Starfield, Nebula, Sagittarius, Scutum, Rose Star
Cluster, Emerald Nebula — all dense, even fields with no single subject). The other 17
were WORSE and were not applied. The crop scorer chases the brightest spot, which is
often glare or a blown-out star, so on anything with one real subject it cuts that
subject off the edge: Mars half out of frame, Distant Galaxy's disc pushed to the edge,
Blue Nebula blown to white, Distant Suns' gold/blue pair lost, and the "ADRIFT" title
card replaced by a near-black frame. Hand-picked old thumbnails beat it on composed
subjects. Only use this on uniform star/dust fields, and ALWAYS review the old/new pair
before --apply. Backups live in .tmp/thumbs/refresh/old_<id>.jpg (--restore puts one back).

Usage:
  python execution/refresh_thumbnails.py --ids ID1,ID2 --build      # generate only
  python execution/refresh_thumbnails.py --ids ID1,ID2 --apply      # set on YouTube
  python execution/refresh_thumbnails.py --restore ID1              # put the old one back
"""
import argparse, json, subprocess, tempfile, warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

warnings.filterwarnings("ignore")
ROOT = Path(__file__).parent.parent
OUT = ROOT / ".tmp" / "thumbs" / "refresh"
GRADE = "eq=contrast=1.10:saturation=1.18:brightness=0.01,unsharp=5:5:0.3"


def yt_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    tok = ROOT / "token_manage.json"
    d = json.loads(tok.read_text())
    return build("youtube", "v3",
                 credentials=Credentials.from_authorized_user_file(str(tok), d.get("scopes")))


def fetch(vid: str) -> Path:
    """Back up the live thumbnail and pull 60s of the published video."""
    OUT.mkdir(parents=True, exist_ok=True)
    old = OUT / f"old_{vid}.jpg"
    if not old.exists():
        for name in ("maxresdefault", "sddefault", "hqdefault"):
            r = subprocess.run(["curl", "-sf", "-o", str(old),
                                f"https://i.ytimg.com/vi/{vid}/{name}.jpg"])
            if r.returncode == 0 and old.stat().st_size > 5000:
                break
    src = OUT / f"src_{vid}.mp4"
    if not src.exists():
        subprocess.run(["yt-dlp", "-q", "-f", "bv[height<=1080][ext=mp4]/bv[height<=1080]",
                        "--download-sections", "*300-360", "--remux-video", "mp4",
                        "-o", str(src), f"https://www.youtube.com/watch?v={vid}"],
                       check=True, capture_output=True)
    return src


def best_frame(src: Path) -> Image.Image:
    """Crisp, contrasty frame — skips frames caught mid-crossfade, which go soft."""
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", "fps=2",
                        f"{td}/f_%03d.png"], check=True)
        best, best_s = None, -1e9
        for f in sorted(Path(td).glob("f_*.png")):
            im = Image.open(f)
            g = im.convert("L").resize((640, 360))
            a = np.asarray(g, dtype=np.float64)
            sharp = np.asarray(g.filter(ImageFilter.FIND_EDGES), dtype=np.float64).var()
            s = np.log1p(sharp) + a.std() / 20
            if s > best_s:
                best, best_s = im.copy(), s
    return best


def best_crop(frame: Image.Image, cw: int, ch: int):
    """
    Slide a cw x ch window over the frame and keep the most interesting region:
    detail (edge energy) plus tonal range, penalising mostly-empty black windows.
    Scored on a 1/4 downsample for speed, then mapped back.
    """
    W, H = frame.size
    if W < cw or H < ch:
        return 0, 0
    k = 4
    g = frame.convert("L").resize((W // k, H // k))
    a = np.asarray(g, dtype=np.float64)
    e = np.asarray(g.filter(ImageFilter.FIND_EDGES), dtype=np.float64)
    blur = np.asarray(g.filter(ImageFilter.GaussianBlur(6)), dtype=np.float64)
    w, h = cw // k, ch // k
    best, pos = -1e9, (0, 0)
    for y in range(0, a.shape[0] - h + 1, 5):
        for x in range(0, a.shape[1] - w + 1, 5):
            win, ew, bw = a[y:y+h, x:x+w], e[y:y+h, x:x+w], blur[y:y+h, x:x+w]
            dark = (win < 12).mean()
            s = ew.mean() + win.std() + 0.5 * (bw.max() - bw.mean()) - 40 * max(0, dark - 0.6)
            if s > best:
                best, pos = s, (x * k, y * k)
    return pos


def build(vid: str) -> Path:
    src = fetch(vid)
    frame = best_frame(src)
    W, H = frame.size
    # 1:1 pixel crop when the frame is big enough; otherwise take the whole frame.
    cw, ch = (1280, 720) if (W >= 1600 and H >= 900) else (W, H)
    x, y = best_crop(frame, cw, ch)
    tmp = OUT / f"_frame_{vid}.png"
    frame.save(tmp)
    new = OUT / f"new_{vid}.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-vf",
                    f"crop={cw}:{ch}:{x}:{y},scale=1280:720:flags=lanczos,{GRADE}",
                    "-q:v", "2", str(new)], check=True)
    tmp.unlink(missing_ok=True)
    print(f"  built {vid}  frame {W}x{H}  crop {cw}x{ch}@{x},{y}")
    return new


def apply(vid: str, path: Path):
    from googleapiclient.http import MediaFileUpload
    yt_client().thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(path))).execute()
    print(f"  set   {vid}  <- {path.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", default="")
    args = ap.parse_args()

    if args.restore:
        for vid in args.restore.split(","):
            apply(vid, OUT / f"old_{vid}.jpg")
        return

    ids = [i for i in args.ids.split(",") if i]
    for vid in ids:
        if args.build:
            try:
                build(vid)
            except Exception as e:
                print(f"  FAIL  {vid}  {str(e)[:120]}")
        if args.apply:
            new = OUT / f"new_{vid}.jpg"
            if new.exists() and (OUT / f"old_{vid}.jpg").exists():
                apply(vid, new)
            else:
                print(f"  SKIP  {vid}  (no new thumbnail or no backup)")


if __name__ == "__main__":
    main()
