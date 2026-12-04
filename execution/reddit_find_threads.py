"""
reddit_find_threads.py — pick a few fresh Reddit threads worth replying to.

    python execution/reddit_find_threads.py              # random 2-5 threads, JSON to stdout
    python execution/reddit_find_threads.py --count 3

This only READS Reddit. It never logs in and never posts: you read each draft and post
it herself, from her own account. That is deliberate — automated posting or commenting is
what Reddit bans accounts for, and a banned account can get the channel's link marked as
spam across the site.

Reddit refuses anonymous JSON requests (403), but the public RSS feeds still answer, so
this reads /r/<sub>/new/.rss and each thread's comment feed.

The goal right now is KARMA and being a real member, not promotion: the drafts are genuine
replies with no links. Promotion comes later, only in threads and subs that allow it.
"""
import argparse
import html
import json
import random
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

# Pick subreddits where you can speak genuinely (research.subreddits in channel.yaml).
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from channel_config import cfg
SUBREDDITS = cfg("research.subreddits", None) or ["ambientmusic", "NewTubers", "SmallYTChannel"]
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/128 Safari/537.36"
ATOM = {"a": "http://www.w3.org/2005/Atom"}
SKIP = re.compile(r"megathread|weekly|daily thread|rules|announcement|mod post|ama\b", re.I)


def fetch(url: str, tries: int = 4) -> bytes:
    """Anonymous RSS is rate-limited hard (429 after a handful of calls); back off and retry."""
    for i in range(tries):
        try:
            with urlopen(Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                return r.read()
        except Exception as e:
            if "429" in str(e) and i < tries - 1:
                time.sleep(20 * (i + 1))
                continue
            raise


def text(html_str: str, limit: int = 600) -> str:
    s = re.sub(r"<[^>]+>", " ", html.unescape(html_str or ""))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"submitted by /u/\S+ \[link\] \[comments\]", "", s).strip()
    return s[:limit]


def entries(feed: bytes):
    root = ET.fromstring(feed)
    for e in root.findall("a:entry", ATOM):
        yield {
            "title": (e.findtext("a:title", "", ATOM) or "").strip(),
            "url": e.find("a:link", ATOM).get("href"),
            "author": (e.findtext("a:author/a:name", "", ATOM) or "").strip(),
            "updated": e.findtext("a:updated", "", ATOM),
            "body": text(e.findtext("a:content", "", ATOM)),
        }


def comments(url: str, n: int = 4) -> list:
    try:
        items = list(entries(fetch(url.rstrip("/") + "/.rss")))
    except Exception:
        return []
    return [c["body"][:240] for c in items[1:n + 1] if c["body"]]      # [0] is the post itself


def main():
    ap = argparse.ArgumentParser(description="Find fresh Reddit threads to reply to")
    ap.add_argument("--count", type=int, default=0, help="default: random 2-5")
    ap.add_argument("--max-age-hours", type=float, default=18)
    args = ap.parse_args()
    count = args.count or random.randint(2, 5)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=args.max_age_hours)
    # ONE request for all subreddits (a "multireddit" feed) — separate calls per sub trip the
    # anonymous rate limit almost immediately.
    pool = []
    feed = fetch(f"https://www.reddit.com/r/{'+'.join(SUBREDDITS)}/new/.rss?limit=100")
    for e in entries(feed):
        when = datetime.fromisoformat(e["updated"].replace("Z", "+00:00"))
        if when < cutoff or SKIP.search(e["title"]):
            continue
        m = re.search(r"reddit\.com/r/([^/]+)/", e["url"])
        pool.append({**e, "subreddit": m.group(1) if m else "?", "age_hours": round(
            (datetime.now(timezone.utc) - when).total_seconds() / 3600, 1)})

    # spread across subreddits instead of taking five from one
    random.shuffle(pool)
    picked, seen = [], {}
    for p in pool:
        if seen.get(p["subreddit"], 0) >= 2:
            continue
        seen[p["subreddit"]] = seen.get(p["subreddit"], 0) + 1
        picked.append(p)
        if len(picked) == count:
            break

    for p in picked:
        time.sleep(4)                      # stay under the anonymous rate limit
        p["top_comments"] = comments(p["url"])
    print(json.dumps({"count": len(picked), "threads": picked}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
