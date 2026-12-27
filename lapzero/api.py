"""Lap Zero's web API (FastAPI) and static file server.

A REST API is a set of URLs that return data (here JSON) instead of web pages:
the browser dashboard calls ``/api/race?year=0&round=1`` and draws the answer.

Published JSON (from ``pipeline.py``) is served first. Anything not published
is computed on request and cached in memory. Errors come back as JSON with a
human-readable ``error`` message, never a stack trace.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from . import radio
from .accuracy import race_accuracy, season_accuracy
from .config import (DEMO_YEAR, FOOTER_DISCLAIMER, GZIP_MIN_BYTES, PUBLISHED_DIR,
                     STATIC_ASSET_MAX_AGE, WEB_DIR)
from .data import DataUnavailable, load_race, schedule as load_schedule
from .pipeline import clean, presets_json, race_json, strategies_json
from .predict import load_prediction, score
from .strategy import live_call, simulate as simulate_plan
from .verdicts import race_verdicts, season_table
from .whatif import WhatIfError, parse_change, run as run_whatif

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


class FriendlyError(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


@app.exception_handler(FriendlyError)
async def _friendly(_: Request, exc: FriendlyError):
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


# --------------------------------------------------------------------------- endpoints
@app.get("/api/config")
def config():
    return {"default_year": int(os.environ.get("LAPZERO_DEFAULT_YEAR", DEMO_YEAR)),
            "demo_year": DEMO_YEAR, "disclaimer": FOOTER_DISCLAIMER}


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
    changes: list[Change]
    mc: bool = False


@app.post("/api/whatif")
def whatif(body: WhatIfBody):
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
def verdicts_season(year: int = DEMO_YEAR):
    s = _published(year, None, "season")
    return s["verdicts"] if s else clean(season_table(year))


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
