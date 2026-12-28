"""Accounts: sign-up, sign-in, and who has Pro.

Everything here uses Python's standard library only:

* **SQLite** (``sqlite3``) stores users in one file. On Render that file lives on a
  persistent disk, so accounts survive redeploys.
* **scrypt** (``hashlib.scrypt``) hashes passwords. A hash is a one-way scramble:
  we can check a password against it, but nobody (including us) can turn it back
  into the password. scrypt is deliberately slow and memory-hungry, so guessing
  millions of passwords from a leaked database is impractical. Each password gets
  its own random *salt*, so two people with the same password get different hashes.
* **HMAC-signed session tokens** (``hmac``). After sign-in the browser keeps a cookie
  like ``42.0.1767225600.<signature>``. The signature is computed with a server-only
  secret, so anyone can *read* the cookie but nobody can *forge* or edit one.

Pro is decided here from the Stripe subscription status that ``billing.py`` records.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .config import (DEFAULT_DB_PATH, EMAIL_MAX_LENGTH, LIMITER_MAX_KEYS, LOGIN_MAX_FAILS,
                     LOGIN_WINDOW_S, NOTE_MAX_LENGTH, NOTES_MAX, SIGNUP_MAX_PER_IP, SIGNUP_WINDOW_S,
                     PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, PRO_STATUSES, SCRYPT_KEY_BYTES,
                     SCRYPT_N, SCRYPT_P, SCRYPT_R, SCRYPT_SALT_BYTES, SESSION_DAYS)

log = logging.getLogger("lapzero.accounts")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                 INTEGER PRIMARY KEY,
    email              TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_hash            TEXT NOT NULL,
    created_at         INTEGER NOT NULL,
    session_epoch      INTEGER NOT NULL DEFAULT 0,   -- bump to sign out every device
    stripe_customer    TEXT UNIQUE,
    sub_id             TEXT,
    sub_status         TEXT,                         -- Stripe's word: active, canceled, ...
    sub_interval       TEXT,                         -- month / year
    current_period_end INTEGER,                      -- unix time the paid period ends
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
    comp               INTEGER NOT NULL DEFAULT 0    -- complimentary Pro, set by the owner (admin.py)
);
CREATE TABLE IF NOT EXISTS notes (                   -- the owner's preview feedback (private mode)
    id         INTEGER PRIMARY KEY,
    created_at INTEGER NOT NULL,
    page       TEXT NOT NULL,
    viewport   TEXT NOT NULL,
    text       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stripe_events (            -- each webhook is applied once
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL,
    received_at INTEGER NOT NULL
);
"""


class AccountError(Exception):
    """A problem the visitor can fix, with an HTTP status and a human message."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


# --------------------------------------------------------------------------- database
_ready: set[str] = set()
_ready_lock = threading.Lock()


def db_path() -> Path:
    return Path(os.environ.get("LAPZERO_DB") or DEFAULT_DB_PATH)


def connect() -> sqlite3.Connection:
    """Open the database, creating the file and tables the first time."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)   # autocommit; explicit BEGIN when needed
    conn.row_factory = sqlite3.Row
    key = str(path.resolve())
    if key not in _ready:
        with _ready_lock:
            conn.execute("PRAGMA journal_mode=WAL")   # readers never block the writer
            conn.executescript(SCHEMA)
            _migrate(conn)
            _ready.add(key)
    return conn


# Columns added after the first release. A database made by an older version gets
# them on first open, so an upgrade never needs a manual step (a "migration").
MIGRATIONS = {"comp": "ALTER TABLE users ADD COLUMN comp INTEGER NOT NULL DEFAULT 0"}


def _migrate(conn: sqlite3.Connection) -> None:
    have = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    for col, sql in MIGRATIONS.items():
        if col not in have:
            conn.execute(sql)


def _one(sql: str, args: tuple = ()) -> dict | None:
    c = connect()
    try:
        row = c.execute(sql, args).fetchone()
    finally:
        c.close()
    return dict(row) if row else None


def _run(sql: str, args: tuple = ()) -> int:
    c = connect()
    try:
        return c.execute(sql, args).rowcount
    finally:
        c.close()


# --------------------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SCRYPT_SALT_BYTES)
    key = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                         dklen=SCRYPT_KEY_BYTES)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, key = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                             p=int(p), dklen=len(bytes.fromhex(key)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), key)   # constant time: no timing hints


# A hash of a random password, checked when an email isn't registered, so a wrong
# email takes as long as a wrong password and sign-in can't be used to probe emails.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def normalize_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not e or len(e) > EMAIL_MAX_LENGTH or not EMAIL_RE.match(e):
        raise AccountError(400, "Please enter a valid email address.")
    return e


def check_password_rules(password: str) -> None:
    if len(password or "") < PASSWORD_MIN_LENGTH:
        raise AccountError(400, f"Use a password of at least {PASSWORD_MIN_LENGTH} characters.")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise AccountError(400, f"Passwords can be at most {PASSWORD_MAX_LENGTH} characters.")


# --------------------------------------------------------------------------- rate limit
class RateLimiter:
    """Counts failed sign-ins per key (an email or an IP) in a sliding time window."""

    def __init__(self, limit: int = LOGIN_MAX_FAILS, window: float = LOGIN_WINDOW_S):
        self.limit, self.window = limit, window
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        self._hits[key] = hits
        return hits

    def blocked(self, *keys: str) -> bool:
        now = time.time()
        with self._lock:
            return any(len(self._recent(k, now)) >= self.limit for k in keys)

    def fail(self, *keys: str) -> None:
        now = time.time()
        with self._lock:
            if len(self._hits) > LIMITER_MAX_KEYS:          # drop keys with no recent hits
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < self.window}
            for k in keys:
                self._recent(k, now).append(now)

    def clear(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._hits.pop(k, None)


login_limiter = RateLimiter()
signup_limiter = RateLimiter(SIGNUP_MAX_PER_IP, SIGNUP_WINDOW_S)


# --------------------------------------------------------------------------- users
def create_user(email: str, password: str, ip: str = "") -> dict:
    e = normalize_email(email)
    check_password_rules(password)
    if ip and signup_limiter.blocked(f"ip:{ip}"):
        raise AccountError(429, "Too many new accounts from this network. Please try again in an hour.")
    if ip:
        signup_limiter.fail(f"ip:{ip}")
    try:
        _run("INSERT INTO users (email, pw_hash, created_at) VALUES (?, ?, ?)",
             (e, hash_password(password), int(time.time())))
    except sqlite3.IntegrityError:
        raise AccountError(409, "An account with that email already exists. Sign in instead.") from None
    return get_by_email(e)


def get_user(uid: int) -> dict | None:
    return _one("SELECT * FROM users WHERE id = ?", (uid,))


def get_by_email(email: str) -> dict | None:
    return _one("SELECT * FROM users WHERE email = ?", ((email or "").strip().lower(),))


def get_by_customer(customer_id: str) -> dict | None:
    return _one("SELECT * FROM users WHERE stripe_customer = ?", (customer_id,))


def authenticate(email: str, password: str, ip: str = "") -> dict:
    e = (email or "").strip().lower()
    keys = (f"email:{e}", f"ip:{ip}")
    if login_limiter.blocked(*keys):
        raise AccountError(429, "Too many sign-in attempts. Please wait 15 minutes and try again.")
    user = get_by_email(e) if e else None
    ok = verify_password(password or "", user["pw_hash"] if user else _DUMMY_HASH)
    if not (user and ok):
        login_limiter.fail(*keys)
        raise AccountError(401, "That email and password don't match an account.")
    login_limiter.clear(f"email:{e}")
    return user


def change_password(uid: int, current: str, new: str) -> dict:
    """Change a password (the current one is required) and sign out every other device."""
    user = get_user(uid)
    if not user or not verify_password(current or "", user["pw_hash"]):
        raise AccountError(401, "Your current password isn't right.")
    check_password_rules(new)
    _run("UPDATE users SET pw_hash = ?, session_epoch = session_epoch + 1 WHERE id = ?",
         (hash_password(new), uid))
    return get_user(uid)


def set_password(email: str, new: str) -> None:
    """Owner-only reset (admin.py): no current password needed; signs out every device."""
    check_password_rules(new)
    if not _run("UPDATE users SET pw_hash = ?, session_epoch = session_epoch + 1 WHERE email = ?",
                (hash_password(new), (email or "").strip().lower())):
        raise AccountError(404, f"No account for {email}.")


def set_comp(email: str, on: bool) -> None:
    if not _run("UPDATE users SET comp = ? WHERE email = ?", (int(on), (email or "").strip().lower())):
        raise AccountError(404, f"No account for {email}.")


def stats() -> dict:
    c = connect()
    try:
        row = c.execute(f"""SELECT COUNT(*) AS accounts,
            SUM(sub_status IN ({",".join("?" * len(PRO_STATUSES))})) AS paying,
            SUM(comp) AS complimentary FROM users""", PRO_STATUSES).fetchone()
    finally:
        c.close()
    return {k: int(row[k] or 0) for k in ("accounts", "paying", "complimentary")}


# --------------------------------------------------------------------------- preview notes
def add_note(page: str, viewport: str, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise AccountError(400, "Write what you'd like changed first.")
    if len(text) > NOTE_MAX_LENGTH:
        raise AccountError(400, f"Keep a note under {NOTE_MAX_LENGTH} characters, or split it in two.")
    if _one("SELECT COUNT(*) AS n FROM notes")["n"] >= NOTES_MAX:
        raise AccountError(409, "That's a lot of notes. Copy them for Claude and clear some first.")
    _run("INSERT INTO notes (created_at, page, viewport, text) VALUES (?, ?, ?, ?)",
         (int(time.time()), (page or "#/")[:300], (viewport or "")[:40], text))
    return list_notes()[-1]


def list_notes() -> list[dict]:
    c = connect()
    try:
        return [dict(r) for r in c.execute("SELECT * FROM notes ORDER BY id")]
    finally:
        c.close()


def delete_note(note_id: int | None = None) -> None:
    """Delete one note, or all of them when ``note_id`` is None."""
    _run("DELETE FROM notes" + (" WHERE id = ?" if note_id is not None else ""),
         (note_id,) if note_id is not None else ())


def sign_out_everywhere(uid: int) -> None:
    _run("UPDATE users SET session_epoch = session_epoch + 1 WHERE id = ?", (uid,))


def delete_user(uid: int) -> None:
    _run("DELETE FROM users WHERE id = ?", (uid,))


# --------------------------------------------------------------------------- Pro
def is_pro(user: dict | None) -> bool:
    """Paying (per Stripe) or given Pro by the owner. Never decided by an email address
    alone: emails aren't verified, so anyone could sign up with someone else's."""
    if not user:
        return False
    return user.get("sub_status") in PRO_STATUSES or bool(user.get("comp"))


def public(user: dict | None) -> dict:
    """What the browser may know about the signed-in visitor."""
    if not user:
        return {"signed_in": False, "pro": False}
    return {
        "signed_in": True, "email": user["email"], "pro": is_pro(user),
        "complimentary": bool(user.get("comp")) and user.get("sub_status") not in PRO_STATUSES,
        "subscription": {
            "status": user.get("sub_status"), "interval": user.get("sub_interval"),
            "period_end": user.get("current_period_end"),
            "cancel_at_period_end": bool(user.get("cancel_at_period_end")),
            "has_billing": bool(user.get("stripe_customer")),
        },
    }


def set_customer(uid: int, customer_id: str) -> None:
    _run("UPDATE users SET stripe_customer = ? WHERE id = ?", (customer_id, uid))


def set_subscription(customer_id: str, sub_id: str | None, status: str | None,
                     interval: str | None, period_end: int | None, cancel_at_end: bool) -> bool:
    """Record Stripe's view of a subscription. Returns False if no user has that customer."""
    n = _run("""UPDATE users SET sub_id = ?, sub_status = ?, sub_interval = ?,
                current_period_end = ?, cancel_at_period_end = ? WHERE stripe_customer = ?""",
             (sub_id, status, interval, period_end, int(bool(cancel_at_end)), customer_id))
    return n > 0


def record_event(event_id: str, kind: str) -> bool:
    """True the first time an event id is seen; False for a repeat delivery."""
    try:
        _run("INSERT INTO stripe_events (id, type, received_at) VALUES (?, ?, ?)",
             (event_id, kind, int(time.time())))
        return True
    except sqlite3.IntegrityError:
        return False


def forget_event(event_id: str) -> None:
    """Undo record_event when handling failed, so Stripe's retry is processed."""
    _run("DELETE FROM stripe_events WHERE id = ?", (event_id,))


# --------------------------------------------------------------------------- sessions
_fallback_secret = secrets.token_bytes(32)
_warned = False


def _secret() -> bytes:
    global _warned
    s = os.environ.get("LAPZERO_SECRET", "")
    if s:
        return s.encode()
    if not _warned:
        log.warning("LAPZERO_SECRET is not set: using a temporary key, so everyone is "
                    "signed out when the server restarts. Set it in production.")
        _warned = True
    return _fallback_secret


def _sign(msg: str) -> str:
    mac = hmac.new(_secret(), msg.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def make_token(user: dict, now: float | None = None) -> str:
    expires = int((now or time.time()) + SESSION_DAYS * 86400)
    msg = f"{user['id']}.{user['session_epoch']}.{expires}"
    return f"{msg}.{_sign(msg)}"


def user_from_token(token: str | None, now: float | None = None) -> dict | None:
    """The user a session cookie belongs to, or None if it's missing, forged or expired."""
    try:
        uid, epoch, expires, sig = (token or "").split(".")
        msg = f"{uid}.{epoch}.{expires}"
        if not hmac.compare_digest(sig, _sign(msg)) or int(expires) < (now or time.time()):
            return None
        user = get_user(int(uid))
    except ValueError:
        return None
    if not user or user["session_epoch"] != int(epoch):
        return None
    return user
