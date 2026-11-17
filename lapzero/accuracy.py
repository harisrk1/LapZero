"""The Accuracy Record: how good is Lap Zero, misses included.

For each race:
- **lap-time RMSE** on laps the model never saw (fit on laps <= 60% of the race,
  test on the rest). This is a *train/test split*: judging a model on data it was
  fitted on flatters it, so we hold the end of the race back.
- **pit-window hit rate:** % of real green-flag first stops that fell inside the
  predicted window (the locked pre-race prediction when there is one, otherwise
  the race model's window, labelled as hindsight).
- **simulator validation:** order correlation and time MAE (from sim.py).
- **Where we got it wrong:** the 3 biggest misses and a likely reason.

Never hide bad results. Honesty is the selling point.
"""

from __future__ import annotations

import argparse
import json

import numpy as np

from .config import ACCURACY_TRAIN_FRACTION, DEMO_YEAR, DRY_COMPOUNDS, PREDICTIONS_DIR, WRONG_LIST_SIZE
from .data import RaceData, load_race, schedule
from .model import clean_laps, fit_tyre_model, model_for
from .sim import validate
from .strategy import Start, real_plan, search


def lap_time_rmse(race: RaceData) -> dict:
    cut = int(race.total_laps * ACCURACY_TRAIN_FRACTION)
    m = fit_tyre_model(race, upto_lap=cut)
    test = clean_laps(race.laps)
    test = test[(test["lap"] > cut) & test["compound"].isin(DRY_COMPOUNDS)]
    if test.empty:
        return {"rmse": None, "train_laps": cut, "test_laps": 0, "by_driver": {}}
    pred = np.array([float(m.predict_lap(r.driver, r.compound, r.tyre_age, r.lap)) for r in test.itertuples()])
    err = pred - test["time_s"].to_numpy()
    by = {}
    for d, e in zip(test["driver"], err):
        by.setdefault(d, []).append(e)
    return {
        "rmse": round(float(np.sqrt(np.mean(err ** 2))), 3),
        "bias": round(float(np.mean(err)), 3),
        "train_laps": cut, "test_laps": int(len(test)),
        "by_driver": {d: round(float(np.mean(v)), 3) for d, v in by.items()},
    }


def _predicted_windows(race: RaceData) -> tuple[dict[str, tuple[int, int]], str]:
    """First-stop window per driver: from a locked prediction if one exists."""
    path = PREDICTIONS_DIR / f"{race.meta['year']}_{race.meta['round']}.json"
    if path.exists():
        pred = json.loads(path.read_text())
        team_w = {t: tuple(v["first_window"]) for t, v in pred.get("teams", {}).items() if v.get("first_window")}
        out = {d: team_w[drv.team] for d, drv in race.drivers.items() if drv.team in team_w}
        if out:
            return out, "locked pre-race prediction"
    m = model_for(race)
    out = {}
    for d in race.drivers:
        rp = real_plan(race, d)
        if not rp.stops or rp.compounds[0] not in DRY_COMPOUNDS:
            continue
        plans, _ = search(m, d, Start())
        same = [p for p in plans if p.compounds[:2] == rp.compounds[:2] and p.windows]
        if same:
            out[d] = same[0].windows[0]
    return out, "race model (hindsight)"


def pit_window_hits(race: RaceData) -> dict:
    windows, source = _predicted_windows(race)
    rows = []
    for d, (lo, hi) in windows.items():
        rp = real_plan(race, d)
        if not rp.stops:
            continue
        first = rp.stops[0]
        if race.neutralised(first) or race.neutralised(first + 1):
            continue                               # green-flag stops only
        miss = 0 if lo <= first <= hi else (lo - first if first < lo else first - hi)
        rows.append({"driver": d, "stop": first, "window": [lo, hi], "hit": miss == 0, "laps_off": miss})
    hits = sum(r["hit"] for r in rows)
    return {"hit_rate": round(hits / len(rows), 3) if rows else None, "stops": len(rows),
            "source": source, "detail": rows}


def _reason_for_sim_miss(race: RaceData, driver: str, err: int) -> str:
    rp = real_plan(race, driver)
    sc_stop = any(race.neutralised(s) for s in rp.stops)
    if sc_stop:
        return "stopped under the safety car: gaps behind the SC are hard to model exactly"
    if len(rp.stops) >= 2:
        return "a two-stop race spends more time in traffic, which the model simplifies"
    return ("real pace on the day was " + ("better" if err > 0 else "worse")
            + " than the tyre model's average for this driver")


def wrong_list(race: RaceData, lap_rmse: dict, hits: dict, sim: dict) -> list[dict]:
    """The biggest misses, worst first, each with a likely reason."""
    misses = []
    for d, e in sim.get("position_errors", {}).items():
        if e:
            misses.append({"kind": "finishing position", "driver": d, "severity": abs(e) / 2,
                           "what": f"Simulator had {d} {abs(e)} place{'s' if abs(e) > 1 else ''} "
                                   f"{'too low' if e > 0 else 'too high'}",
                           "why": _reason_for_sim_miss(race, d, e)})
    for r in hits.get("detail", []):
        if not r["hit"]:
            early = r["stop"] < r["window"][0]
            misses.append({"kind": "pit window", "driver": r["driver"], "severity": r["laps_off"] / 3,
                           "what": f"{r['driver']} stopped on lap {r['stop']}, {r['laps_off']} laps "
                                   f"{'before' if early else 'after'} our window L{r['window'][0]}–{r['window'][1]}",
                           "why": "reacting to a rival (undercut or cover)" if early
                           else "extended the stint, likely for track position or to avoid traffic"})
    for d, e in lap_rmse.get("by_driver", {}).items():
        if abs(e) > 0.4:
            misses.append({"kind": "lap time", "driver": d, "severity": abs(e) / 0.3,
                           "what": f"{d}'s late-race laps were {abs(e):.2f}s/lap "
                                   f"{'faster' if e > 0 else 'slower'} than predicted",
                           "why": "tyre wear or pace changed after the training laps (60% mark)"})
    misses.sort(key=lambda m: -m["severity"])
    for m in misses:
        m["severity"] = round(m["severity"], 2)
    return misses[:WRONG_LIST_SIZE]


def _prediction_score(race: RaceData) -> dict | None:
    from .predict import load_prediction, score
    rec = load_prediction(race.meta["year"], race.meta["round"])
    if rec is None:
        return None
    sc = score(rec["prediction"], race)
    return {"kind": "backtest" if rec["prediction"].get("backtest") else "locked",
            "verified": rec["verified"], "sha256": rec["sha256"],
            "stop_count_accuracy": sc["stop_count_accuracy"], "mean_pit_lap_error": sc["mean_pit_lap_error"]}


def race_accuracy(race: RaceData) -> dict:
    lap = lap_time_rmse(race)
    hits = pit_window_hits(race)
    sim = validate(race)
    return {
        "year": race.meta["year"], "round": race.meta["round"], "event": race.meta["event"],
        "lap_time": {k: v for k, v in lap.items() if k != "by_driver"},
        "pit_window": {k: v for k, v in hits.items() if k != "detail"},
        "pit_window_detail": hits["detail"],
        "simulator": {k: sim[k] for k in ("order_correlation", "time_mae", "finishers", "overtake_delta")},
        "predictions": _prediction_score(race),
        "wrong": wrong_list(race, lap, hits, sim),
    }


def summary_sentence(rec: dict) -> str:
    parts = []
    if rec.get("lap_rmse") is not None:
        parts.append(f"predicts unseen lap times to within {rec['lap_rmse']:.2f} s (RMSE)")
    if rec.get("pit_window_hit_rate") is not None:
        parts.append(f"gets {rec['pit_window_hit_rate'] * 100:.0f}% of real first stops inside its pit window")
    if rec.get("order_correlation") is not None:
        parts.append(f"reproduces finishing orders with {rec['order_correlation']:.2f} rank correlation")
    n = rec.get("races", 0)
    if not parts:
        return "No races scored yet."
    body = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", and " + parts[-1]
    return f"Across {n} race{'s' if n != 1 else ''}, Lap Zero {body}."


def season_accuracy(year: int) -> dict:
    races = []
    for r in schedule(year):
        try:
            races.append(race_accuracy(load_race(year, r["round"])))
        except LookupError:
            continue
    def mean(key, sub):
        vals = [x[key][sub] for x in races if x[key][sub] is not None]
        return round(float(np.mean(vals)), 3) if vals else None
    total_stops = sum(x["pit_window"]["stops"] for x in races)
    total_hits = sum(round((x["pit_window"]["hit_rate"] or 0) * x["pit_window"]["stops"]) for x in races)
    rec = {
        "year": year, "races": len(races),
        "lap_rmse": mean("lap_time", "rmse"),
        "pit_window_hit_rate": round(total_hits / total_stops, 3) if total_stops else None,
        "order_correlation": mean("simulator", "order_correlation"),
        "time_mae": mean("simulator", "time_mae"),
    }
    all_wrong = [w | {"race": x["event"]} for x in races for w in x["wrong"]]
    all_wrong.sort(key=lambda w: -w["severity"])
    rec["wrong"] = all_wrong[:WRONG_LIST_SIZE]
    rec["summary"] = summary_sentence(rec)
    rec["by_race"] = races
    return rec


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Print the Accuracy Record.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    a = p.parse_args(argv)
    rec = season_accuracy(DEMO_YEAR if a.demo else a.year)
    for r in rec["by_race"]:
        print(f"\n{r['event']}")
        print(f"  lap-time RMSE (unseen laps): {r['lap_time']['rmse']} s on {r['lap_time']['test_laps']} laps")
        pw = r["pit_window"]
        print(f"  pit-window hit rate: {pw['hit_rate']} over {pw['stops']} green first stops ({pw['source']})")
        s = r["simulator"]
        print(f"  simulator: order correlation {s['order_correlation']}, time MAE {s['time_mae']} s")
        if r["predictions"]:
            pr = r["predictions"]
            print(f"  pre-race prediction ({pr['kind']}): stop count right {pr['stop_count_accuracy']}, "
                  f"first-stop error {pr['mean_pit_lap_error']} laps")
        for w in r["wrong"]:
            print(f"  WRONG: {w['what']}. Likely: {w['why']}.")
    print("\n" + rec["summary"])


if __name__ == "__main__":
    main()
