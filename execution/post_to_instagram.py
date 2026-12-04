"""
post_to_instagram.py — publish one of your Shorts to Instagram as a Reel.

    python execution/post_to_instagram.py --video .tmp/final/shorts/short_31.mp4 \
        --caption "one enormous spiral turning slowly in the dark"
    python execution/post_to_instagram.py --video short_31.mp4 --caption-file cap.txt --dry-run
    python execution/post_to_instagram.py --check          # is the token alive, and for whom?

HOW INSTAGRAM PUBLISHING WORKS (it is not like YouTube)
Instagram will not accept a file. You give Meta a public HTTPS URL and their servers
download the video from it. So each Reel goes out in four steps:

  1. upload the file to public storage (Supabase bucket) and get its URL
  2. POST /{ig-user-id}/media  media_type=REELS, video_url=..., caption=...   -> container id
  3. poll the container until status_code=FINISHED (Meta is transcoding; ~30-90 s)
  4. POST /{ig-user-id}/media_publish  creation_id=<container>
  5. delete the file from storage again — it only had to exist for step 3

Settings live in .env:
    IG_USER_ID=17841400000000000          # the Instagram *professional account* id
    IG_ACCESS_TOKEN=EAAG...               # long-lived token, expires every 60 days
    SUPABASE_URL=https://xxxx.supabase.co
    SUPABASE_SERVICE_KEY=eyJ...           # service_role key (secret)
    SUPABASE_BUCKET=reels                 # must be a PUBLIC bucket

Setup and the 60-day token refresh: directives/instagram.md and refresh_ig_token.py.

REEL REQUIREMENTS worth knowing: MP4/MOV, H.264 + AAC, 3 s to 15 min, 9:16 is what fills
the screen (our Shorts are 1080x1920 already), under 1 GB. Instagram accounts are limited
to 100 API-published posts per rolling 24 hours, which we will never approach.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env  # noqa: E402

load_env()
ROOT = Path(__file__).parent.parent
GRAPH = "https://graph.facebook.com/v21.0"
HISTORY = ROOT / "memory" / "instagram_history.md"


def env(name: str, required: bool = True) -> str:
    v = os.environ.get(name, "")
    if required and not v:
        sys.exit(f"Missing {name} in .env — see directives/instagram.md")
    return v


def api(method: str, path: str, **params):
    params.setdefault("access_token", env("IG_ACCESS_TOKEN"))
    r = requests.request(method, f"{GRAPH}/{path}", data=params if method == "POST" else None,
                         params=None if method == "POST" else params, timeout=120)
    try:
        body = r.json()
    except ValueError:
        sys.exit(f"Instagram returned non-JSON ({r.status_code}): {r.text[:300]}")
    if "error" in body:
        e = body["error"]
        sys.exit(f"Instagram error {e.get('code')}: {e.get('message')}\n"
                 f"  {e.get('error_user_msg', '')}")
    return body


def whoami():
    me = api("GET", env("IG_USER_ID"), fields="username,followers_count,media_count")
    limit = api("GET", f"{env('IG_USER_ID')}/content_publishing_limit", fields="quota_usage")
    used = (limit.get("data") or [{}])[0].get("quota_usage", "?")
    print(f"Instagram: @{me.get('username')}  {me.get('followers_count')} followers, "
          f"{me.get('media_count')} posts   (published {used}/100 in the last 24 h)")
    return me


def storage_auth() -> dict:
    """
    Supabase has two key styles and they authenticate differently:
      * modern secret keys (sb_secret_...) go in the `apikey` header — sending one as a
        Bearer token fails with "Invalid Compact JWS", because Storage tries to parse it
        as a JWT
      * legacy service_role keys ARE JWTs and go in Authorization
    """
    key = env("SUPABASE_SERVICE_KEY")
    return {"apikey": key} if key.startswith("sb_") else {"Authorization": f"Bearer {key}"}


def upload_public(video: Path) -> tuple:
    """Put the file in the public Supabase bucket; returns (url, delete_path)."""
    base = env("SUPABASE_URL").rstrip("/")
    bucket = os.environ.get("SUPABASE_BUCKET", "reels")
    name = f"{int(time.time())}_{video.name}"
    url = f"{base}/storage/v1/object/{bucket}/{name}"
    print(f"  uploading {video.name} ({video.stat().st_size / 1024 / 1024:.1f} MB) to {bucket}/")
    r = requests.post(url, data=video.read_bytes(), timeout=600,
                      headers={**storage_auth(), "Content-Type": "video/mp4", "x-upsert": "true"})
    if r.status_code >= 300:
        sys.exit(f"Storage upload failed ({r.status_code}): {r.text[:300]}")
    public = f"{base}/storage/v1/object/public/{bucket}/{name}"
    head = requests.head(public, timeout=60)
    if head.status_code != 200:
        sys.exit(f"The uploaded file is not publicly readable ({head.status_code}).\n"
                 f"  Make the '{bucket}' bucket public in Supabase → Storage → Settings.")
    return public, f"{base}/storage/v1/object/{bucket}/{name}"


def remove_public(delete_url: str):
    requests.delete(delete_url, timeout=60, headers=storage_auth())


def wait_ready(container: str, timeout: int = 600) -> None:
    """Meta transcodes the video first; publishing before it finishes fails."""
    start = time.time()
    while time.time() - start < timeout:
        s = api("GET", container, fields="status_code,status")
        code = s.get("status_code")
        if code == "FINISHED":
            print(f"  ready after {time.time() - start:.0f}s")
            return
        if code == "ERROR":
            sys.exit(f"Instagram could not process the video: {s.get('status')}")
        print(f"  {code} ({time.time() - start:.0f}s)…", end="\r", flush=True)
        time.sleep(10)
    sys.exit("Timed out waiting for Instagram to process the video.")


def log(video: Path, caption: str, media_id: str, permalink: str):
    HISTORY.parent.mkdir(exist_ok=True)
    if not HISTORY.exists():
        HISTORY.write_text("# Instagram posts\n\nReels published from our Shorts.\n")
    with HISTORY.open("a") as f:
        f.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')} — {video.name}\n"
                f"- media id: {media_id}\n- {permalink}\n- caption: {caption[:200]}\n")


def main():
    ap = argparse.ArgumentParser(description="Publish a Short to Instagram as a Reel")
    ap.add_argument("--video", help="local mp4 (1080x1920 works best)")
    ap.add_argument("--url", default="", help="already-public video URL; skips the storage step")
    ap.add_argument("--caption", default="")
    ap.add_argument("--caption-file", default="")
    ap.add_argument("--share-to-feed", action="store_true", default=True)
    ap.add_argument("--trial", action="store_true", help="publish as a Trial Reel (non-followers first)")
    ap.add_argument("--dry-run", action="store_true", help="check everything, publish nothing")
    ap.add_argument("--check", action="store_true", help="show the account the token belongs to")
    args = ap.parse_args()

    if args.check:
        whoami()
        return
    if not (args.video or args.url):
        sys.exit("Pass --video or --url")

    caption = Path(args.caption_file).read_text().strip() if args.caption_file else args.caption
    if len(caption) > 2200:
        sys.exit(f"Caption is {len(caption)} characters; Instagram's limit is 2200.")

    video = Path(args.video).expanduser().resolve() if args.video else None
    if video:
        if not video.exists():
            sys.exit(f"Not found: {video}")
        import subprocess
        info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=width,height", "-show_entries", "format=duration",
                               "-of", "default=nw=1:nk=1", str(video)],
                              capture_output=True, text=True).stdout.split()
        w, h, dur = int(info[0]), int(info[1]), float(info[2])
        print(f"{video.name}: {w}x{h}, {dur:.0f}s")
        if dur < 3:
            sys.exit("Reels must be at least 3 seconds.")
        if dur > 900:
            sys.exit("Reels can be at most 15 minutes.")
        if round(w / h, 2) != 0.56:
            print(f"  note: {w}x{h} is not 9:16 — Instagram will crop or pad it")

    whoami()
    if args.dry_run:
        print("\nDry run: nothing uploaded or published.")
        print(f"Caption ({len(caption)} chars):\n{caption}")
        return

    publish(video, caption, url=args.url, share_to_feed=args.share_to_feed, trial=args.trial)


def publish(video, caption: str, url: str = "", share_to_feed: bool = True,
            trial: bool = False) -> str:
    """Upload (unless url is given), publish as a Reel, clean up storage. Returns permalink.

    trial=True makes it a Trial Reel: shown to non-followers first, kept off your
    profile grid, and shared to followers automatically if it performs.
    """
    public_url, delete_url = (url, "") if url else upload_public(Path(video))
    try:
        print("  creating the Reel container")
        params = dict(media_type="REELS", video_url=public_url, caption=caption,
                      share_to_feed="true" if share_to_feed else "false")
        if trial:
            params["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE"})
        container = api("POST", f"{env('IG_USER_ID')}/media", **params)["id"]
        wait_ready(container)
        media_id = api("POST", f"{env('IG_USER_ID')}/media_publish", creation_id=container)["id"]
        permalink = api("GET", media_id, fields="permalink").get("permalink", "")
        print(f"\n✓ Published: {permalink}")
        log(Path(video) if video else Path(public_url), caption, media_id, permalink)
        return permalink
    finally:
        if delete_url:
            remove_public(delete_url)
            print("  temporary file removed from storage")


if __name__ == "__main__":
    main()
