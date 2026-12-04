#!/usr/bin/env python3
"""
post_due_reels.py — post every Reel in memory/reel_queue.json whose time has come.

queue_reel.py fills the queue (companion_short.py calls it for every Short). Run this
once a day, by hand or with cron, a little after instagram.post_hour_utc:

    python execution/post_due_reels.py              # post what is due
    python execution/post_due_reels.py --list       # show the queue, post nothing

    # cron, every day at 12:05 UTC (adjust for your machine's time zone):
    5 12 * * * cd /path/to/ambient-youtube-studio && .venv/bin/python execution/post_due_reels.py

Posted entries stay in the queue with "posted": <permalink>, so the share-line
rotation in queue_reel.py can see what was used. A failure sends an alert and leaves
the entry for the next run.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from queue_reel import load_queue, save_queue


def main():
    ap = argparse.ArgumentParser(description="Post due Instagram Reels from the queue")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    queue = load_queue()
    now = datetime.now(timezone.utc)
    due = [e for e in queue if not e.get("posted")
           and datetime.fromisoformat(e["post_at"].replace("Z", "+00:00")) <= now]
    if args.list:
        for e in queue:
            state = "posted" if e.get("posted") else ("DUE" if e in due else "waiting")
            print(f"  {e['post_at']}  {state:7s}  {e['source']}  [{e.get('share_line', '')}]")
        print(f"{len(due)} due now.")
        return
    if not due:
        print("Nothing due.")
        return

    from post_to_instagram import publish
    from alert import alert
    for e in due:
        if not Path(e.get("file", "")).exists():
            alert(f"Reel not posted: file missing for {e['source']} ({e.get('file')})")
            continue
        try:
            e["posted"] = publish(e["file"], e["caption"], trial=e.get("trial", False)) or "yes"
            save_queue(queue)
        except SystemExit as err:            # post_to_instagram exits on API errors
            alert(f"Reel not posted for {e['source']}: {str(err)[:200]}")
            break                             # token/quota problems hit the rest too


if __name__ == "__main__":
    main()
