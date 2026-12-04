"""Utility: load .env from the project root regardless of spaces in path."""
import os
from pathlib import Path


def load_env():
    root = Path(__file__).parent.parent
    env_file = root / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        # Empty values are skipped, so a blank "KEY=" copied from .env.example never
        # hides a real value from the shell, or the SDK's own sign-in (ant auth login).
        if value:
            os.environ[key.strip()] = value
