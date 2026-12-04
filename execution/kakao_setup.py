#!/usr/bin/env python3
"""
kakao_setup.py — optional: get alerts as KakaoTalk messages to yourself ("나에게 보내기").

One-time setup:
  1. https://developers.kakao.com > My Application > Add an app.
  2. App > Kakao Login: turn ON. Add redirect URI  http://localhost:8765
  3. App > Kakao Login > Consent items: "KakaoTalk message" (talk_message) = optional consent.
  4. Copy the REST API key (and the Client secret, if you turned it on) into .env:
       KAKAO_REST_API_KEY=...
       KAKAO_CLIENT_SECRET=...      # only if enabled
  5. python execution/kakao_setup.py     # opens the login, sends a test message

The token is saved to kakao_token.json (gitignored) and refreshed automatically.
Kakao refresh tokens last about two months and are renewed when used, so as long as
alerts go out now and then it keeps working; if it ever stops, run this again.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

TOKEN = Path(__file__).parent.parent / "kakao_token.json"
REDIRECT = "http://localhost:8765"


def _token_request(data: dict) -> dict:
    secret = os.environ.get("KAKAO_CLIENT_SECRET", "")
    if secret:
        data["client_secret"] = secret
    req = urllib.request.Request("https://kauth.kakao.com/oauth/token",
                                 urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _save(tok: dict, old: dict = None) -> dict:
    merged = {**(old or {}), **tok}
    merged["expires_at"] = time.time() + int(tok.get("expires_in", 0)) - 60
    TOKEN.write_text(json.dumps(merged, indent=1))
    return merged


def access_token() -> str:
    tok = json.loads(TOKEN.read_text())
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    new = _token_request({"grant_type": "refresh_token",
                          "client_id": os.environ["KAKAO_REST_API_KEY"],
                          "refresh_token": tok["refresh_token"]})
    return _save(new, tok)["access_token"]   # Kakao sends a new refresh_token only near expiry


def send_to_me(text: str) -> None:
    template = {"object_type": "text", "text": text[:1900],
                "link": {"web_url": "https://studio.youtube.com",
                         "mobile_web_url": "https://studio.youtube.com"}}
    req = urllib.request.Request(
        "https://kapi.kakao.com/v2/api/talk/memo/default/send",
        urllib.parse.urlencode({"template_object": json.dumps(template)}).encode(),
        headers={"Authorization": f"Bearer {access_token()}"})
    urllib.request.urlopen(req, timeout=30).read()


def login(key: str) -> dict:
    code = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Done — you can close this tab.".encode())

        def log_message(self, *a):
            pass

    url = ("https://kauth.kakao.com/oauth/authorize?" + urllib.parse.urlencode(
        {"client_id": key, "redirect_uri": REDIRECT, "response_type": "code",
         "scope": "talk_message"}))
    print("Opening Kakao login. Agree to 'KakaoTalk message' (카카오톡 메시지 전송).")
    print(f"If no browser opens, visit:\n  {url}")
    webbrowser.open(url)
    srv = HTTPServer(("localhost", 8765), H)
    while "code" not in code and "error" not in code:
        srv.handle_request()
    if "error" in code:
        sys.exit(f"Kakao login failed: {code}")
    return _token_request({"grant_type": "authorization_code", "client_id": key,
                           "redirect_uri": REDIRECT, "code": code["code"]})


def main():
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        sys.exit("Add KAKAO_REST_API_KEY=... to .env first (see the top of this file).")
    _save(login(key))
    print("  ✓ Kakao login OK, token saved to kakao_token.json")
    try:
        send_to_me("✅ Ambient Studio alerts are set up. You'll get a message here when "
                   "something needs you.")
    except urllib.error.HTTPError as e:
        sys.exit(f"Test message failed ({e.code}): {e.read().decode()[:300]}")
    print("  ✓ test message sent. Check KakaoTalk ('나와의 채팅').")


if __name__ == "__main__":
    main()
