#!/usr/bin/env python3
"""
guard_overwrite.py — PreToolUse hook for Bash.

Blocks commands that would destroy irreplaceable source material: your scenes
and music in scenes/ (and generated clips in .tmp/raw/). Those cost time or
credits to make again; one clip in the original project was silently replaced
four times in one day by careless renders.

Renders in .tmp/final/ are NOT protected: they are reproducible from the scenes,
and deleting them is how disk gets reclaimed.

DESIGN NOTE: this hook FAILS OPEN. Any unexpected error exits 0 and allows the
command. A previous version of this file went missing and every Bash call in the
session was blocked, because a failing PreToolUse hook blocks the tool. Never
let this script's own bugs stop work.

Contract: read JSON on stdin, exit 0 to allow, exit 2 to block (stderr shown).
"""

import sys
import json
import re

PROTECTED_DIRS = ["scenes/", ".tmp/raw/"]


def patterns(folder):
    """Destructive verbs aimed at a protected folder."""
    f = re.escape(folder)
    return [
        (re.compile(r"\brm\b[^|;&]*" + f), "deletes files in"),
        (re.compile(r"\bmv\b[^|;&]*\s" + f), "moves files into/over"),
        (re.compile(r">\s*[\"']?[^\s\"'|;&]*" + f), "redirects output over"),
    ]

# Things that are always fine even though they touch the folder.
SAFE = re.compile(r"\b(ls|ffprobe|cat|head|stat|find|du|md5|cp -n)\b")


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    data = json.loads(raw)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    hits = [d for d in PROTECTED_DIRS if d in cmd]
    if not cmd or not hits or SAFE.search(cmd):
        return 0
    for folder in hits:
        for pattern, verb in patterns(folder):
            if pattern.search(cmd):
                sys.stderr.write(
                    f"BLOCKED: this command {verb} {folder}, which holds your scenes, "
                    f"music or generated clips.\n"
                    f"Those cannot be made again without time or credits.\n\n"
                    f"  {cmd}\n\n"
                    f"If this is intentional, say so explicitly and it can be run "
                    f"another way.\n"
                )
                return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)   # fail open, always
