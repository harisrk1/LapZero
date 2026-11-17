"""Verdicts: grading every real strategy decision (as model estimates).

For every real pit stop, and every safety car / VSC where a driver did *not*
pit, we ask:

1. **Call at the time:** what would the live engine have said, using only what
   was known on the lap before the decision?
2. **Cost:** re-run the race from that lap with the real decision and with the
   best legal alternative (stop 1-5 laps earlier or later, another compound, or
   taking or skipping the cheap SC stop), all other cars keeping their real
   decisions. Cost = how much faster the best alternative was (0 if the real
   decision was best).
3. **Grade:** cost < 0.5 s A+, < 1.5 A, < 3 B, < 6 C, < 10 D, else F.
4. **Tags:** Masterstroke, Gamble paid off, Textbook, Costly, Missed SC window.
5. **Confidence:** in how many Monte Carlo runs the verdict holds.

Every verdict is a *model estimate*, never a statement about a team's competence.
"""

from __future__ import annotations

import argparse
import zlib

import numpy as np

from .config import (
    DEMO_YEAR, DRY_COMPOUNDS, GRADE_THRESHOLDS, GRADE_WORST, VERDICT_AGREE_WITHIN,
    VERDICT_CONFIDENCE, VERDICT_MC_RUNS, VERDICT_MOVE_LAPS,
)
from .data import RaceData, load_race, schedule
from .model import model_for
from .radio import surname
from .sim import estimate_overtake_delta, real_plans, simulate_race
from .strategy import live_call
from .whatif import WhatIfError, apply_change, change_to_text, check_plan, describe, run

DISCLAIMER = "Model estimate, not a judgement of the team. It uses public timing data only."
TYRE_WORD = {"SOFT": "softs", "MEDIUM": "mediums", "HARD": "hards"}


def grade(cost: float) -> str:
    for bound, g in GRADE_THRESHOLDS:
        if cost < bound:
            return g
    return GRADE_WORST


def decisions(race: RaceData) -> list[dict]:
    """Every real pit stop, plus every SC/VSC start where a running driver stayed out."""
    T = race.total_laps
    out = []
    plans = real_plans(race)
    for d, (comps, stops) in plans.items():
        for k, lap in enumerate(stops):
            out.append({"driver": d, "lap": lap, "kind": "pit", "new_compound": comps[k + 1],
                        "status": race.neutralised(lap)})
    sc_starts = [lap for lap in range(2, T) if race.neutralised(lap) in ("SC", "VSC")
                 and not race.neutralised(lap - 1)]
    last = race.laps.groupby("driver")["lap"].max().to_dict()
    for lap in sc_starts:
        period = [x for x in range(lap, T) if race.neutralised(x)]
        period = period[: next((i for i in range(1, len(period)) if period[i] != period[i - 1] + 1), len(period))]
        for d, (_, stops) in plans.items():
            if last.get(d, 0) <= lap:
                continue
            if not any(s in period for s in stops):
                out.append({"driver": d, "lap": lap, "kind": "sc_no_pit", "new_compound": None,
                            "status": race.neutralised(lap)})
    out.sort(key=lambda x: (x["lap"], x["driver"]))
    return out


def _alternatives(race: RaceData, dec: dict) -> list[dict]:
    d, lap, T = dec["driver"], dec["lap"], race.total_laps
    comps, stops = real_plans(race)[d]
    last = int(race.driver_laps(d)["lap"].max())
    alts = []
    if dec["kind"] == "pit":
        for shift in VERDICT_MOVE_LAPS:
            to = lap + shift
            # Moving a green stop *into* an SC is judged by that SC's own verdict,
            # so it isn't counted twice.
            if 1 < to < min(T, last) and to not in stops and (dec["status"] or not race.neutralised(to)):
                alts.append({"type": "move", "driver": d, "from": lap, "to": to})
        k = stops.index(lap) + 1
        for c in DRY_COMPOUNDS:
            if c != comps[k]:
                alts.append({"type": "tyre", "driver": d, "stint": k + 1, "compound": c})
        alts.append({"type": "remove", "driver": d, "lap": lap})
    else:
        for c in DRY_COMPOUNDS:
            alts.append({"type": "add", "driver": d, "lap": lap, "compound": c})
        later = [s for s in stops if s > lap]
        if later and lap < last:                       # or bring the next planned stop forward
            alts.append({"type": "move", "driver": d, "from": later[0], "to": lap})
    return alts


def _agrees(call: dict, dec: dict) -> bool:
    a = call.get("action", "")
    if dec["kind"] == "pit":
        return a == "BOX" or (a.startswith("BOX IN") and call.get("box_in", 99) <= VERDICT_AGREE_WITHIN - 1)
    return not a.startswith("BOX")


def _confidence(race: RaceData, dec: dict, best_alt: dict | None, real_better: bool) -> tuple[str, float]:
    """Share of Monte Carlo runs in which the verdict's direction holds."""
    if best_alt is None:
        return "high", 1.0
    model = model_for(race)
    od = estimate_overtake_delta(race)[0]
    plans = real_plans(race)
    d = dec["driver"]
    try:
        new_plan, first = apply_change(plans[d], best_alt, race.total_laps)
    except WhatIfError:
        return "low", 0.5
    start = max(first - 1, 1)
    # A stable seed (Python's hash() changes between runs; CRC32 doesn't), so
    # publishing the same race twice gives identical files.
    rng = np.random.default_rng(zlib.crc32(f"{race.key}|{d}|{dec['lap']}".encode()))
    agree = 0
    for _ in range(VERDICT_MC_RUNS):
        seed = int(rng.integers(0, 2**31))
        a = simulate_race(race, model=model, start_lap=start, mc=True, rng=np.random.default_rng(seed), overtake_delta=od)
        b = simulate_race(race, {d: new_plan}, model=model, start_lap=start, mc=True,
                          rng=np.random.default_rng(seed), overtake_delta=od)
        real_ok = a.final_time(d) <= b.final_time(d) if a.finished[d] and b.finished[d] else a.position(d) <= b.position(d)
        agree += real_ok == real_better
    share = agree / VERDICT_MC_RUNS
    hi, mid = VERDICT_CONFIDENCE
    return ("high" if share >= hi else "medium" if share >= mid else "low"), round(share, 2)


def _decision_text(race: RaceData, dec: dict) -> str:
    if dec["kind"] == "pit":
        under = {"SC": " under the safety car", "VSC": " under the VSC"}.get(dec["status"] or "", "")
        return f"Pitted on lap {dec['lap']}{under} for {TYRE_WORD.get(dec['new_compound'], dec['new_compound'])}"
    return f"Stayed out under the {'safety car' if dec['status'] == 'SC' else 'VSC'} on lap {dec['lap']}"


def verdict(race: RaceData, dec: dict, with_confidence: bool = True) -> dict:
    d = dec["driver"]
    # The decision is taken during lap L with what was known at the end of L-1,
    # plus whether the SC/VSC came out on lap L.
    call = live_call(race, d, max(dec["lap"] - 1, 0), assume_status=race.neutralised(dec["lap"]))
    best, best_r = None, None
    for alt in _alternatives(race, dec):
        try:
            r = run(race, [alt])
        except WhatIfError:
            continue
        if r["warnings"] or r["time_delta"] is None:
            continue
        if best_r is None or r["time_delta"] < best_r["time_delta"]:
            best, best_r = alt, r
    cost = max(0.0, -best_r["time_delta"]) if best_r else 0.0
    pos_cost = max(0, best_r["position"]["gained"]) if best_r and cost > 0 else 0
    real_better = cost == 0.0
    agrees = _agrees(call, dec)
    tags = []
    if dec["kind"] == "sc_no_pit" and cost >= GRADE_THRESHOLDS[1][0]:
        tags.append("Missed SC window")
    if cost >= GRADE_THRESHOLDS[3][0]:
        tags.append("Costly")
    if agrees and cost < GRADE_THRESHOLDS[1][0]:
        tags.append("Textbook")
    if not agrees and cost < GRADE_THRESHOLDS[1][0]:
        # Went against the call and it worked. Masterstroke when every alternative
        # was clearly (>= 1.5 s) worse.
        tags.append("Masterstroke" if cost < GRADE_THRESHOLDS[0][0] and best_r is not None
                    and best_r["time_delta"] >= GRADE_THRESHOLDS[1][0] else "Gamble paid off")
    conf, share = _confidence(race, dec, best, real_better) if with_confidence else ("n/a", None)
    g = grade(cost)
    text = _decision_text(race, dec)
    alt_text = describe(best, race) if best else None
    expert = (f"{d} L{dec['lap']}: {g}. Cost {cost:.1f}s" + (f", {pos_cost} pos" if pos_cost else "")
              + (f". Best alt: {alt_text}" if best and cost > 0 else "") + f". Call then: {call.get('action')}.")
    if cost < GRADE_THRESHOLDS[1][0]:
        plain = f"{text} looks like a good call for {surname(race, d)}: the best alternative gains under {GRADE_THRESHOLDS[1][0]:.1f}s."
    else:
        plain = (f"{text} probably cost {surname(race, d)} about {cost:.0f}s"
                 + (f" and {pos_cost} place{'s' if pos_cost > 1 else ''}" if pos_cost else "")
                 + (f". {alt_text[0].upper() + alt_text[1:]} would have been better." if alt_text else "."))
    return {
        "driver": d, "team": race.drivers[d].team, "lap": dec["lap"], "kind": dec["kind"],
        "decision": text, "call_at_time": {"action": call.get("action"), "confidence": call.get("confidence")},
        "agreed_with_call": agrees,
        "best_alternative": ({"change": change_to_text(best), "description": alt_text,
                              "time_gain": round(-best_r["time_delta"], 2), "positions": best_r["position"]["gained"]}
                             if best else None),
        "cost_s": round(cost, 2), "cost_positions": pos_cost, "grade": g, "tags": tags,
        "confidence": conf, "confidence_share": share,
        "radio": {"expert": expert, "beginner": plain}, "note": DISCLAIMER,
    }


def race_verdicts(race: RaceData, with_confidence: bool = True) -> dict:
    vs = [verdict(race, dec, with_confidence) for dec in decisions(race)]
    teams: dict[str, dict] = {}
    for v in vs:
        t = teams.setdefault(v["team"], {"team": v["team"], "decisions": 0, "cost_s": 0.0, "verdicts": []})
        t["decisions"] += 1
        t["cost_s"] = round(t["cost_s"] + v["cost_s"], 2)
        t["verdicts"].append(v)
    for t in teams.values():
        t["grade"] = grade(t["cost_s"] / max(t["decisions"], 1))
    ranked = sorted(vs, key=lambda v: -v["cost_s"])
    good = [v for v in vs if "Masterstroke" in v["tags"]] or [v for v in vs if "Textbook" in v["tags"]]
    return {
        "year": race.meta["year"], "round": race.meta["round"], "event": race.meta["event"],
        "verdicts": vs, "teams": sorted(teams.values(), key=lambda t: t["cost_s"]),
        "worst": ranked[:3], "best": good[:3], "note": DISCLAIMER,
    }


def season_table(year: int, with_confidence: bool = False) -> dict:
    """Total strategy time lost per team across the season, best and worst calls."""
    teams: dict[str, dict] = {}
    allv = []
    for r in schedule(year):
        try:
            rv = race_verdicts(load_race(year, r["round"]), with_confidence)
        except LookupError:
            continue
        for v in rv["verdicts"]:
            v = v | {"event": rv["event"], "round": rv["round"]}
            allv.append(v)
            t = teams.setdefault(v["team"], {"team": v["team"], "decisions": 0, "cost_s": 0.0, "races": set()})
            t["decisions"] += 1
            t["cost_s"] += v["cost_s"]
            t["races"].add(rv["round"])
    table = []
    for t in teams.values():
        table.append({"team": t["team"], "decisions": t["decisions"], "races": len(t["races"]),
                      "cost_s": round(t["cost_s"], 2), "grade": grade(t["cost_s"] / max(t["decisions"], 1))})
    table.sort(key=lambda t: t["cost_s"])
    best = sorted([v for v in allv if v["tags"] and ("Masterstroke" in v["tags"] or "Gamble paid off" in v["tags"])],
                  key=lambda v: v["cost_s"])[:3]
    worst = sorted(allv, key=lambda v: -v["cost_s"])[:3]
    return {"year": year, "table": table, "best_calls": best, "worst_calls": worst, "note": DISCLAIMER}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Grade a race's strategy decisions.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=1)
    a = p.parse_args(argv)
    race = load_race(DEMO_YEAR if a.demo else a.year, a.round)
    rv = race_verdicts(race)
    print(f"{rv['event']}: {len(rv['verdicts'])} decisions graded. {DISCLAIMER}\n")
    for t in rv["teams"]:
        print(f"  {t['team']:<12} {t['grade']:<3} {t['cost_s']:6.1f}s lost over {t['decisions']} decisions")
    print("\nThree worst calls:")
    for v in rv["worst"]:
        print(f"  [{v['grade']}] {v['radio']['expert']}  ({v['confidence']} confidence) {v['tags']}")
    print("\nBest calls:")
    for v in rv["best"]:
        print(f"  [{v['grade']}] {v['radio']['expert']}  {v['tags']}")


if __name__ == "__main__":
    main()
