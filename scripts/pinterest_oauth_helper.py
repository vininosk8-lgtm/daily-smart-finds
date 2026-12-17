"""
Pinterest API v5 OAuth 2.0 + Live Demo Helper (App ID: 1657144 — Daily Smart Finds Pin Publisher).

Use this script as soon as Pinterest approves Trial Access to:
  1. Complete the official OAuth 2.0 authorization flow (http://localhost:8765/callback)
  2. List your Pinterest Business boards (finding board_id for Viral Home & Cleaning Finds)
  3. Create 1 test Pin via POST /v5/pins (perfect to record the 30s Standard Access review video!)

Required env vars in local .env (NEVER commit .env):
  PINTEREST_APP_ID=1657144
  PINTEREST_APP_SECRET=<copy from developers.pinterest.com/apps/1657144/configure/>
"""

from __future__ import annotations

import base64
import http.server
import json
import os
import secrets
import urllib.parse
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

APP_ID = os.getenv("PINTEREST_APP_ID", "1657144").strip()
APP_SECRET = os.getenv("PINTEREST_APP_SECRET", "").strip()
REDIRECT_URI = "http://localhost:8765/callback"
SCOPES = "boards:read,boards:write,pins:read,pins:write,user_accounts:read"
API_BASE = "https://api-sandbox.pinterest.com/v5"  # Trial sandbox; switch to https://api.pinterest.com/v5 once Standard approved


def run_oauth_and_demo() -> None:
    if not APP_SECRET:
        raise SystemExit("Set PINTEREST_APP_SECRET in your local .env after Trial Access is approved.")

    state = secrets.token_urlsafe(16)
    auth_url = (
        "https://www.pinterest.com/oauth/?"
        + urllib.parse.urlencode(
            {
                "client_id": APP_ID,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": SCOPES,
                "state": state,
            }
        )
    )

    code_holder: dict[str, str] = {}

    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if "code" in qs:
                code_holder["code"] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<h2>OAuth OK! You can return to the terminal.</h2>")
            else:
                self.send_response(400)
                self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.HTTPServer(("localhost", 8765), CallbackHandler)
    print(f"[1/4] Opening Pinterest OAuth consent screen for App {APP_ID}...")
    webbrowser.open(auth_url)
    while "code" not in code_holder:
        server.handle_request()
    server.server_close()

    print("[2/4] Exchanging authorization code for OAuth 2.0 access token...")
    basic = base64.b64encode(f"{APP_ID}:{APP_SECRET}".encode()).decode()
    tok_r = requests.post(
        "https://api.pinterest.com/v5/oauth/token",
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "authorization_code",
            "code": code_holder["code"],
            "redirect_uri": REDIRECT_URI,
        },
        timeout=25,
    )
    tok_r.raise_for_status()
    token_data = tok_r.json()
    access_token = token_data["access_token"]
    print("[OK] OAuth 2.0 access token obtained (hidden for security).")

    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    print("[3/4] Listing boards via GET /v5/boards...")
    b_r = requests.get(f"{API_BASE}/boards", headers=headers, timeout=20)
    b_r.raise_for_status()
    boards = b_r.json().get("items") or []
    for b in boards:
        print(f"  - Board: {b.get('name')} | id={b.get('id')}")

    if not boards:
        print("Creating a test board in sandbox...")
        cb = requests.post(
            f"{API_BASE}/boards",
            headers=headers,
            json={"name": "Daily Smart Finds Demo", "privacy": "PUBLIC"},
            timeout=20,
        )
        cb.raise_for_status()
        board_id = cb.json()["id"]
    else:
        board_id = boards[0]["id"]

    print(f"[4/4] Creating live demo Pin on board_id={board_id} via POST /v5/pins...")
    pin_r = requests.post(
        f"{API_BASE}/pins",
        headers=headers,
        json={
            "board_id": board_id,
            "title": "Daily Smart Finds — Curated Home & Kitchen Picks",
            "description": "Discover practical everyday upgrades and curated viral finds. #ad #amazonfinds",
            "link": "https://vininosk8-lgtm.github.io/daily-smart-finds/",
            "media_source": {
                "source_type": "image_url",
                "url": "https://vininosk8-lgtm.github.io/daily-smart-finds/logo.jpg",
            },
        },
        timeout=25,
    )
    print(f"[RESULT] POST /v5/pins HTTP {pin_r.status_code}: {pin_r.text[:250]}")
    print("\nSave your token securely into GitHub Actions Secrets: PINTEREST_ACCESS_TOKEN and PINTEREST_BOARD_ID.")


if __name__ == "__main__":
    run_oauth_and_demo()
