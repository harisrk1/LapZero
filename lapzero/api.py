"""Lap Zero's web API (FastAPI) and static file server.

A REST API is a set of URLs that return data (here JSON) instead of web pages:
the browser dashboard calls ``/api/race?year=0&round=1`` and draws the answer.

Published JSON (from ``pipeline.py``) is served first. Anything not published
is computed on request and cached in memory. Errors come back as JSON with a
human-readable ``error`` message, never a stack trace.
"""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from . import accounts, billing, private, radio
from .accounts import AccountError
from .accuracy import race_accuracy, season_accuracy
from .config import (DEMO_YEAR, FOOTER_DISCLAIMER, GZIP_MIN_BYTES, PRO_PRICE_MONTHLY_USD,
                     PRO_PRICE_YEARLY_USD, PUBLISHED_DIR, SESSION_COOKIE, SESSION_DAYS,
                     STATIC_ASSET_MAX_AGE, WEB_DIR, WHATIF_MAX_CHANGES)
from .data import DataUnavailable, load_race, schedule as load_schedule
from .pipeline import clean, presets_json, race_json, strategies_json
from .predict import load_prediction, score
from .report import build as build_report
from .strategy import live_call, simulate as simulate_plan
from .verdicts import race_verdicts, season_table
from .whatif import WhatIfError, parse_change, run as run_whatif

log = logging.getLogger("lapzero.api")

app = FastAPI(title="Lap Zero API", version="1.0.0",
              description="Strategy calls, verdicts, what-ifs, predictions and the accuracy record.")
# Compress responses (JSON, JS, CSS): the 3D library shrinks from ~690 KB to ~170 KB.
app.add_middleware(GZipMiddleware, minimum_size=GZIP_MIN_BYTES)


@app.middleware("http")
async def cache_static_assets(request: Request, call_next):
    """Let browsers keep the vendored 3D library and the fonts: they only change with a release."""
    response = await call_next(request)
    if request.url.path.startswith(("/vendor/", "/fonts/")) and response.status_code == 200:
        response.headers["Cache-Control"] = f"public, max-age={STATIC_ASSET_MAX_AGE}"
    return response


UNSAFE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
WEBHOOK_PATH = "/api/billing/webhook"


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    """Block cross-site form posts (CSRF): a page on another site can make a visitor's
    browser POST here with their cookie, but the browser always says where it came from."""
    if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/") \
            and request.url.path != WEBHOOK_PATH:
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host", ""):
            return JSONResponse({"error": "Requests must come from Lap Zero's own pages."}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith(("/api/account", "/api/me", "/api/billing")):
        response.headers["Cache-Control"] = "no-store"     # never cache personal data
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")          # no hidden-frame click tricks
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.middleware("http")
async def private_gate(request: Request, call_next):
    """Private mode (LAPZERO_SITE_PASSWORD set): one password in front of the whole site.
    Registered last, so it runs first: nothing behind it is reachable without the cookie."""
    if not private.enabled():
        return await call_next(request)
    path = request.url.path
    if path == private.GATE_PATH and request.method == "POST":
        ip = f"gate:{request.client.host if request.client else ''}"
        form = parse_qs((await request.body()).decode(errors="ignore")[:4000])
        if accounts.login_limiter.blocked(ip):
            return HTMLResponse(private.page("Too many tries. Please wait 15 minutes."), status_code=429)
        attempt = form.get("password", [""])[0]
        if not private.check(attempt):
            accounts.login_limiter.fail(ip)
            return HTMLResponse(private.page("That password isn't right.", form.get("next", [""])[0]), status_code=401)
        res = RedirectResponse(private.next_url(form.get("next", [""])[0]), status_code=303)
        res.set_cookie(private.GATE_COOKIE, private.gate_token(), max_age=private.GATE_DAYS * 86400,
                       httponly=True, secure=_base_url(request).startswith("https://"), samesite="lax", path="/")
        return res
    if private.is_open(path) or private.unlocked(request.cookies.get(private.GATE_COOKIE)):
        response = await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"     # keep the preview out of search results
        return response
    if path.startswith("/api/"):
        return JSONResponse({"error": "This Lap Zero preview is private.", "code": "private"}, status_code=401)
    # The lock screen itself is a normal page (200); its noindex tags keep it out of search.
    return HTMLResponse(private.page(), headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


class FriendlyError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None):
        self.status, self.message, self.code = status, message, code


@app.exception_handler(FriendlyError)
async def _friendly(_: Request, exc: FriendlyError):
    body = {"error": exc.message}
    if exc.code:
        body["code"] = exc.code
    return JSONResponse(body, status_code=exc.status)


@app.exception_handler(Exception)
async def _unexpected(_: Request, exc: Exception):
    """A bug, not the visitor's fault: log the details, show a calm message."""
    log.exception("Unhandled error", exc_info=exc)
    return JSONResponse({"error": "Something went wrong on our side. Please try again in a minute."},
                        status_code=500)


@app.exception_handler(AccountError)
async def _account(_: Request, exc: AccountError):
    return JSONResponse({"error": exc.message}, status_code=exc.status)


@app.exception_handler(DataUnavailable)
async def _unavailable(_: Request, exc: DataUnavailable):
    return JSONResponse({"error": str(exc)}, status_code=404)


@app.exception_handler(WhatIfError)
async def _whatif(_: Request, exc: WhatIfError):
    return JSONResponse({"error": str(exc)}, status_code=400)


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(x) for x in first.get("loc", [])[1:]) or "request"
    return JSONResponse({"error": f"Check '{where}': {first.get('msg', 'invalid value')}."}, status_code=422)


@app.exception_handler(ValueError)
async def _value(_: Request, exc: ValueError):
    return JSONResponse({"error": str(exc)}, status_code=400)


# --------------------------------------------------------------------------- helpers
def _published(year: int, rnd: int | None, name: str):
    p = PUBLISHED_DIR / str(year) / (f"{rnd}/{name}.json" if rnd is not None else f"{name}.json")
    return json.loads(p.read_text()) if p.exists() else None


@lru_cache(maxsize=32)
def _race(year: int, rnd: int):
    try:
        return load_race(year, rnd)
    except LookupError as exc:
        if isinstance(exc, DataUnavailable):
            raise
        raise FriendlyError(404, str(exc) or "That race doesn't exist.") from exc


@lru_cache(maxsize=64)
def _computed(year: int, rnd: int, name: str):
    race = _race(year, rnd)
    builders = {"race": race_json, "strategies": strategies_json, "verdicts": race_verdicts,
                "whatif_presets": presets_json, "accuracy": race_accuracy}
    return clean(builders[name](race))


def _get(year: int, rnd: int, name: str):
    return _published(year, rnd, name) or _computed(year, rnd, name)


def _driver(race, code: str) -> str:
    code = (code or "").upper()
    if code not in race.drivers:
        raise FriendlyError(404, f"No driver {code!r} in this race.")
    return code


# --------------------------------------------------------------------------- accounts + Pro helpers
PRO_MESSAGE = "{what} is part of Lap Zero Pro."


def _user(request: Request) -> dict | None:
    return accounts.user_from_token(request.cookies.get(SESSION_COOKIE))


def _signed_in(request: Request) -> dict:
    user = _user(request)
    if not user:
        raise FriendlyError(401, "Please sign in first.", code="sign_in_required")
    return user


def _require_pro(request: Request, what: str) -> dict:
    user = _user(request)
    if not accounts.is_pro(user):
        raise FriendlyError(402, PRO_MESSAGE.format(what=what), code="pro_required")
    return user


def _base_url(request: Request) -> str:
    return (os.environ.get("LAPZERO_PUBLIC_URL") or str(request.base_url)).rstrip("/")


def _with_session(payload: dict, request: Request, user: dict | None) -> JSONResponse:
    """Answer with ``payload`` and set (or clear) the sign-in cookie."""
    res = JSONResponse(payload)
    if user is None:
        res.delete_cookie(SESSION_COOKIE, path="/")
    else:
        res.set_cookie(SESSION_COOKIE, accounts.make_token(user), max_age=SESSION_DAYS * 86400,
                       httponly=True,                                  # page scripts can't read it
                       secure=_base_url(request).startswith("https://"),
                       samesite="lax", path="/")
    return res


def _me(user: dict | None) -> dict:
    return {**accounts.public(user), "billing_ready": billing.ready(),
            "prices": {"month": PRO_PRICE_MONTHLY_USD, "year": PRO_PRICE_YEARLY_USD}}


class Credentials(BaseModel):
    email: str = Field(max_length=400)
    password: str = Field(max_length=400)


class PasswordOnly(BaseModel):
    password: str = Field(max_length=400)


class NewPassword(BaseModel):
    current: str = Field(max_length=400)
    new: str = Field(max_length=400)


class NoteBody(BaseModel):
    page: str = Field(default="#/", max_length=300)
    viewport: str = Field(default="", max_length=40)
    text: str = Field(max_length=4000)


class CheckoutBody(BaseModel):
    interval: str = "month"


# --------------------------------------------------------------------------- endpoints
@app.get("/api/config")
def config():
    return {"default_year": int(os.environ.get("LAPZERO_DEFAULT_YEAR", DEMO_YEAR)),
            "demo_year": DEMO_YEAR, "disclaimer": FOOTER_DISCLAIMER,
            "billing_ready": billing.ready(),
            "prices": {"month": PRO_PRICE_MONTHLY_USD, "year": PRO_PRICE_YEARLY_USD},
            "operator": os.environ.get("LAPZERO_OPERATOR", ""),
            "private": private.enabled(),
            "contact_email": os.environ.get("LAPZERO_CONTACT_EMAIL", "")}


@app.get("/api/me")
def me(request: Request):
    return _me(_user(request))


@app.post("/api/account/signup")
def signup(body: Credentials, request: Request):
    user = accounts.create_user(body.email, body.password, request.client.host if request.client else "")
    return _with_session(_me(user), request, user)


@app.post("/api/account/login")
def login(body: Credentials, request: Request):
    ip = request.client.host if request.client else ""
    user = accounts.authenticate(body.email, body.password, ip)
    return _with_session(_me(user), request, user)


@app.post("/api/account/logout")
def logout(request: Request):
    return _with_session(_me(None), request, None)


@app.post("/api/account/password")
def change_password(body: NewPassword, request: Request):
    user = accounts.change_password(_signed_in(request)["id"], body.current, body.new)
    return _with_session(_me(user), request, user)        # this device stays signed in


@app.post("/api/account/logout-all")
def logout_all(request: Request):
    accounts.sign_out_everywhere(_signed_in(request)["id"])
    return _with_session(_me(None), request, None)


@app.post("/api/account/delete")
def delete_account(body: PasswordOnly, request: Request):
    user = _signed_in(request)
    if not accounts.verify_password(body.password, user["pw_hash"]):
        raise FriendlyError(401, "That password isn't right.")
    billing.cancel_now(user)          # stop charging before the account disappears
    accounts.delete_user(user["id"])
    return _with_session(_me(None), request, None)


# Preview notes exist only in private mode, where the gate already limits who can reach them.
def _notes_on() -> None:
    if not private.enabled():
        raise FriendlyError(404, "Notes are only available in private preview mode.")


@app.get("/api/notes")
def notes_list():
    _notes_on()
    return {"notes": accounts.list_notes()}


@app.post("/api/notes")
def notes_add(body: NoteBody):
    _notes_on()
    return accounts.add_note(body.page, body.viewport, body.text)


@app.post("/api/notes/delete")
def notes_delete(body: dict):
    _notes_on()
    nid = body.get("id")
    accounts.delete_note(int(nid) if nid is not None else None)
    return {"notes": accounts.list_notes()}


@app.post("/api/billing/checkout")
def billing_checkout(body: CheckoutBody, request: Request):
    return {"url": billing.checkout_url(_signed_in(request), body.interval, _base_url(request))}


@app.post("/api/billing/portal")
def billing_portal(request: Request):
    return {"url": billing.portal_url(_signed_in(request), _base_url(request))}


@app.post("/api/billing/sync")
def billing_sync(request: Request):
    return _me(billing.sync_user(_signed_in(request)))


@app.post(WEBHOOK_PATH, include_in_schema=False)
async def billing_webhook(request: Request):
    payload = await request.body()           # the raw bytes: the signature covers them exactly
    return billing.handle_webhook(payload, request.headers.get("stripe-signature", ""))


@app.get("/api/schedule")
def schedule(year: int = Query(DEMO_YEAR, description="season; 0 = demo")):
    try:
        races = load_schedule(year)
    except DataUnavailable as exc:
        raise FriendlyError(404, str(exc)) from exc
    for r in races:
        folder = PUBLISHED_DIR / str(year) / str(r["round"])
        r["published"] = (folder / "race.json").exists()
        r["has_prediction"] = load_prediction(year, r["round"]) is not None
    return {"year": year, "races": races}


@app.get("/api/race")
def race(year: int = DEMO_YEAR, round: int = 1):  # noqa: A002 - matches the URL
    data = dict(_get(year, round, "race"))
    data["strategies"] = _get(year, round, "strategies")
    return data


@app.get("/api/call")
def call(year: int = DEMO_YEAR, round: int = 1, driver: str = "", lap: int = 1):  # noqa: A002
    r = _race(year, round)
    d = _driver(r, driver)
    c = _call_cached(year, round, d, max(0, min(lap, r.total_laps - 1)))
    return c


@lru_cache(maxsize=4096)
def _call_cached(year: int, rnd: int, driver: str, lap: int):
    r = _race(year, rnd)
    c = live_call(r, driver, lap)
    return clean(c | {"radio": radio.call(r, c)})


@app.get("/api/simulate")
def simulate(year: int = DEMO_YEAR, round: int = 1, plan: str = "", driver: str | None = None):  # noqa: A002
    r = _race(year, round)
    if not plan:
        raise FriendlyError(400, "Give a plan like M-H:24 or S-M-S:15,35.")
    return clean(simulate_plan(r, plan, _driver(r, driver) if driver else None))


class Change(BaseModel):
    driver: str
    change: str = Field(description="move:24>18, add:31:M, remove:31 or tyre:2:H")


class WhatIfBody(BaseModel):
    year: int = DEMO_YEAR
    round: int = 1
    changes: list[Change] = Field(min_length=1, max_length=WHATIF_MAX_CHANGES)
    mc: bool = False


@app.post("/api/whatif")
def whatif(body: WhatIfBody, request: Request):
    if body.mc:
        _require_pro(request, "Monte Carlo what-ifs")
    if len({c.driver.upper() for c in body.changes}) > 1:
        _require_pro(request, "Changing a rival's strategy too")
    r = _race(body.year, body.round)
    changes = [parse_change(c.change, _driver(r, c.driver)) for c in body.changes]
    return clean(run_whatif(r, changes, mc=body.mc))


@app.get("/api/whatif/presets")
def whatif_presets(year: int = DEMO_YEAR, round: int = 1):  # noqa: A002
    return _get(year, round, "whatif_presets")


@app.get("/api/verdicts")
def verdicts(year: int = DEMO_YEAR, round: int = 1):  # noqa: A002
    return _get(year, round, "verdicts")


@app.get("/api/verdicts/season")
def verdicts_season(request: Request, year: int = DEMO_YEAR):
    _require_pro(request, "The season verdict table")
    s = _published(year, None, "season")
    return s["verdicts"] if s else clean(season_table(year))


@app.get("/api/report")
def report(request: Request, year: int = DEMO_YEAR, round: int = 1):  # noqa: A002
    _require_pro(request, "The Strategy Report")
    meta = _get(year, round, "race")["meta"]
    return build_report(meta, _get(year, round, "verdicts"), _get(year, round, "whatif_presets"),
                        _get(year, round, "strategies"), _get(year, round, "accuracy"))


@app.get("/api/prediction")
def prediction(year: int = DEMO_YEAR, round: int = 1):  # noqa: A002
    rec = load_prediction(year, round)
    if rec is None:
        raise FriendlyError(404, "No prediction has been locked for this race yet.")
    out = dict(rec)
    try:
        out["score"] = score(rec["prediction"], _race(year, round))
    except (LookupError, FriendlyError):
        out["score"] = None                      # race not run yet
    return clean(out)


@app.get("/api/accuracy")
def accuracy(year: int = DEMO_YEAR):
    s = _published(year, None, "season")
    return s["accuracy"] if s else clean(season_accuracy(year))


@app.get("/api/home")
def home(year: int = DEMO_YEAR):
    """Latest published race card + the next race's prediction."""
    races = schedule(year)["races"]
    done = [r for r in races if r["published"]]
    card = None
    if done:
        last = done[-1]
        v = _get(year, last["round"], "verdicts")
        pr = _get(year, last["round"], "whatif_presets")
        acc = _get(year, last["round"], "accuracy")
        card = {"race": last, "worst_verdict": (v.get("worst") or [None])[0],
                "best_verdict": (v.get("best") or [None])[0],
                "top_whatif": pr[0] if pr else None, "prediction_score": acc.get("predictions")}
    upcoming = [r for r in races if not r["published"]]
    nxt = None
    if upcoming:
        rec = load_prediction(year, upcoming[0]["round"])
        nxt = {"race": upcoming[0], "prediction": clean(rec) if rec else None}
    return {"year": year, "latest": card, "next": nxt}


# --------------------------------------------------------------------------- static files
if PUBLISHED_DIR.exists():
    app.mount("/published", StaticFiles(directory=PUBLISHED_DIR), name="published")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(WEB_DIR) / "index.html")


if Path(WEB_DIR).exists():
    app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
