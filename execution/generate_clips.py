#!/usr/bin/env python3
"""
generate_clips.py — make video clips with the Higgsfield API (pay per second).

    # one clip
    python execution/generate_clips.py --model kling-video/v3.0/std/text-to-video \
        --prompt "..." --duration 8 --out .tmp/raw/test/kling.mp4

    # the same prompt on several models (model comparison test)
    python execution/generate_clips.py --compare --prompt-file p.txt --duration 8 --out-dir .tmp/raw/test

Models (paths verified on open.higgsfield.ai model API pages, 2026-10-10):
  kling-video/v3.0/std/text-to-video   duration 3-15 s, aspect 16:9; fields: prompt, duration,
                                       sound ("on"/"off"), cfg_scale 0-1, aspect_ratio
  bytedance/seedance-2.0/text-to-video duration 4-15 s; fields: prompt, duration,
                                       resolution 480p/720p/1080p/4k, aspect_ratio, generate_audio
Sound is always OFF — we replace it with our own music, and audio can cost extra.

Auth: Authorization: Key KEY_ID:KEY_SECRET, from HIGGSFIELD_API_KEY_ID / _SECRET in .env.
Requests are async: POST returns status_url; poll until completed/failed/nsfw/canceled;
the clip is at video.url and stays online ~7 days, so it is downloaded straight away.
Prices (your current price, open.higgsfield.ai/pricing 2026-10-10): Kling 3.0 Std ~$0.063-0.070/s,
Seedance 2.0 from ~$0.099/s (720p). Each run prints an estimate before submitting.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

API = "https://api.higgsfield.ai/"
EST_PER_S = {"kling-video/v3.0/std/text-to-video": 0.0425,
             "bytedance/seedance-2.0/text-to-video": 0.211}
DEFAULT_PARAMS = {
    "kling-video/v3.0/std/text-to-video": {"sound": "off", "aspect_ratio": "16:9", "cfg_scale": 0.5},
    "bytedance/seedance-2.0/text-to-video": {"resolution": "720p", "aspect_ratio": "16:9",
                                             "generate_audio": False},
}
COMPARE = {"kling": "kling-video/v3.0/std/text-to-video",
           "seedance": "bytedance/seedance-2.0/text-to-video"}


def _auth() -> str:
    kid, sec = os.environ.get("HIGGSFIELD_API_KEY_ID"), os.environ.get("HIGGSFIELD_API_KEY_SECRET")
    if not kid or not sec:
        sys.exit("Add HIGGSFIELD_API_KEY_ID and HIGGSFIELD_API_KEY_SECRET to .env")
    return f"Key {kid}:{sec}"


def _call(url: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": _auth(), "Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:400]}") from None


def generate(model: str, prompt: str, duration: int, out: Path, extra: dict | None = None) -> Path:
    body = {**DEFAULT_PARAMS.get(model, {}), **(extra or {}), "prompt": prompt, "duration": duration}
    est = EST_PER_S.get(model)
    print(f"→ {model}  {duration}s" + (f"  (~${est * duration:.2f})" if est else ""))
    sub = _call(API + model, body)
    status_url = sub["status_url"]
    t0 = time.time()
    while True:
        st = _call(status_url)
        s = st.get("status")
        if s == "completed":
            break
        if s in ("failed", "nsfw", "canceled"):
            raise RuntimeError(f"{model}: {s} {st.get('error', '')}")
        if time.time() - t0 > 1800:
            raise RuntimeError(f"{model}: still {s} after 30 min (request {sub['request_id']})")
        time.sleep(10)
    url = st["video"]["url"]
    out.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, out)
    print(f"  ✓ {out}  ({time.time() - t0:.0f}s, request {sub['request_id']})")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--prompt")
    ap.add_argument("--prompt-file")
    ap.add_argument("--duration", type=int, default=8)
    ap.add_argument("--out")
    ap.add_argument("--compare", action="store_true", help="run the prompt on Kling 3.0 and Seedance 2.0")
    ap.add_argument("--out-dir", default=".tmp/raw/test")
    a = ap.parse_args()
    prompt = a.prompt or (Path(a.prompt_file).read_text().strip() if a.prompt_file else None)
    if not prompt:
        ap.error("--prompt or --prompt-file is required")
    if a.compare:
        failed = []
        for name, model in COMPARE.items():
            try:
                generate(model, prompt, a.duration, Path(a.out_dir) / f"{name}.mp4")
            except Exception as e:
                print(f"  ✗ {name}: {e}")
                failed.append(name)
        sys.exit(1 if failed else 0)
    if not (a.model and a.out):
        ap.error("--model and --out are required (or use --compare)")
    generate(a.model, prompt, a.duration, Path(a.out))


if __name__ == "__main__":
    main()
