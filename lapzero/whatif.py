"""The What-If Machine: change one decision, re-run the race.

A change is applied to a driver's real plan. The simulator then runs from the
lap before the first changed decision, keeping everyone else's real
decisions. The result is compared with a *baseline* simulation of the real
decisions from the same lap. Comparing sim with sim (not sim with reality)
cancels most of the model's own error, so the difference is the effect of the
decision itself.

Changes (as dicts, or compact strings for URLs):
    {"type": "move", "driver": "LEC", "from": 24, "to": 18}       "move:24>18"
    {"type": "add", "driver": "LEC", "lap": 31, "compound": "MEDIUM"}  "add:31:M"
    {"type": "remove", "driver": "LEC", "lap": 31}                 "remove:31"
    {"type": "tyre", "driver": "LEC", "stint": 2, "compound": "HARD"}  "tyre:2:H"
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from .config import COMPOUND_LETTER, DEMO_YEAR, DRY_COMPOUNDS, WHATIF_MC_RUNS
from .data import RaceData, load_race
from .model import model_for
from .radio import surname
from .sim import PlanSpec, estimate_overtake_delta, real_plans, simulate_race

LETTERS = {v: k for k, v in COMPOUND_LETTER.items()}
TYRE_WORD = {"SOFT": "softs", "MEDIUM": "mediums", "HARD": "hards"}


class WhatIfError(ValueError):
    """A change that can't be applied, with a human-readable message."""


# --------------------------------------------------------------------------- parsing
def parse_change(text: str, driver: str) -> dict:
    """Compact URL form -> change dict."""
    try:
        kind, _, rest = text.strip().partition(":")
        kind = kind.lower()
        if kind in ("move", "pit") and ">" in rest:
            a, b = rest.split(">")
            return {"type": "move", "driver": driver, "from": int(a), "to": int(b)}
        if kind == "add" or (kind == "pit" and ">" not in rest):
            lap, _, comp = rest.partition(":")
            return {"type": "add", "driver": driver, "lap": int(lap),
                    "compound": LETTERS.get(comp.upper(), comp.upper()) if comp else None}
        if kind == "remove":
            return {"type": "remove", "driver": driver, "lap": int(rest)}
        if kind == "tyre":
            stint, comp = rest.split(":")
            return {"type": "tyre", "driver": driver, "stint": int(stint),
                    "compound": LETTERS.get(comp.upper(), comp.upper())}
    except ValueError as exc:
        raise WhatIfError(f"Can't read change {text!r}.") from exc
    raise WhatIfError(f"Unknown change {text!r}. Use move:24>18, add:31:M, remove:31 or tyre:2:H.")


def change_to_text(c: dict) -> str:
    t = c["type"]
    if t == "move":
        return f"move:{c['from']}>{c['to']}"
    if t == "add":
        return f"add:{c['lap']}:{COMPOUND_LETTER.get(c.get('compound') or '', '')}".rstrip(":")
    if t == "remove":
        return f"remove:{c['lap']}"
    return f"tyre:{c['stint']}:{COMPOUND_LETTER[c['compound']]}"


def describe(c: dict, race: RaceData | None = None) -> str:
    t = c["type"]
    lap = c.get("to") if t == "move" else c.get("lap") if t == "add" else None
    under = race.neutralised(lap) if race is not None and lap else None
    tail = {"SC": " under the safety car", "VSC": " under the VSC"}.get(under or "", "")
    return _describe(c) + tail


def _describe(c: dict) -> str:
    t = c["type"]
    if t == "move":
        return f"pitting on lap {c['to']} instead of {c['from']}"
    if t == "add":
        comp = f" for {TYRE_WORD.get(c.get('compound'), 'fresh tyres')}" if c.get("compound") else ""
        return f"pitting on lap {c['lap']}{comp}"
    if t == "remove":
        return f"not stopping on lap {c['lap']}"
    return f"{TYRE_WORD.get(c['compound'], c['compound'])} for stint {c['stint']}"


# --------------------------------------------------------------------------- apply
def apply_change(plan: PlanSpec, c: dict, total_laps: int) -> tuple[PlanSpec, int]:
    """Return (new plan, first lap whose decision changed)."""
    comps, stops = list(plan[0]), list(plan[1])
    t = c["type"]
    if t == "move":
        if c["from"] not in stops:
            raise WhatIfError(f"{c['driver']} didn't stop on lap {c['from']}.")
        if not 1 <= c["to"] < total_laps:
            raise WhatIfError(f"Pick a lap between 1 and {total_laps - 1}.")
        i = stops.index(c["from"])
        stops[i] = c["to"]
        if sorted(stops) != stops or len(set(stops)) != len(stops):
            raise WhatIfError("That would swap the order of two stops. Move one at a time.")
        first = min(c["from"], c["to"])
    elif t == "add":
        lap = c["lap"]
        if lap in stops:
            raise WhatIfError(f"{c['driver']} already stopped on lap {lap}.")
        if not 1 <= lap < total_laps:
            raise WhatIfError(f"Pick a lap between 1 and {total_laps - 1}.")
        i = sum(1 for s in stops if s < lap)
        new_comp = c.get("compound") or ("HARD" if comps[i] != "HARD" else "MEDIUM")
        if new_comp not in DRY_COMPOUNDS:
            raise WhatIfError(f"Unknown compound {new_comp}.")
        stops.insert(i, lap)
        comps.insert(i + 1, new_comp)
        first = lap
    elif t == "remove":
        if c["lap"] not in stops:
            raise WhatIfError(f"{c['driver']} didn't stop on lap {c['lap']}.")
        i = stops.index(c["lap"])
        stops.pop(i)
        comps.pop(i + 1)                          # the set fitted at that stop never happens
        first = c["lap"]
    elif t == "tyre":
        k = c["stint"] - 1
        if not 0 <= k < len(comps):
            raise WhatIfError(f"{c['driver']} only had {len(comps)} stints.")
        if c["compound"] not in DRY_COMPOUNDS:
            raise WhatIfError(f"Unknown compound {c['compound']}.")
        comps[k] = c["compound"]
        first = stops[k - 1] if k > 0 else 0      # decided at the stop before (0 = on the grid)
    else:
        raise WhatIfError(f"Unknown change type {t!r}.")
    return (tuple(comps), tuple(stops)), max(int(first), 0)


def check_plan(plan: PlanSpec, model, total_laps: int) -> list[str]:
    """Rule problems with a plan (empty list = legal)."""
    comps, stops = plan
    warn = []
    if len({c for c in comps if c in DRY_COMPOUNDS}) < 2:
        warn.append("A dry race needs two different compounds; this plan uses one.")
    bounds = [0] + list(stops) + [total_laps]
    for k, c in enumerate(comps):
        n = bounds[k + 1] - bounds[k]
        if c in model.compounds and n > model.compounds[c].max_stint:
            warn.append(f"Stint {k + 1} ({TYRE_WORD.get(c, c)}) is {n} laps, past the "
                        f"{model.compounds[c].max_stint}-lap limit for that tyre.")
    return warn


# --------------------------------------------------------------------------- run
def run(race: RaceData, changes: list[dict], mc: bool = False, runs: int = WHATIF_MC_RUNS) -> dict:
    if not changes:
        raise WhatIfError("Choose at least one change.")
    model = model_for(race)
    T = race.total_laps
    real = real_plans(race)
    plans: dict[str, PlanSpec] = {}
    first_lap = T
    for c in changes:
        d = c.get("driver")
        if d not in real:
            raise WhatIfError(f"Unknown driver {d!r}.")
        new, first = apply_change(plans.get(d, real[d]), c, T)
        plans[d] = new
        first_lap = min(first_lap, first)
    me = changes[0]["driver"]
    last_real = int(race.driver_laps(me)["lap"].max())
    if first_lap > last_real:
        raise WhatIfError(f"{me} had already retired by lap {first_lap}.")
    # Re-run from the lap before the change; a starting-tyre change re-runs from the grid.
    start = 0 if first_lap == 0 else max(first_lap - 1, 1)
    od = estimate_overtake_delta(race)[0]
    base = _baseline(race, start, od)
    alt = simulate_race(race, plans, model=model, start_lap=start, overtake_delta=od)

    b_pos, a_pos = base.position(me), alt.position(me)
    real_pos = race.drivers[me].finish_pos
    i_b, i_a = base.drivers.index(me), alt.drivers.index(me)
    gap = (alt.cum[i_a] - base.cum[i_b]).tolist()
    order_diff = [{"driver": d, "baseline": base.position(d), "whatif": alt.position(d),
                   "change": base.position(d) - alt.position(d)} for d in alt.order]
    rival = _rival(base, alt, me)
    out = {
        "driver": me, "changes": changes, "start_lap": start,
        "plan_real": _plan_dict(real[me]), "plan_whatif": _plan_dict(plans[me]),
        "position": {"real": real_pos, "baseline": b_pos, "whatif": a_pos, "gained": b_pos - a_pos},
        "time_delta": round(alt.final_time(me) - base.final_time(me), 2) if alt.finished[me] else None,
        "gap_chart": {"laps": base.laps.tolist(), "delta": [round(x, 3) for x in gap]},
        "rival": rival,
        "order": order_diff,
        "summary": summary(race, me, changes, b_pos, a_pos, rival),
        "also": [{"driver": c["driver"], "description": describe(c, race)} for c in changes[1:]],
        "warnings": check_plan(plans[me], model, T),
    }
    if mc:
        out["monte_carlo"] = _mc(race, plans, start, runs, me, od)
    return out


_BASE: dict[tuple, object] = {}


def _baseline(race: RaceData, start: int, od: float):
    """The real decisions simulated from ``start`` (deterministic, so cached)."""
    key = (race.key, start, od)
    if key not in _BASE:
        if len(_BASE) > 1024:
            _BASE.clear()
        _BASE[key] = simulate_race(race, model=model_for(race), start_lap=start, overtake_delta=od)
    return _BASE[key]


def _plan_dict(p: PlanSpec) -> dict:
    return {"label": "-".join(COMPOUND_LETTER.get(c, "?") for c in p[0]),
            "compounds": list(p[0]), "stops": list(p[1])}


def _rival(base, alt, me: str) -> dict | None:
    """The car whose order with ``me`` flipped and is closest in the new order."""
    flipped = [d for d in alt.order if d != me
               and (base.position(d) < base.position(me)) != (alt.position(d) < alt.position(me))]
    if not flipped:
        return None
    d = min(flipped, key=lambda x: abs(alt.position(x) - alt.position(me)))
    return {"driver": d, "ahead_now": alt.position(me) < alt.position(d),
            "gap_chart": [round(x, 3) for x in alt.gap_series(me, d)]}


def summary(race: RaceData, me: str, changes: list[dict], b: int, a: int, rival: dict | None) -> dict:
    what = describe(changes[0], race)
    what_cap = what[0].upper() + what[1:]
    if a == b:
        e = f"{what_cap}: P{a} either way."
        plain = f"{what_cap} wouldn't have changed {surname(race, me)}'s result: P{a} either way."
    elif a < b:
        jump = f" ahead of {rival['driver']}" if rival and rival["ahead_now"] else ""
        e = f"{what_cap} would have jumped {me}{jump}: P{a} instead of P{b}."
        plain = (f"{what_cap} would have moved {surname(race, me)} up to P{a} instead of P{b}"
                 + (f", ahead of {surname(race, rival['driver'])}." if jump else "."))
    else:
        lost = f" behind {rival['driver']}" if rival and not rival["ahead_now"] else ""
        e = f"{what_cap} would have dropped {me}{lost}: P{a} instead of P{b}."
        plain = (f"{what_cap} would have cost {surname(race, me)} places: P{a} instead of P{b}"
                 + (f", behind {surname(race, rival['driver'])}." if lost else "."))
    return {"expert": e, "beginner": plain}


def _mc(race, plans, start, runs, me, od) -> dict:
    rng = np.random.default_rng(7)
    n = len(race.drivers)
    hb, ha = np.zeros(n), np.zeros(n)
    better = 0
    for _ in range(runs):
        # Same random numbers for both runs (common random numbers): the difference
        # then reflects the decision, not luck.
        seed = int(rng.integers(0, 2**31))
        b = simulate_race(race, model=model_for(race), start_lap=start, mc=True,
                          rng=np.random.default_rng(seed), overtake_delta=od)
        a = simulate_race(race, plans, model=model_for(race), start_lap=start, mc=True,
                          rng=np.random.default_rng(seed), overtake_delta=od)
        hb[b.position(me) - 1] += 1
        ha[a.position(me) - 1] += 1
        better += a.position(me) < b.position(me)
    return {"runs": runs, "baseline": (hb / runs).round(3).tolist(), "whatif": (ha / runs).round(3).tolist(),
            "p_better": round(better / runs, 3),
            "expected_gain": round(float(np.dot(np.arange(1, n + 1), hb / runs) - np.dot(np.arange(1, n + 1), ha / runs)), 2)}


# --------------------------------------------------------------------------- presets
def candidates(race: RaceData) -> list[dict]:
    """Small, sensible changes to try for every driver."""
    out = []
    T = race.total_laps
    sc_starts = [lap for lap in range(2, T) if race.neutralised(lap) and not race.neutralised(lap - 1)]
    for d, (comps, stops) in real_plans(race).items():
        last = int(race.driver_laps(d)["lap"].max())
        for s in stops:
            for shift in (-5, -3, 3, 5):
                to = s + shift
                if 1 < to < min(T, last) and to not in stops:
                    out.append({"type": "move", "driver": d, "from": s, "to": to})
        for k in range(1, len(comps)):
            for c in DRY_COMPOUNDS:
                if c != comps[k]:
                    out.append({"type": "tyre", "driver": d, "stint": k + 1, "compound": c})
        for lap in sc_starts:
            if lap >= last:
                continue
            if lap in stops or lap + 1 in stops:
                out.append({"type": "remove", "driver": d, "lap": lap if lap in stops else lap + 1})
            else:
                for c in DRY_COMPOUNDS:
                    out.append({"type": "add", "driver": d, "lap": lap, "compound": c})
    return out


def _size(c: dict) -> float:
    """How big a change is (smaller = more interesting when it swings positions)."""
    if c["type"] == "move":
        return abs(c["to"] - c["from"]) / 3
    return 1.0


def presets(race: RaceData, n: int = 3) -> list[dict]:
    """The n most interesting what-ifs: biggest position swings from small changes."""
    scored = []
    for c in candidates(race):
        try:
            r = run(race, [c])
        except WhatIfError:
            continue
        if r["warnings"]:
            continue                                  # only legal, realistic alternatives
        gained = r["position"]["gained"]
        if gained:
            # A change that would have *helped* is the better story: weight gains double.
            weight = 2.0 if gained > 0 else 1.0
            scored.append((weight * abs(gained) / (1 + _size(c)), abs(r["time_delta"] or 0), r))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    out, seen = [], set()
    for _, _, r in scored:
        if r["driver"] in seen:
            continue
        seen.add(r["driver"])
        out.append({"driver": r["driver"], "change": change_to_text(r["changes"][0]),
                    "summary": r["summary"], "position": r["position"], "time_delta": r["time_delta"],
                    "description": describe(r["changes"][0], race)})
        if len(out) == n:
            break
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Run a what-if or find the most interesting ones.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=1)
    p.add_argument("--driver")
    p.add_argument("--change", help="e.g. move:24>18, add:31:M, remove:31, tyre:2:H")
    p.add_argument("--mc", action="store_true")
    a = p.parse_args(argv)
    race = load_race(DEMO_YEAR if a.demo else a.year, a.round)
    if a.driver and a.change:
        t0 = time.perf_counter()
        try:
            r = run(race, [parse_change(a.change, a.driver.upper())], mc=a.mc)
        except WhatIfError as exc:
            print(f"Can't run that what-if: {exc}")
            return
        print(f"{r['summary']['expert']}  ({(time.perf_counter() - t0) * 1000:.0f} ms)")
        print(r["summary"]["beginner"])
        for w in r["warnings"]:
            print(f"warning: {w}")
        if a.mc:
            print(f"Monte Carlo: better in {r['monte_carlo']['p_better'] * 100:.0f}% of {r['monte_carlo']['runs']} runs")
        return
    t0 = time.perf_counter()
    for pr in presets(race):
        print(f"{pr['driver']} {pr['change']:<12} {pr['summary']['expert']}")
    print(f"({time.perf_counter() - t0:.1f} s to search every candidate)")


if __name__ == "__main__":
    main()
