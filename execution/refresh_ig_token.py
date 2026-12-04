"""
refresh_ig_token.py — keep the Instagram token alive, and see when it expires.

    python execution/refresh_ig_token.py --status            # days left
    python execution/refresh_ig_token.py --exchange <short>  # first time: short -> long-lived
    python execution/refresh_ig_token.py --refresh           # extend the current one

WHY THIS EXISTS
Instagram tokens are not like YouTube's. There is no refresh token that lasts forever: a
long-lived token is valid for 60 days, and you extend it by calling fb_exchange_token with
the token itself. A token that has already expired cannot be extended — you have to sign in
again in the Meta app, which is manual. So run --refresh every month or so; the script
rewrites IG_ACCESS_TOKEN in .env and keeps a dated backup of the old one.

The first token comes from Meta's Graph API Explorer (see directives/instagram.md). That one
is short-lived (1 hour); --exchange turns it into a 60-day token.

Needs IG_APP_ID and IG_APP_SECRET in .env — the app secret is only used here.
"""
import argparse
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env  # noqa: E402

load_env()
ROOT = Path(__file__).parent.parent
ENV = ROOT / ".env"
GRAPH = "https://graph.facebook.com/v21.0"


def env(name):
    v = os.environ.get(name, "")
    if not v:
        sys.exit(f"Missing {name} in .env — see directives/instagram.md")
    return v


def write_token(token: str):
    """Replace IG_ACCESS_TOKEN in .env, keeping a dated copy of the old file."""
    text = ENV.read_text()
    backup = ROOT / f".tmp/env_backup_{datetime.now():%Y%m%d-%H%M%S}"
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(text)
    if re.search(r"^IG_ACCESS_TOKEN=.*$", text, re.M):
        text = re.sub(r"^IG_ACCESS_TOKEN=.*$", f"IG_ACCESS_TOKEN={token}", text, flags=re.M)
    else:
        text = text.rstrip() + f"\nIG_ACCESS_TOKEN={token}\n"
    ENV.write_text(text)
    print(f"  .env updated (old copy: {backup.name})")


def status():
    r = requests.get(f"{GRAPH}/debug_token",
                     params={"input_token": env("IG_ACCESS_TOKEN"),
                             "access_token": f"{env('IG_APP_ID')}|{env('IG_APP_SECRET')}"},
                     timeout=60).json()
    d = r.get("data", {})
    if not d.get("is_valid"):
        print("Token is NOT valid. Sign in again — see directives/instagram.md.")
        return 1
    exp = d.get("expires_at")
    if not exp:
        print("Token is valid and does not expire.")
        return 0
    when = datetime.fromtimestamp(exp, timezone.utc)
    days = (when - datetime.now(timezone.utc)).days
    print(f"Token valid until {when:%Y-%m-%d %H:%M} UTC — {days} days left")
    print("  scopes:", ", ".join(d.get("scopes", [])))
    if days < 14:
        print("  Run --refresh soon; an expired token cannot be extended.")
    return 0 if days > 0 else 1


def exchange(short: str):
    r = requests.get(f"{GRAPH}/oauth/access_token",
                     params={"grant_type": "fb_exchange_token", "client_id": env("IG_APP_ID"),
                             "client_secret": env("IG_APP_SECRET"), "fb_exchange_token": short},
                     timeout=60).json()
    if "error" in r:
        sys.exit(f"Exchange failed: {r['error'].get('message')}")
    token = r["access_token"]
    secs = r.get("expires_in", 60 * 24 * 3600)
    print(f"Long-lived token obtained, valid ~{secs // 86400} days "
          f"(until {(datetime.now() + timedelta(seconds=secs)):%Y-%m-%d})")
    write_token(token)


def main():
    ap = argparse.ArgumentParser(description="Manage the Instagram access token")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--status", action="store_true")
    g.add_argument("--refresh", action="store_true")
    g.add_argument("--exchange", metavar="SHORT_TOKEN")
    args = ap.parse_args()
    if args.status:
        sys.exit(status())
    if args.exchange:
        exchange(args.exchange)
    else:
        exchange(env("IG_ACCESS_TOKEN"))      # extending uses the same endpoint
        status()


if __name__ == "__main__":
    main()
