#!/usr/bin/env python3
"""
alert.py — send yourself a message when something needs you (an upload failed, no
Shorts could be made, the weekly report is ready).

    python execution/alert.py "Short upload failed for Where the Planets Rise"
    python execution/alert.py --test        # which channels are set up? send a test

Every channel that is configured gets the message. Set any of these in .env:

  SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...   Slack incoming webhook
  NTFY_TOPIC=some-long-random-name                         free phone push via the ntfy app
  TELEGRAM_BOT_TOKEN=... and TELEGRAM_CHAT_ID=...          Telegram bot
  KakaoTalk: run execution/kakao_setup.py once ("send to me" messages)

With none set, the message is only printed. Never raises: an alert failing must not
break the upload that triggered it.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

KAKAO_TOKEN = Path(__file__).parent.parent / "kakao_token.json"


def _post(url: str, data: bytes, headers: dict) -> None:
    req = urllib.request.Request(url, data=data, headers=headers)
    urllib.request.urlopen(req, timeout=30).read()


def _slack(msg: str) -> None:
    _post(os.environ["SLACK_WEBHOOK_URL"], json.dumps({"text": msg}).encode(),
          {"Content-Type": "application/json"})


def _ntfy(msg: str) -> None:
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    _post(f"{server}/{os.environ['NTFY_TOPIC']}", msg.encode(), {"Title": "Ambient Studio"})


def _telegram(msg: str) -> None:
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": os.environ["TELEGRAM_CHAT_ID"],
                                   "text": msg[:4000]}).encode()
    _post(url, body, {"Content-Type": "application/x-www-form-urlencoded"})


def _kakao(msg: str) -> None:
    from kakao_setup import send_to_me
    send_to_me(msg)


def channels() -> list:
    """(name, sender) for every configured channel."""
    out = []
    if os.environ.get("SLACK_WEBHOOK_URL"):
        out.append(("Slack", _slack))
    if os.environ.get("NTFY_TOPIC"):
        out.append(("ntfy", _ntfy))
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        out.append(("Telegram", _telegram))
    if KAKAO_TOKEN.exists():
        out.append(("KakaoTalk", _kakao))
    return out


def alert(message: str) -> bool:
    configured = channels()
    if not configured:
        print(f"(no alert channel set up; message was: {message[:200]})")
        return False
    sent = False
    for name, send in configured:
        try:
            send(message)
            print(f"({name} alert sent)")
            sent = True
        except Exception as e:
            print(f"({name} alert not sent: {str(e)[:200]})")
    return sent


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        names = [n for n, _ in channels()]
        print("Configured:", ", ".join(names) if names else "none (see the top of alert.py)")
        if names:
            alert("Test alert from Ambient YouTube Studio ✓")
    else:
        alert(" ".join(args) or "Test alert from Ambient YouTube Studio")
