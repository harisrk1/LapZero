"""Publish everything for a race as static JSON.

    python -m lapzero.pipeline --year 2026 --round 20
    python -m lapzero.pipeline --demo          # every demo round + season files

Writes ``published/{year}/{round}/``:
    race.json            meta, drivers, laps (columnar), stints, track status, model summary
    strategies.json      optimizer plans, best per stop count, each driver's real plan
    verdicts.json        every graded decision + team cards
    whatif_presets.json  the 3 most interesting what-ifs (full results)
    accuracy.json        this race's Accuracy Record
and ``published/{year}/season.json`` (verdict table + accuracy record).

Running it twice gives byte-identical files: keys are sorted, floats rounded,
every random number comes from a fixed seed, and nothing contains the time of the run.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .accuracy import race_accuracy, season_accuracy
from .config import DEMO_YEAR, PUBLISHED_DIR
from .data import RaceData, load_race, schedule
from .model import model_for
from .sim import estimate_overtake_delta
from .strategy import Start, best_by_stops, optimize, plan_time, real_plan, search
from .verdicts import race_verdicts, season_table
from .whatif import parse_change, presets, run

FLOAT_DIGITS = 4


def clean(x):
    """JSON-safe and stable: numpy -> python, floats rounded, NaN -> None, sets sorted."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (set, frozenset)):
        return sorted(clean(v) for v in x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        f = float(x)
        return None if not math.isfinite(f) else round(f, FLOAT_DIGITS)
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.ndarray):
        return clean(x.tolist())
    return x


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(data), sort_keys=True, indent=1, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------- builders
def race_json(race: RaceData) -> dict:
    laps = race.laps.sort_values(["lap", "end_time_s"])
    cols = {c: laps[c].tolist() for c in ("driver", "lap", "time_s", "end_time_s", "compound",
                                           "tyre_age", "stint", "pit_in", "pit_out")}
    cols["position"] = [int(p) if p == p else None for p in laps["position"]]
    stints = {}
    for d, g in race.laps.groupby("driver"):
        stints[d] = [{"stint": int(s), "compound": str(x["compound"].iloc[0]),
                      "from": int(x["lap"].min()), "to": int(x["lap"].max())} for s, x in g.groupby("stint")]
    od, passes = estimate_overtake_delta(race)
    return {
        "meta": race.meta,
        "drivers": [{"code": d.code, "name": d.name, "team": d.team, "color": d.color, "grid": d.grid,
                     "finish": d.finish_pos, "status": d.status}
                    for d in sorted(race.drivers.values(), key=lambda d: (d.finish_pos or 99, d.code))],
        "laps": cols,
        "stints": stints,
        "track_status": {str(k): v for k, v in sorted(race.track_status_by_lap.items())},
        "model": model_for(race).summary(),
        "overtake_delta": {"value": od, "passes_seen": passes},
    }


def strategies_json(race: RaceData) -> dict:
    m = model_for(race)
    plans = optimize(race, model=m)
    allp, curve = search(m, None, Start())
    best = allp[0].total_time if allp else 0.0
    real = {}
    for d in race.drivers:
        rp = real_plan(race, d)
        if rp.stops or len(race.driver_laps(d)):
            real[d] = {"label": rp.label, "compounds": list(rp.compounds), "stops": list(rp.stops),
                       "model_delta": plan_time(m, None, rp.compounds, rp.stops) - best}
    return {
        "plans": [p.to_dict() for p in plans],
        "best_by_stops": {str(k): v.to_dict() for k, v in sorted(best_by_stops(allp).items())},
        "first_stop_curve": {str(k): v - best for k, v in curve.items()},
        "real": real,
    }


def presets_json(race: RaceData) -> list[dict]:
    out = []
    for p in presets(race):
        full = run(race, [parse_change(p["change"], p["driver"])])
        out.append(p | {"result": full})
    return out


def publish(year: int, rnd: int, root: Path = PUBLISHED_DIR) -> dict[str, Path]:
    race = load_race(year, rnd)
    folder = root / str(year) / str(rnd)
    files = {
        "race": race_json(race),
        "strategies": strategies_json(race),
        "verdicts": race_verdicts(race),
        "whatif_presets": presets_json(race),
        "accuracy": race_accuracy(race),
    }
    paths = {}
    for name, data in files.items():
        paths[name] = folder / f"{name}.json"
        write(paths[name], data)
    return paths


def publish_season(year: int, root: Path = PUBLISHED_DIR) -> Path:
    path = root / str(year) / "season.json"
    write(path, {"verdicts": season_table(year), "accuracy": season_accuracy(year),
                 "schedule": schedule(year)})
    return path


def latest_finished_round(year: int, now: datetime | None = None) -> int | None:
    """Last round whose race day is at least a day ago (timing data needs time to appear)."""
    now = now or datetime.now(timezone.utc)
    done = [r["round"] for r in schedule(year)
            if datetime.fromisoformat(r["date"]).replace(tzinfo=timezone.utc) + timedelta(days=1) <= now]
    return max(done) if done else None


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Publish all JSON for a race.")
    p.add_argument("--demo", action="store_true", help="publish every demo round and the demo season")
    p.add_argument("--year", type=int)
    p.add_argument("--round", type=int)
    p.add_argument("--latest", action="store_true", help="the most recent race that has finished (for automation)")
    a = p.parse_args(argv)
    if a.demo:
        jobs = [(DEMO_YEAR, r["round"]) for r in schedule(DEMO_YEAR)]
    elif a.latest:
        year = a.year or datetime.now(timezone.utc).year
        rnd = latest_finished_round(year)
        if rnd is None:
            print(f"No finished {year} race yet.")
            return
        jobs = [(year, rnd)]
    elif a.year and a.round:
        jobs = [(a.year, a.round)]
    else:
        p.error("give --demo, --latest, or --year and --round")
    for year, rnd in jobs:
        t0 = time.perf_counter()
        try:
            paths = publish(year, rnd)
        except LookupError as exc:
            print(f"{year} R{rnd}: skipped. {exc}")
            continue
        print(f"{year} R{rnd}: wrote {len(paths)} files to {paths['race'].parent} in {time.perf_counter() - t0:.0f}s")
    year = jobs[0][0]
    print(f"season: {publish_season(year)}")


if __name__ == "__main__":
    main()
