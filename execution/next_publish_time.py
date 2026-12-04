"""
next_publish_time.py

Prints the next publish slot for a long video, from schedule.long_weekdays and
schedule.long_hour_utc in channel/channel.yaml. If today is a publish day but the
hour has passed, returns the next one.

How to choose the slot: YouTube Studio > Analytics > Audience > "When your viewers
are on YouTube". Convert the busy block to UTC and publish an hour or two before it
starts, so the video is live for the whole block. Two long videos a week, a few days
apart, worked better for us than four. Studio itself says publish time matters less
than the video, so re-check after a month rather than tuning it weekly.

Usage:
  python execution/next_publish_time.py

Output (stdout):
  2026-06-05T13:00:00   <- ISO 8601, UTC, ready to pass to --schedule
"""

import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta

sys.path.insert(0, str(Path(__file__).parent))
from channel_config import cfg, weekdays

PUBLISH_WEEKDAYS = weekdays("schedule.long_weekdays", ("mon", "sat"))
PUBLISH_HOUR_UTC = int(cfg("schedule.long_hour_utc", 13))


def next_publish_time() -> datetime:
    now = datetime.now(timezone.utc)

    for offset in range(0, 8):
        candidate_date = now + timedelta(days=offset)
        if candidate_date.weekday() not in PUBLISH_WEEKDAYS:
            continue
        target = candidate_date.replace(hour=PUBLISH_HOUR_UTC, minute=0, second=0, microsecond=0)
        if target > now:
            return target

    raise RuntimeError("No publish slot found in the next 8 days — check PUBLISH_WEEKDAYS")


if __name__ == "__main__":
    dt = next_publish_time()
    print(dt.strftime("%Y-%m-%dT%H:%M:%S"))
