"""Strategy engine: race-start optimizer and pit windows.

A *plan* is a sequence of compounds plus the laps you pit on, e.g. M-H
stopping on lap 24. Its race time is

    sum over laps of (driver pace + fuel)          <- same for every plan
  + sum over stints of stint_cost(compound, ...)   <- closed form, Phase 2
  + pit loss for each stop

Because each stint costs O(1), we can score every 1- and 2-stop plan
exactly, and 3-stop plans on a 2-lap grid, as numpy arrays, in well under a
second. A plan's **pit window** is the range of laps for each stop that keeps
the plan within +1.0 s of its own best version.

Run ``python -m lapzero.strategy --demo`` to compare the optimizer with what
the top 5 finishers actually did.
"""

from __future__ import annotations

import argparse
import itertools
import time
from dataclasses import dataclass, field

import numpy as np

from .config import (
    COMPOUND_LETTER, DEMO_YEAR, DRY_COMPOUNDS, FUEL_EFFECT, LIVE_LOOKAHEAD, LOW_CONFIDENCE_DELTA,
    MAX_STOPS, MEDIUM_CONFIDENCE_DELTA, MIN_STINT, OUTLAP_PENALTY, PIT_WINDOW_TOLERANCE,
    THREE_STOP_GRID, TOP_PLANS,
)
from .data import RaceData, load_race
from .model import TyreModel, model_for


@dataclass
class Plan:
    compounds: tuple[str, ...]
    stops: tuple[int, ...]               # pit-in laps
    total_time: float                    # predicted time for the laps covered (s)
    delta: float = 0.0                   # vs the best plan
    windows: list[tuple[int, int]] = field(default_factory=list)  # per stop: (first, last) lap

    @property
    def label(self) -> str:
        return "-".join(COMPOUND_LETTER.get(c, "?") for c in self.compounds)

    def to_dict(self) -> dict:
        return {
            "label": self.label, "compounds": list(self.compounds), "stops": list(self.stops),
            "n_stops": len(self.stops), "total_time": round(float(self.total_time), 3),
            "delta": round(float(self.delta), 3),
            "windows": [{"open": int(a), "close": int(b)} for a, b in self.windows],
        }


@dataclass
class Start:
    """Where the plan starts from: pre-race (lap 0) or mid-race."""
    lap: int = 0                         # laps completed
    compound: str | None = None          # current set (None = free choice at the start)
    age: int = 0                         # laps already on the current set
    used: frozenset = frozenset()        # dry compounds already used this race


def _base_time(model: TyreModel, driver: str | None, first: int, last: int) -> float:
    """Driver pace + fuel for laps first..last (identical for every plan)."""
    n = last - first + 1
    if n <= 0:
        return 0.0
    laps_sum = (first + last) * n / 2
    return n * model.offset_for(driver or "") + FUEL_EFFECT * (model.total_laps * n - laps_sum)


def _window(cost_by_lap: np.ndarray, laps: np.ndarray, best: float) -> tuple[int, int]:
    ok = laps[cost_by_lap <= best + PIT_WINDOW_TOLERANCE]
    return (int(ok.min()), int(ok.max())) if len(ok) else (int(laps[0]), int(laps[0]))


def search(model: TyreModel, driver: str | None, start: Start, pit_loss: np.ndarray | None = None,
           max_stops: int = MAX_STOPS, need_two_compounds: bool = True, first_stop: int | None = None):
    """Score every plan from ``start``.

    Returns (plans, first_stop_curve):
    - plans: best Plan per compound sequence, fastest first
    - first_stop_curve: {lap: best total time if the *next* stop is on that lap}
    ``pit_loss[lap]`` is the cost of stopping at the end of ``lap`` (cheap under SC).
    ``first_stop`` forces the next stop onto that lap (used by live calls).
    """
    T, L0 = model.total_laps, start.lap
    if T - L0 <= 0:
        return [], {}
    if pit_loss is None:
        pit_loss = np.full(T + 1, model.pit_loss)
    base = _base_time(model, driver, L0 + 1, T)
    max_len = {c: model.compounds[c].max_stint for c in DRY_COMPOUNDS}
    openings = ([(c, 0, frozenset({c})) for c in DRY_COMPOUNDS] if start.compound is None
                else [(start.compound, start.age, frozenset(start.used) | {start.compound})])
    # Earliest first stop: mid-race you may box next lap; at the start a stint is >= MIN_STINT.
    # A fresh set always runs at least MIN_STINT laps (nobody stops twice in a row).
    p_lo = L0 + max(1, MIN_STINT - start.age) if start.compound is not None else L0 + MIN_STINT

    plans: list[Plan] = []
    curve = {}

    def note_curve(p1: np.ndarray, cost: np.ndarray):
        for lap, c in zip(p1.tolist(), cost.tolist()):
            if np.isfinite(c) and c < curve.get(lap, np.inf):
                curve[lap] = c

    for c0, a0, used0 in openings:
        if c0 not in DRY_COMPOUNDS:
            continue
        cap0 = max(max_len[c0] - a0, 1)            # laps the current set can still do
                                                    # (>= 1: a set past its limit can still box next lap)

        def first(p):                               # cost of the opening stint up to lap p
            return model.stint_cost(c0, a0, p - L0)

        def ok(seq):
            return not need_two_compounds or len(used0 | set(seq)) >= 2

        def at_first(laps):
            return np.ones_like(laps, dtype=bool) if first_stop is None else laps == first_stop

        # 0 stops
        if first_stop is None and ok(()) and T - L0 <= cap0:
            plans.append(Plan((c0,), (), base + float(first(T))))
        if max_stops < 1:
            continue

        # 1 stop: every lap
        p = np.arange(p_lo, T - MIN_STINT + 1)
        p = p[(p - L0 <= cap0) & at_first(p)]
        for c1 in DRY_COMPOUNDS:
            if not ok((c1,)) or not len(p):
                continue
            cost = first(p) + model.stint_cost(c1, 0, T - p) + pit_loss[p]
            cost = np.where(T - p <= max_len[c1], cost, np.inf)
            note_curve(p, cost)
            j = int(np.argmin(cost))
            if np.isfinite(cost[j]):
                plans.append(Plan((c0, c1), (int(p[j]),), base + float(cost[j]),
                                  windows=[_window(cost, p, cost[j])]))
        if max_stops < 2:
            continue

        # 2 stops: every pair of laps
        g = np.arange(p_lo, T - MIN_STINT + 1)
        p1, p2 = np.meshgrid(g, g, indexing="ij")
        valid = (p2 - p1 >= MIN_STINT) & (p1 - L0 <= cap0) & at_first(p1)
        for c1, c2 in itertools.product(DRY_COMPOUNDS, repeat=2):
            if not ok((c1, c2)):
                continue
            m = valid & (p2 - p1 <= max_len[c1]) & (T - p2 <= max_len[c2])
            if not m.any():
                continue
            cost = np.where(m, first(p1) + model.stint_cost(c1, 0, np.clip(p2 - p1, 0, None))
                            + model.stint_cost(c2, 0, np.clip(T - p2, 0, None))
                            + pit_loss[p1] + pit_loss[np.clip(p2, 0, T)], np.inf)
            note_curve(g, cost.min(axis=1))
            i, j = np.unravel_index(int(np.argmin(cost)), cost.shape)
            best = cost[i, j]
            plans.append(Plan((c0, c1, c2), (int(g[i]), int(g[j])), base + float(best),
                              windows=[_window(cost.min(axis=1), g, best),
                                       _window(cost.min(axis=0), g, best)]))
        if max_stops < 3:
            continue

        # 3 stops: 2-lap grid
        g3 = np.arange(p_lo, T - MIN_STINT + 1, THREE_STOP_GRID)
        if first_stop is not None and first_stop not in g3:
            g3 = np.sort(np.append(g3, first_stop))
        q1, q2, q3 = np.meshgrid(g3, g3, g3, indexing="ij")
        valid3 = ((q2 - q1 >= MIN_STINT) & (q3 - q2 >= MIN_STINT) & (q1 - L0 <= cap0)
                  & at_first(q1))
        for c1, c2, c3 in itertools.product(DRY_COMPOUNDS, repeat=3):
            if not ok((c1, c2, c3)):
                continue
            m = (valid3 & (q2 - q1 <= max_len[c1]) & (q3 - q2 <= max_len[c2])
                 & (T - q3 <= max_len[c3]))
            if not m.any():
                continue
            cost = np.where(m, first(q1)
                            + model.stint_cost(c1, 0, np.clip(q2 - q1, 0, None))
                            + model.stint_cost(c2, 0, np.clip(q3 - q2, 0, None))
                            + model.stint_cost(c3, 0, np.clip(T - q3, 0, None))
                            + pit_loss[q1] + pit_loss[q2] + pit_loss[q3], np.inf)
            note_curve(g3, cost.min(axis=(1, 2)))
            i, j, k = np.unravel_index(int(np.argmin(cost)), cost.shape)
            best = cost[i, j, k]
            plans.append(Plan((c0, c1, c2, c3), (int(g3[i]), int(g3[j]), int(g3[k])),
                              base + float(best),
                              windows=[_window(cost.min(axis=(1, 2)), g3, best),
                                       _window(cost.min(axis=(0, 2)), g3, best),
                                       _window(cost.min(axis=(0, 1)), g3, best)]))

    plans = [pl for pl in plans if np.isfinite(pl.total_time)]
    plans.sort(key=lambda pl: pl.total_time)
    if plans:
        for pl in plans:
            pl.delta = pl.total_time - plans[0].total_time
    curve = {lap: base + c for lap, c in sorted(curve.items())}
    return plans, curve


def optimize(race: RaceData, driver: str | None = None, model: TyreModel | None = None,
             top: int = TOP_PLANS) -> list[Plan]:
    """Race-start optimizer: the top ``top`` compound sequences with pit windows."""
    model = model or model_for(race)
    plans, _ = search(model, driver, Start())
    return plans[:top]


def plan_time(model: TyreModel, driver: str | None, compounds, stops, start: Start | None = None,
              pit_loss: np.ndarray | None = None) -> float:
    """Predicted time of one specific plan from ``start`` (closed form)."""
    start = start or Start()
    T, L0 = model.total_laps, start.lap
    if pit_loss is None:
        pit_loss = np.full(T + 1, model.pit_loss)
    bounds = [L0] + list(stops) + [T]
    t = _base_time(model, driver, L0 + 1, T)
    for k, comp in enumerate(compounds):
        age0 = start.age if (k == 0 and start.compound is not None) else 0
        t += float(model.stint_cost(comp, age0, bounds[k + 1] - bounds[k]))
    return t + float(sum(pit_loss[s] for s in stops))


def best_by_stops(plans: list[Plan]) -> dict[int, Plan]:
    out: dict[int, Plan] = {}
    for pl in plans:
        out.setdefault(len(pl.stops), pl)
    return out


# --------------------------------------------------------------------------- real strategies
def real_plan(race: RaceData, driver: str) -> Plan:
    """What a driver actually did, as a Plan (compounds + pit-in laps)."""
    d = race.driver_laps(driver).sort_values("lap")
    comps = tuple(d.groupby("stint")["compound"].first().tolist())
    stops = tuple(int(x) for x in d.loc[d["pit_in"], "lap"])
    stops = tuple(s for s in stops if s < race.total_laps)
    return Plan(comps, stops, float(d["time_s"].sum()))


# --------------------------------------------------------------------------- live calls (Phase 4)
def current_state(race: RaceData, driver: str, lap: int) -> Start:
    """The driver's tyre situation at the end of ``lap``."""
    d = race.driver_laps(driver)
    d = d[d["lap"] <= lap].sort_values("lap")
    if lap <= 0 or d.empty:
        return Start()
    row = d.iloc[-1]
    used = set(d.loc[d["compound"].isin(DRY_COMPOUNDS), "compound"])
    comp, age = str(row["compound"]), int(row["tyre_age"])
    if bool(row["pit_in"]):                 # stopped at the end of this lap: fresh set
        nxt = race.driver_laps(driver)
        nxt = nxt[nxt["lap"] == lap + 1]
        comp = str(nxt["compound"].iloc[0]) if len(nxt) else comp
        age = 0
    if comp in DRY_COMPOUNDS:
        used.add(comp)
    return Start(lap=int(lap), compound=comp, age=age, used=frozenset(used))


def live_model(race: RaceData, lap: int) -> TyreModel:
    """Model using only what was known at the end of ``lap`` (no peeking ahead)."""
    return model_for(race, upto_lap=max(int(lap), 1))


def _confidence(margin: float) -> str:
    if margin < LOW_CONFIDENCE_DELTA:
        return "low"
    return "medium" if margin < MEDIUM_CONFIDENCE_DELTA else "high"


def _neighbours(race: RaceData, driver: str, lap: int) -> tuple[dict | None, dict | None]:
    """Cars directly ahead and behind on the road at the end of ``lap``."""
    d = race.laps[race.laps["lap"] == lap].sort_values("end_time_s").reset_index(drop=True)
    if driver not in set(d["driver"]):
        return None, None
    i = int(d.index[d["driver"] == driver][0])
    me = d.loc[i, "end_time_s"]

    def car(j):
        if j < 0 or j >= len(d):
            return None
        r = d.loc[j]
        return {"driver": r["driver"], "gap": round(float(abs(r["end_time_s"] - me)), 3),
                "compound": r["compound"], "tyre_age": int(r["tyre_age"]), "pitting": bool(r["pit_in"])}
    return car(i - 1), car(i + 1)


def undercut(race: RaceData, model: TyreModel, driver: str, lap: int, new_compound: str) -> dict:
    """Undercut on the car ahead, and the threat from the car behind.

    If we box at the end of the next lap, our out-lap is on new tyres while
    the rival does one more lap on old ones. gain = rival's next lap on old
    tyres - (our out-lap on new tyres + OUTLAP_PENALTY). It's ON when the gain
    beats the gap. The threat is the same sum from the car behind's side.
    """
    me = current_state(race, driver, lap)
    ahead, behind = _neighbours(race, driver, lap)
    target = lap + 2                                     # the out-lap after boxing next lap
    out = {"ahead": None, "behind": None}
    if me.compound not in DRY_COMPOUNDS or new_compound not in DRY_COMPOUNDS:
        return out
    our_new = float(model.predict_lap(driver, new_compound, 1, target)) + OUTLAP_PENALTY
    if ahead and ahead["compound"] in DRY_COMPOUNDS and not ahead["pitting"]:
        rival_old = float(model.predict_lap(ahead["driver"], ahead["compound"], ahead["tyre_age"] + 2, target))
        gain = rival_old - our_new
        out["ahead"] = {**ahead, "gain": round(gain, 3), "on": bool(gain > ahead["gap"])}
    if behind and behind["compound"] in DRY_COMPOUNDS and not behind["pitting"] and me.compound in DRY_COMPOUNDS:
        our_old = float(model.predict_lap(driver, me.compound, me.age + 2, target))
        their_new = float(model.predict_lap(behind["driver"], new_compound, 1, target)) + OUTLAP_PENALTY
        gain = our_old - their_new
        out["behind"] = {**behind, "gain": round(gain, 3), "threat": bool(gain > behind["gap"])}
    return out


def live_call(race: RaceData, driver: str, lap: int, model: TyreModel | None = None,
              assume_status: str | None = None) -> dict:
    """The pit-wall call for ``driver`` at the end of ``lap``.

    Compares boxing this lap, boxing in k laps (k <= 10), stopping later and
    not stopping again, each with its best follow-up plan. ``assume_status``
    ('SC'/'VSC') says the next lap is neutralised (Verdicts use it: the SC came
    out during the lap being decided).
    """
    if driver not in race.drivers:
        raise KeyError(driver)
    T = race.total_laps
    lap = max(0, min(int(lap), T - 1))
    model = model or live_model(race, lap)
    state = current_state(race, driver, lap)
    status = assume_status or race.neutralised(lap)
    base = {"driver": driver, "lap": lap, "laps_left": T - lap, "status": status or "GREEN",
            "tyre": {"compound": state.compound, "age": state.age, "used": sorted(state.used)}}
    driven = race.driver_laps(driver)
    if driven.empty:
        return base | {"action": "OUT", "reason": "did not start"}
    if lap > 0 and lap > int(driven["lap"].max()):
        return base | {"action": "OUT", "reason": "retired"}
    if state.compound is not None and state.compound not in DRY_COMPOUNDS:
        return base | {"action": "NO CALL", "reason": "Wet or unknown tyres: not modelled."}

    loss = np.full(T + 1, model.pit_loss)
    if status:
        loss[lap + 1] = model.pit_loss_under(status)
    plans, curve = search(model, driver, state, pit_loss=loss)
    if not plans:
        return base | {"action": "STAY OUT", "reason": "No legal plan found; run to the flag."}
    best = plans[0]

    nxt = lap + 1
    options = {"box_now": curve.get(nxt)}
    for k in range(1, LIVE_LOOKAHEAD + 1):
        options[f"box_in_{k}"] = curve.get(nxt + k)
    later = [v for p, v in curve.items() if p > nxt + LIVE_LOOKAHEAD]
    options["box_later"] = min(later) if later else None
    no_stop = next((pl for pl in plans if not pl.stops), None)
    options["no_more_stops"] = no_stop.total_time if no_stop else None
    valid = {k: v for k, v in options.items() if v is not None and np.isfinite(v)}
    if not valid:
        return base | {"action": "STAY OUT", "reason": "No legal plan found; run to the flag."}
    choice = min(valid, key=valid.get)
    best_t = valid[choice]
    deltas = {k: round(v - best_t, 3) for k, v in valid.items()}

    if choice == "box_now":
        action, k = "BOX", 0
    elif choice.startswith("box_in_"):
        k = int(choice.rsplit("_", 1)[1])
        action = f"BOX IN {k}"
    else:
        action, k = "STAY OUT", None
    boxing = choice == "box_now"
    alt = [v for kk, v in valid.items() if (kk == "box_now") != boxing]
    margin = (min(alt) - best_t) if alt else float("inf")

    box_now_plan = None
    if "box_now" in valid:
        fp, _ = search(model, driver, state, pit_loss=loss, first_stop=nxt)
        box_now_plan = fp[0] if fp else None
    follow = box_now_plan if boxing else best
    new_comp = (follow.compounds[1] if follow and len(follow.compounds) > 1
                else (box_now_plan.compounds[1] if box_now_plan else "HARD"))
    uc = undercut(race, model, driver, lap, new_comp)

    return base | {
        "action": action, "box_in": k, "confidence": _confidence(margin),
        "margin": round(float(margin), 3) if np.isfinite(margin) else None,
        "deltas": deltas, "next_compound": new_comp,
        "pit_loss": round(float(loss[nxt]), 2),
        "best_plan": best.to_dict(), "box_now_plan": box_now_plan.to_dict() if box_now_plan else None,
        "alternatives": [pl.to_dict() for pl in plans[:5]],
        "undercut": uc, "model_upto_lap": model.fitted_upto_lap,
    }


def parse_plan(text: str) -> tuple[tuple[str, ...], tuple[int, ...]]:
    """'M-H:24' or 'S-M-S:15,35' -> (compounds, stops)."""
    letters = {v: k for k, v in COMPOUND_LETTER.items()}
    try:
        seq, _, laps = text.strip().upper().partition(":")
        comps = tuple(letters[x] for x in seq.split("-"))
        stops = tuple(int(x) for x in laps.split(",") if x.strip()) if laps else ()
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Can't read plan {text!r}. Use a form like M-H:24 or S-M-S:15,35.") from exc
    if len(stops) != len(comps) - 1 or list(stops) != sorted(stops):
        raise ValueError(f"Plan {text!r} needs one increasing pit lap per tyre change.")
    return comps, stops


def simulate(race: RaceData, plan: str, driver: str | None = None, model: TyreModel | None = None) -> dict:
    """Score a single-car plan against the optimum (no traffic: see sim.py for that)."""
    model = model or model_for(race)
    comps, stops = parse_plan(plan)
    T = race.total_laps
    if stops and (stops[0] < 1 or stops[-1] >= T):
        raise ValueError(f"Pit laps must be between 1 and {T - 1}.")
    warnings = []
    bounds = [0] + list(stops) + [T]
    for k, c in enumerate(comps):
        n = bounds[k + 1] - bounds[k]
        if n > model.compounds[c].max_stint:
            warnings.append(f"{c} stint of {n} laps is past its max ({model.compounds[c].max_stint}).")
        if n < MIN_STINT:
            warnings.append(f"Stint {k + 1} is only {n} laps.")
    if len(set(comps)) < 2:
        warnings.append("A dry race needs two different compounds.")
    t = plan_time(model, driver, comps, stops)
    best = optimize(race, driver, model)[0]
    return {"plan": Plan(comps, stops, t).to_dict(), "best": best.to_dict(),
            "delta": round(t - best.total_time, 3), "warnings": warnings}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Race-start optimizer vs reality.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=1)
    a = p.parse_args(argv)
    race = load_race(DEMO_YEAR if a.demo else a.year, a.round)
    model = model_for(race)
    t0 = time.perf_counter()
    plans = optimize(race, model=model)
    dt = time.perf_counter() - t0
    print(f"{race.meta['event']}: optimizer ran in {dt * 1000:.0f} ms\n")
    print("Top plans (typical driver):")
    for pl in plans[:8]:
        w = ", ".join(f"L{lo}-{hi}" for lo, hi in pl.windows) or "no stop"
        print(f"  {pl.label:<9} stops {str(list(pl.stops)):<14} +{pl.delta:5.1f}s   windows {w}")
    allp, _ = search(model, None, Start())
    print("\nBest plan per number of stops: " + ", ".join(
        f"{n}-stop {pl.label} +{pl.delta:.1f}s" for n, pl in sorted(best_by_stops(allp).items())))
    print("\nWhat the top 5 finishers did (cost on the same model, typical driver):")
    for d in sorted(race.drivers.values(), key=lambda x: x.finish_pos or 99)[:5]:
        rp = real_plan(race, d.code)
        t = plan_time(model, None, rp.compounds, rp.stops)
        print(f"  P{d.finish_pos} {d.code}  {rp.label:<9} stops {str(list(rp.stops)):<10} "
              f"+{t - allp[0].total_time:.1f}s vs best")


if __name__ == "__main__":
    main()
