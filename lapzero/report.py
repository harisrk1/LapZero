"""The Strategy Report (Pro): one race's strategy story on a single printable page.

It reuses what the pipeline already publishes (verdicts, what-if presets, the
optimal plans and the accuracy record), so a report costs no new simulation and
always agrees with the rest of the app. ``build`` is a pure function of those
pieces, which keeps it easy to test.
"""

from __future__ import annotations

from .config import DEMO_YEAR

REPORT_CALLS = 3        # best and worst calls listed
REPORT_WHATIFS = 3      # what-ifs listed
REPORT_PLANS = 3        # optimal plans listed


def _call(v: dict) -> dict:
    alt = v.get("best_alternative") or {}
    return {"driver": v.get("driver"), "team": v.get("team"), "lap": v.get("lap"),
            "decision": v.get("decision"), "grade": v.get("grade"), "cost_s": v.get("cost_s"),
            "cost_positions": v.get("cost_positions"), "tags": v.get("tags", []),
            "alternative": alt.get("description"), "confidence": v.get("confidence"),
            "radio": v.get("radio")}


def build(meta: dict, verdicts: dict, presets: list, strategies: dict, accuracy: dict) -> dict:
    teams = sorted(verdicts.get("teams", []), key=lambda t: t.get("cost_s", 0))
    worst = [_call(v) for v in (verdicts.get("worst") or [])[:REPORT_CALLS]]
    best = [_call(v) for v in (verdicts.get("best") or [])[:REPORT_CALLS]]
    lost = round(sum(t.get("cost_s", 0) for t in teams), 1)
    head = worst[0] if worst else None
    headline = (f"The costliest call: {head['driver']} on lap {head['lap']}, "
                f"about {head['cost_s']:.0f} s by the model's estimate."
                if head and head.get("cost_s") else "No call cost more than a second by the model's estimate.")
    sim = accuracy.get("simulator") or {}
    lap = accuracy.get("lap_time") or {}
    win = accuracy.get("pit_window") or {}
    pred = accuracy.get("predictions") or {}
    return {
        "meta": {k: meta.get(k) for k in ("year", "round", "event", "location", "total_laps")},
        "demo": meta.get("year") == DEMO_YEAR,
        "headline": headline,
        "total_lost_s": lost,
        "teams": [{"team": t.get("team"), "grade": t.get("grade"), "cost_s": t.get("cost_s"),
                   "decisions": t.get("decisions")} for t in teams],
        "worst_calls": worst,
        "best_calls": best,
        "whatifs": [{"driver": p.get("driver"), "description": p.get("description"),
                     "position": p.get("position"), "time_delta": p.get("time_delta"),
                     "summary": p.get("summary"), "change": p.get("change")}
                    for p in (presets or [])[:REPORT_WHATIFS]],
        "optimal_plans": [{"label": p.get("label"), "stops": p.get("stops"), "delta": p.get("delta"),
                           "windows": p.get("windows")}
                          for p in (strategies.get("plans") or [])[:REPORT_PLANS]],
        "accuracy": {"lap_rmse": lap.get("rmse"), "pit_window_hit_rate": win.get("hit_rate"),
                     "order_correlation": sim.get("order_correlation"), "time_mae": sim.get("time_mae"),
                     "stop_count_accuracy": pred.get("stop_count_accuracy"),
                     "mean_pit_lap_error": pred.get("mean_pit_lap_error")},
        "misses": accuracy.get("wrong") or [],
        "note": ("Every grade and what-if here is a model estimate from public timing data, "
                 "not a judgement of any team's competence."),
    }
