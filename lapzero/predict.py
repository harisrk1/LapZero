"""Pre-race predictions, locked and timestamped.

Before a race, we only have practice. Practice fuel loads are secret, so
absolute pace is unreliable, but *how fast lap times grow during a long run*
still shows tyre wear. So:

1. find **long runs**: >= 5 consecutive laps within 107% on one set of tyres;
2. fit each compound's wear slope from them, blended with priors (last year's
   race model at this circuit if there is one, else typical values);
3. run **Monte Carlo** (500 samples): draw wear, offsets and pit loss from their
   uncertainty, maybe add a safety car, and re-run the optimizer each time.
   How often each plan wins becomes its probability;
4. predict each team's plan from its own long-run wear;
5. **lock it**: save to ``predictions/{year}_{round}.json`` with a UTC timestamp
   and a SHA-256 hash, and refuse to overwrite once the race has started. The
   files are committed, so git history proves they weren't edited later.

A SHA-256 hash is a 64-character fingerprint of the file's content: change one
character and the hash changes completely, so anyone can check nothing was altered.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    CLEAN_LAP_MAX_RATIO, COMPOUND_PRIORS, DEFAULT_SC_PROBABILITY, DEMO_YEAR, DRY_COMPOUNDS,
    FUEL_EFFECT, LONG_RUN_MIN_LAPS, MIN_STINT, NO_SC_HISTORY_PROBABILITY, OFFSET_PRIOR_SE,
    PIT_LOSS_DEFAULT, PIT_LOSS_FACTOR_SC, PIT_LOSS_FLOOR, PIT_LOSS_PRIOR_SE, PREDICT_MAX_STOPS_MC,
    PREDICT_MC_RUNS, PREDICTIONS_DIR, PRIOR_LAPS, TEAM_WEAR_RANGE, TEAM_WEAR_SHRINK_RUNS,
)
from .data import DataUnavailable, PracticeData, RaceData, load_practice, load_race, schedule
from .model import CompoundFit, TyreModel, fit_tyre_model
from .strategy import Start, real_plan, search

BACKTEST_DIR = PREDICTIONS_DIR / "backtests"


class PredictionLocked(PermissionError):
    """Raised when trying to (re)write a prediction after the race has started."""


# --------------------------------------------------------------------------- long runs
def long_runs(practice: PracticeData) -> pd.DataFrame:
    """Practice laps that belong to a long run, with a ``run`` id column."""
    d = practice.laps
    d = d[~d["pit_in"] & ~d["pit_out"] & d["time_s"].notna() & d["compound"].isin(DRY_COMPOUNDS)].copy()
    if d.empty:
        return d.assign(run=pd.Series(dtype=int))
    best = d.groupby(["session", "driver"])["time_s"].transform("min")
    d = d[d["time_s"] <= CLEAN_LAP_MAX_RATIO * best]
    d = d.sort_values(["session", "driver", "stint", "lap"])
    # Consecutive laps on one set: a gap in lap numbers starts a new run.
    gap = d.groupby(["session", "driver", "stint"])["lap"].diff().fillna(1) != 1
    d["run"] = (gap | d[["session", "driver", "stint"]].ne(d[["session", "driver", "stint"]].shift()).any(axis=1)).cumsum()
    size = d.groupby("run")["lap"].transform("size")
    return d[size >= LONG_RUN_MIN_LAPS]


def fit_long_runs(runs: pd.DataFrame) -> dict:
    """Wear slope per compound (and per team) from long runs.

    Within a run, the car gets lighter by FUEL_EFFECT every lap, so lap times
    *fall* by that much on top of tyre wear. We fit each run's own intercept
    (its unknown fuel load and driver) plus one slope per compound, then add
    FUEL_EFFECT back to get pure tyre wear.
    """
    out = {"compounds": {}, "teams": {}}
    for c in DRY_COMPOUNDS:
        r = runs[runs["compound"] == c]
        if r["run"].nunique() < 1 or len(r) < LONG_RUN_MIN_LAPS:
            continue
        ids = sorted(r["run"].unique())
        X = np.column_stack([(r["run"] == i).to_numpy(float) for i in ids] + [r["tyre_age"].to_numpy(float)])
        y = r["time_s"].to_numpy()
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ coef
        dof = max(len(y) - X.shape[1], 1)
        cov = (resid @ resid / dof) * np.linalg.pinv(X.T @ X)
        out["compounds"][c] = {"b": float(coef[-1] + FUEL_EFFECT), "se_b": float(np.sqrt(cov[-1, -1])),
                               "laps": int(len(r)), "runs": len(ids)}
    # Team wear relative to the field (same compounds), as a multiplier.
    field = {c: v["b"] for c, v in out["compounds"].items()}
    for team, t in runs.groupby("team"):
        ratios = []
        for (c, run), g in t.groupby(["compound", "run"]):
            if c in field and field[c] > 0.005 and len(g) >= LONG_RUN_MIN_LAPS:
                slope = np.polyfit(g["tyre_age"], g["time_s"], 1)[0] + FUEL_EFFECT
                ratios.append(slope / field[c])
        if ratios:
            # Few runs = noisy, so shrink toward the field (1.0): with n runs the
            # team's own number gets weight n / (n + TEAM_WEAR_SHRINK_RUNS).
            raw = float(np.clip(np.median(ratios), *TEAM_WEAR_RANGE))
            n = len(ratios)
            out["teams"][team] = 1.0 + (raw - 1.0) * n / (n + TEAM_WEAR_SHRINK_RUNS)
    return out


# --------------------------------------------------------------------------- priors
def _previous_race(year: int, location: str) -> RaceData | None:
    """Last season's race at the same circuit, if it can be loaded."""
    if year == DEMO_YEAR:
        return None
    try:
        for r in schedule(year - 1):
            if r["location"].lower() == location.lower():
                return load_race(year - 1, r["round"])
    except LookupError:
        return None
    return None


def sc_probability(prev: RaceData | None) -> float:
    if prev is None:
        return DEFAULT_SC_PROBABILITY
    return 1.0 if any(s in ("SC", "VSC") for s in prev.track_status_by_lap.values()) else NO_SC_HISTORY_PROBABILITY


def build_model(total_laps: int, lr: dict, prev: RaceData | None) -> TyreModel:
    """Blend long-run wear with priors (last year's race model, else typical values)."""
    prior_model = fit_tyre_model(prev) if prev is not None else None
    comps = {}
    for c in DRY_COMPOUNDS:
        p = COMPOUND_PRIORS[c]
        if prior_model is not None and prior_model.compounds[c].fitted:
            pf = prior_model.compounds[c]
            ref_shift = COMPOUND_PRIORS[prior_model.reference]["offset"]
            off, b0, q0, ms = pf.offset + ref_shift, pf.b, pf.q, pf.max_stint
        else:
            off, b0, q0, ms = p["offset"], p["b"], p["q"], p["max_stint"]
        meas = lr["compounds"].get(c)
        if meas:
            n = meas["laps"]
            b = (n * meas["b"] + PRIOR_LAPS * b0) / (n + PRIOR_LAPS)
            se_b = meas["se_b"] * np.sqrt(n / (n + PRIOR_LAPS))
        else:
            b, se_b = b0, b0 * 0.3
        comps[c] = CompoundFit(off, max(b, 0.0), q0, OFFSET_PRIOR_SE, se_b, None, meas["laps"] if meas else 0,
                               ms, fitted=bool(meas), offset_fitted=False)
    pit = prior_model.pit_loss if prior_model is not None else PIT_LOSS_DEFAULT
    return TyreModel(total_laps, "SOFT", comps, {"": 90.0}, float("nan"), sum(c.laps for c in comps.values()),
                     0, pit, 0, None, notes=[])


# --------------------------------------------------------------------------- prediction
def _sample(model: TyreModel, rng: np.random.Generator) -> TyreModel:
    comps = {}
    for c, f in model.compounds.items():
        comps[c] = replace(f, offset=f.offset + rng.normal(0, f.se_offset or OFFSET_PRIOR_SE),
                           b=max(0.0, f.b + rng.normal(0, f.se_b or 0.01)))
    return replace(model, compounds=comps, pit_loss=max(PIT_LOSS_FLOOR, model.pit_loss + rng.normal(0, PIT_LOSS_PRIOR_SE)))


def _plan_key(p) -> str:
    return p.label


def predict(year: int, rnd: int, runs: int = PREDICT_MC_RUNS, seed: int = 2026) -> dict:
    """Build the prediction (no saving)."""
    practice = load_practice(year, rnd)
    meta = {**practice.meta}
    sched = {r["round"]: r for r in schedule(year)}.get(rnd, {})
    try:
        total = load_race(year, rnd).total_laps if year == DEMO_YEAR else None
    except DataUnavailable:
        total = None
    prev = _previous_race(year, sched.get("location", ""))
    total = total or (prev.total_laps if prev else 57)
    lr = fit_long_runs(long_runs(practice))
    model = build_model(total, lr, prev)
    p_sc = sc_probability(prev)

    best_plans, _ = search(model, None, Start())
    rng = np.random.default_rng(seed)
    wins: Counter = Counter()
    stops_by: dict[str, list] = {}
    for _ in range(runs):
        m = _sample(model, rng)
        loss = np.full(total + 1, m.pit_loss)
        if rng.random() < p_sc:                       # an SC somewhere: one cheap lap to pit on
            loss[int(rng.integers(MIN_STINT, total - MIN_STINT))] *= PIT_LOSS_FACTOR_SC
        plans, _ = search(m, None, Start(), pit_loss=loss, max_stops=PREDICT_MAX_STOPS_MC)
        if plans:
            wins[_plan_key(plans[0])] += 1
            stops_by.setdefault(_plan_key(plans[0]), []).append(plans[0].stops)
    top = [{"label": k, "probability": round(v / runs, 3),
            "typical_stops": [int(np.median([s[i] for s in stops_by[k]])) for i in range(len(stops_by[k][0]))]}
           for k, v in wins.most_common(4)]

    teams = {}
    team_names = sorted(set(practice.laps["team"]))
    for team in team_names:
        mult = lr["teams"].get(team, 1.0)
        tm = replace(model, compounds={c: replace(f, b=f.b * mult, q=f.q * mult) for c, f in model.compounds.items()})
        tp, _ = search(tm, None, Start())
        if tp:
            teams[team] = {"label": tp[0].label, "compounds": list(tp[0].compounds), "stops": list(tp[0].stops),
                           "n_stops": len(tp[0].stops), "first_window": list(tp[0].windows[0]) if tp[0].windows else None,
                           "wear_vs_field": round(mult, 3)}
    return {
        "year": year, "round": rnd, "event": sched.get("event", meta.get("event", "")),
        "race_start_utc": sched.get("race_start_utc"), "total_laps": total,
        "best": best_plans[0].to_dict() if best_plans else None,
        "alternatives": [p.to_dict() for p in best_plans[1:4]],
        "probabilities": top, "monte_carlo_runs": runs, "sc_probability": p_sc,
        "teams": teams,
        "inputs": {"long_runs": lr["compounds"], "prior": "last season's race here" if prev else "typical values",
                   "pit_loss": round(model.pit_loss, 2)},
    }


# --------------------------------------------------------------------------- locking
def _canonical(body: dict) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)


def fingerprint(body: dict) -> str:
    return hashlib.sha256(_canonical(body).encode()).hexdigest()


def _utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def path_for(year: int, rnd: int, backtest: bool = False) -> Path:
    return (BACKTEST_DIR if backtest else PREDICTIONS_DIR) / f"{year}_{rnd}.json"


def lock(year: int, rnd: int, now: datetime | None = None, backtest: bool = False, **kw) -> dict:
    """Predict and save with a timestamp and hash.

    A real (non-backtest) prediction can't be written once the race has started.
    A *backtest* is a prediction made after the fact from practice data only; it
    is saved separately and clearly labelled, never as a locked prediction.
    """
    now = now or datetime.now(timezone.utc)
    body = predict(year, rnd, **kw)
    start = body.get("race_start_utc")
    if not backtest and start:
        if now >= _utc(start):
            raise PredictionLocked(f"The {body['event']} has started ({start}). Predictions are locked "
                                   "and can't be created or changed after the start.")
    body["created_utc"] = now.isoformat()
    body["backtest"] = backtest
    record = {"prediction": body, "sha256": fingerprint(body)}
    p = path_for(year, rnd, backtest)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(record, indent=2, sort_keys=True, default=str))
    return record


def load_prediction(year: int, rnd: int) -> dict | None:
    """The locked prediction if there is one, else a labelled backtest, else None."""
    for bt in (False, True):
        p = path_for(year, rnd, bt)
        if p.exists():
            rec = json.loads(p.read_text())
            rec["verified"] = fingerprint(rec["prediction"]) == rec["sha256"]
            return rec
    return None


# --------------------------------------------------------------------------- scoring
def score(pred: dict, race: RaceData) -> dict:
    """Stop-count accuracy and mean first-stop error, per team, against the real race."""
    teams = {}
    hits = total = 0
    errs = []
    for team, tp in pred.get("teams", {}).items():
        drivers = [d for d, v in race.drivers.items() if v.team == team and v.status != "Retired"]
        rows = []
        for d in drivers:
            rp = real_plan(race, d)
            ok = len(rp.stops) == tp["n_stops"]
            err = abs(rp.stops[0] - tp["stops"][0]) if rp.stops and tp["stops"] else None
            hits += ok
            total += 1
            if err is not None:
                errs.append(err)
            rows.append({"driver": d, "real": list(rp.stops), "stop_count_ok": ok, "first_stop_error": err})
        if rows:
            e = [r["first_stop_error"] for r in rows if r["first_stop_error"] is not None]
            teams[team] = {"predicted": tp["label"], "predicted_stops": tp["stops"], "drivers": rows,
                           "mean_pit_lap_error": round(float(np.mean(e)), 1) if e else None}
    return {"stop_count_accuracy": round(hits / total, 3) if total else None,
            "mean_pit_lap_error": round(float(np.mean(errs)), 2) if errs else None, "teams": teams}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Make (and lock) a pre-race prediction.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=1)
    p.add_argument("--backtest", action="store_true", help="predict a past race from its practice only")
    p.add_argument("--next", action="store_true", help="lock the next upcoming race (for automation)")
    a = p.parse_args(argv)
    year = DEMO_YEAR if a.demo else a.year
    if a.next:
        year = a.year if a.year != DEMO_YEAR else datetime.now(timezone.utc).year
        upcoming = [r for r in schedule(year) if r.get("race_start_utc") is None
                    or _utc(r["race_start_utc"]) > pd.Timestamp.now(tz="UTC")]
        if not upcoming:
            print(f"No upcoming {year} race.")
            return
        a.round = upcoming[0]["round"]
    try:
        rec = lock(year, a.round, backtest=a.backtest or year == DEMO_YEAR)
    except PredictionLocked as exc:
        print(exc)
        return
    pr = rec["prediction"]
    print(f"{pr['event']}: {'BACKTEST' if pr['backtest'] else 'LOCKED'} prediction, sha256 {rec['sha256'][:16]}...")
    print(f"  best plan: {pr['best']['label']} stops {pr['best']['stops']}")
    for t in pr["probabilities"]:
        print(f"  {t['label']:<8} wins {t['probability'] * 100:4.1f}% of {pr['monte_carlo_runs']} runs, stops ~{t['typical_stops']}")
    try:
        sc = score(pr, load_race(year, a.round))
        print(f"  score: stop count right {sc['stop_count_accuracy'] * 100:.0f}%, "
              f"mean first-stop error {sc['mean_pit_lap_error']} laps")
    except LookupError:
        print("  (race not run yet: no score)")


if __name__ == "__main__":
    main()
