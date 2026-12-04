"""
channel_config.py — read channel/channel.yaml, the one file that makes the studio yours.

    from channel_config import cfg, channel_name, channel_id, weekdays, serif_font
    cfg("schedule.long_hour_utc", 13)

Every script reads its channel-specific values (name, channel id, schedule,
competitors, hashtags...) from here instead of hardcoding them, so a new user edits
one file and never touches code.
"""
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent.parent
CONFIG = ROOT / "channel" / "channel.yaml"

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

# Tried in order when fonts.serif is "auto". The first one that exists wins.
SERIF_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Didot.ttc",            # macOS
    "/System/Library/Fonts/Supplemental/Baskerville.ttc",
    "/Library/Fonts/Georgia.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",         # Debian / Ubuntu
    "/usr/share/fonts/dejavu-serif-fonts/DejaVuSerif.ttf",      # Fedora
    "/usr/share/fonts/TTF/DejaVuSerif.ttf",                     # Arch
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "C:/Windows/Fonts/georgia.ttf",                             # Windows
    "C:/Windows/Fonts/times.ttf",
]


@lru_cache(maxsize=1)
def _load() -> dict:
    if not CONFIG.exists():
        sys.exit(f"Missing {CONFIG}. It ships with the repo; restore it from git.")
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML is not installed: pip install -r requirements.txt")
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}


def cfg(path: str, default=None):
    """Dotted lookup: cfg('schedule.long_hour_utc', 13)."""
    node = _load()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return default if node is None or node == "" else node   # blank in the YAML = not set


def channel_name() -> str:
    return cfg("channel.name", "My Channel")


def channel_id(required: bool = True) -> str:
    cid = (cfg("channel.channel_id", "") or "").strip()
    if required and not cid:
        sys.exit("Set channel.channel_id in channel/channel.yaml (YouTube Studio > "
                 "Settings > Channel > Advanced settings, it starts with UC).")
    return cid


def weekdays(path: str, default=("mon", "sat")) -> tuple:
    """['mon', 'sat'] -> (0, 5). Accepts names or 0-6 numbers."""
    out = []
    for d in cfg(path, list(default)):
        out.append(d if isinstance(d, int) else DAYS[str(d).strip().lower()[:3]])
    return tuple(sorted(set(out)))


def config_path(path: str, default: str) -> Path:
    """A file path from the config, relative to the repo root."""
    return ROOT / cfg(path, default)


def claude_model() -> str:
    """Model for every Claude call in the studio. Override with CLAUDE_MODEL in .env."""
    import os
    return os.environ.get("CLAUDE_MODEL") or "claude-opus-5-5"


def serif_font() -> str:
    """Path to a serif font for intros and Reel text."""
    choice = cfg("fonts.serif", "auto")
    if choice and choice != "auto":
        if not Path(choice).expanduser().exists():
            sys.exit(f"fonts.serif in channel/channel.yaml points to a missing file: {choice}")
        return str(Path(choice).expanduser())
    for c in SERIF_CANDIDATES:
        if Path(c).exists():
            return c
    sys.exit("No serif font found. Set fonts.serif in channel/channel.yaml to any .ttf file.")


if __name__ == "__main__":
    # Quick check: python execution/channel_config.py
    print(f"channel:      {channel_name()}  ({channel_id(required=False) or 'channel_id not set'})")
    names = 'mon tue wed thu fri sat sun'.split()
    print(f"long videos:  {', '.join(names[d] for d in weekdays('schedule.long_weekdays'))} at {cfg('schedule.long_hour_utc', 13)}:00 UTC")
    print(f"competitors:  {', '.join(cfg('research.competitors', {}) or {}) or 'none'}")
    try:
        print(f"serif font:   {serif_font()}")
    except SystemExit as e:
        print(f"serif font:   {e}")
