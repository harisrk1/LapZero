"""Private mode: lock the whole site behind one password while it isn't public yet.

Turn it on by setting ``LAPZERO_SITE_PASSWORD`` on the server. Every page and API call
then needs a "gate" cookie, which you get by typing that password once. Turn it off by
removing the setting. Accounts and Pro work as normal behind the gate.

The cookie holds an HMAC (a keyed fingerprint) of the password, made with the server's
secret, so it can't be guessed or forged, and changing the password locks out every
browser that had the old one. Stripe's webhook and the health check stay open, because
Stripe and Render can't type a password.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from html import escape

from . import accounts
from .config import FOOTER_DISCLAIMER

GATE_COOKIE = "lz_gate"
GATE_PATH = "/private/unlock"
GATE_DAYS = 30
OPEN_PATHS = ("/api/billing/webhook", "/api/config", GATE_PATH)   # Stripe, Render's health check, the form
OPEN_PREFIXES = ("/fonts/",)                                       # the gate page's own font


def password() -> str:
    return os.environ.get("LAPZERO_SITE_PASSWORD", "")


def enabled() -> bool:
    return bool(password())


def gate_token() -> str:
    digest = hashlib.sha256(password().encode()).hexdigest()
    return hmac.new(accounts._secret(), f"gate:{digest}".encode(), hashlib.sha256).hexdigest()


def unlocked(cookie: str | None) -> bool:
    return not enabled() or (bool(cookie) and hmac.compare_digest(cookie, gate_token()))


def is_open(path: str) -> bool:
    return path in OPEN_PATHS or path.startswith(OPEN_PREFIXES)


def next_url(raw: str) -> str:
    """Where to go after unlocking: the page you asked for, but only one of ours."""
    return "/" + raw if raw.startswith("#/") and "\n" not in raw and len(raw) < 500 else "/"


def check(attempt: str) -> bool:
    return enabled() and hmac.compare_digest((attempt or "").encode(), password().encode())


def page(error: str = "", next_hash: str = "") -> str:
    """The lock screen: plain HTML, no scripts, with the footer every page must carry."""
    msg = f'<p class="err" role="alert">{escape(error)}</p>' if error else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<title>Lap Zero · private preview</title>
<style>
@font-face {{ font-family: Archivo; src: url(/fonts/archivo-var-latin.woff2) format("woff2"); font-weight: 100 900; font-stretch: 62% 125%; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; min-height: 100vh; display: grid; grid-template-rows: 1fr auto; background: #05070a; color: #e8edf2;
  font: 15px/1.5 Archivo, system-ui, sans-serif; }}
main {{ display: grid; place-items: center; padding: 24px; }}
form {{ width: min(380px, 100%); display: grid; gap: 12px; }}
.wm {{ font-weight: 900; font-stretch: 125%; letter-spacing: .3em; font-size: 15px; }} .wm span {{ color: #ff3355; }}
h1 {{ font-size: 26px; line-height: 1.15; margin: 18px 0 2px; font-weight: 800; }}
p {{ color: #9aa6b2; margin: 0; }}
label {{ font-size: 12px; letter-spacing: .12em; text-transform: uppercase; color: #9aa6b2; font-weight: 600; }}
input {{ height: 42px; border-radius: 6px; border: 1px solid #2a3440; background: #121820; color: inherit; font: inherit; padding: 0 12px; }}
input:focus-visible, button:focus-visible {{ outline: 2px solid #5aa9ff; outline-offset: 2px; }}
button {{ height: 42px; border: 0; border-radius: 6px; background: #e0123f; color: #fff; font: 600 15px Archivo, sans-serif; cursor: pointer; }}
.err {{ color: #ffc3cd; background: #1a0b10; border: 1px solid #6a1f2d; padding: 8px 10px; border-radius: 6px; }}
footer {{ color: #7d8996; font-size: 12px; padding: 14px 16px; border-top: 1px solid #1e2630; }}
</style></head><body>
<main><form method="post" action="{GATE_PATH}">
  <div class="wm">LAP <span>ZERO</span></div>
  <h1>Private preview</h1>
  <p>This copy of Lap Zero isn't public yet. Enter the preview password to continue.</p>
  {msg}
  <label for="pw">Preview password</label>
  <input id="pw" name="password" type="password" autocomplete="current-password" required autofocus>
  <input type="hidden" name="next" id="next" value="{escape(next_hash if next_hash.startswith("#/") else "")}">
  <button type="submit">Open Lap Zero</button>
</form></main>
<script>if (location.hash) document.getElementById("next").value = location.hash;</script>
<footer>{escape(FOOTER_DISCLAIMER)}</footer>
</body></html>"""
