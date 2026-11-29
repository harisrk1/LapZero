"""Multi-car race simulator: the engine behind the What-If Machine and Verdicts.

Every lap, every car's time comes from the tyre model (``predict_lap``) plus
pit loss on in- and out-laps. Then the cars interact:

- **Traffic:** a car that would pass the car ahead but has a pace advantage
  below ``OVERTAKE_DELTA`` that lap gets stuck ``DIRTY_AIR_GAP`` behind it.
  ``OVERTAKE_DELTA`` is estimated per race from real on-track passes.
- **Safety car:** everyone laps at 1.4x the median lap, and gaps shrink until
  the field is ~0.8 s per position apart. A VSC slows everyone but keeps gaps.
- **Monte Carlo mode:** random lap-time noise and probabilistic passing, run
  many times, gives *probabilities* of each finishing position instead of one
  answer. Monte Carlo just means "simulate many random versions and count
  the outcomes".

The simulator can start from the grid (lap 0) or from the real race state at
any lap L (real cumulative times, tyres and ages), then run forward.

Run ``python -m lapzero.sim --demo`` for the validation report.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np

from .config import (
    DEMO_YEAR, DIRTY_AIR_GAP, DRY_COMPOUNDS, GRID_GAP, LAP1_EXTRA,
    OVERTAKE_DELTA_DEFAULT, OVERTAKE_DELTA_RANGE, OVERTAKE_MIN_PASSES, OVERTAKE_PERCENTILE,
    PASS_GAP_MAX, PASS_IGNORE_MARGIN, PASS_PROBABILITY_SCALE, PIT_IN_SHARE, SC_PACE_FACTOR, SC_RESTART_GAP,
    VSC_PACE_FACTOR,
)
from .data import RaceData, load_race
from .model import TyreModel, model_for
from .strategy import current_state, real_plan

PlanSpec = tuple[tuple[str, ...], tuple[int, ...]]     # (compounds, pit-in laps)


@dataclass
class SimResult:
    start_lap: int
    drivers: list[str]                 # row order of the arrays below
    cum: np.ndarray                    # (n_drivers, n_laps+1): elapsed time at the end of each lap
    laps: np.ndarray                   # lap numbers matching cum columns (start_lap .. T)
    finished: dict[str, bool]
    order: list[str]                   # final classification

    def position(self, driver: str) -> int:
        return self.order.index(driver) + 1

    def final_time(self, driver: str) -> float:
        return float(self.cum[self.drivers.index(driver), -1])

    def gap_series(self, a: str, b: str) -> list[float]:
        """b's time minus a's time at each lap (+ve: a ahead)."""
        ia, ib = self.drivers.index(a), self.drivers.index(b)
        return (self.cum[ib] - self.cum[ia]).tolist()


# --------------------------------------------------------------------------- overtaking
_OD_CACHE: dict[str, tuple[float, int]] = {}


def estimate_overtake_delta(race: RaceData) -> tuple[float, int]:
    """Cached wrapper around :func:`_estimate_overtake_delta`."""
    if race.key not in _OD_CACHE:
        _OD_CACHE[race.key] = _estimate_overtake_delta(race)
    return _OD_CACHE[race.key]


def _estimate_overtake_delta(race: RaceData) -> tuple[float, int]:
    """Pace advantage needed to pass, from this race's real on-track passes.

    A pass: car A was directly behind B (within 1.5 s) at the end of a lap and
    ahead of B one lap later, with neither car pitting and the lap green. The
    advantage is B's lap time minus A's. We take the 20th percentile: "passes
    start to happen at about this much pace advantage".
    """
    laps = race.laps
    by_lap = {lap: d.sort_values("end_time_s") for lap, d in laps.groupby("lap")}
    pitting = laps["pit_in"] | laps["pit_out"]
    pit_set = set(zip(laps.loc[pitting, "driver"], laps.loc[pitting, "lap"]))
    deltas = []
    for lap in sorted(by_lap)[2:]:
        prev, cur = by_lap.get(lap - 1), by_lap[lap]
        if prev is None or race.neutralised(lap) or race.neutralised(lap - 1):
            continue
        p_order = prev["driver"].tolist()
        p_end = dict(zip(prev["driver"], prev["end_time_s"]))
        c_pos = {d: i for i, d in enumerate(cur["driver"])}
        lt = dict(zip(cur["driver"], cur["time_s"]))
        for i in range(1, len(p_order)):
            a, b = p_order[i], p_order[i - 1]
            if a not in c_pos or b not in c_pos or c_pos[a] > c_pos[b]:
                continue
            if p_end[a] - p_end[b] > PASS_GAP_MAX:
                continue
            if {(a, lap), (b, lap), (a, lap - 1), (b, lap - 1)} & pit_set:
                continue
            adv = lt[b] - lt[a]
            if np.isfinite(adv) and adv > 0:
                deltas.append(adv)
    if len(deltas) < OVERTAKE_MIN_PASSES:
        return OVERTAKE_DELTA_DEFAULT, len(deltas)
    lo, hi = OVERTAKE_DELTA_RANGE
    return float(np.clip(np.percentile(deltas, OVERTAKE_PERCENTILE), lo, hi)), len(deltas)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + np.exp(-x))


# --------------------------------------------------------------------------- core
_PLANS: dict[str, dict[str, PlanSpec]] = {}


def real_plans(race: RaceData) -> dict[str, PlanSpec]:
    """Every driver's real (compounds, pit laps), cached per race."""
    if race.key not in _PLANS:
        out = {}
        for d in race.drivers:
            if len(race.driver_laps(d)):
                p = real_plan(race, d)
                out[d] = (p.compounds, p.stops)
        _PLANS[race.key] = out
    return dict(_PLANS[race.key])


def _stint_at(plan: PlanSpec, lap: int) -> int:
    """Index of the stint a car is on during ``lap``."""
    return sum(1 for s in plan[1] if s < lap)


def _lap_times(model: TyreModel, driver: str, plan: PlanSpec, start_lap: int, start_age: int,
               statuses: dict[int, str | None]) -> tuple[np.ndarray, np.ndarray]:
    """(green pace, pit loss) per lap for laps start_lap+1..T, kept separate so a
    neutralised lap can replace the pace but keep the pit loss. Vectorised per stint."""
    T = model.total_laps
    laps = np.arange(start_lap + 1, T + 1)
    pace = np.empty(len(laps))
    pit = np.zeros(len(laps))
    comps, stops = plan
    later = [s for s in stops if s > start_lap]
    k0 = len(comps) - 1 - len(later)                  # stint index during lap start_lap+1
    bounds = [start_lap] + later + [T]
    for n, (lo, hi) in enumerate(zip(bounds[:-1], bounds[1:])):
        comp = comps[min(k0 + n, len(comps) - 1)]
        if comp not in DRY_COMPOUNDS:                 # wet/unknown: fall back to the reference
            comp = model.reference
        idx = slice(lo - start_lap, hi - start_lap)
        ages = np.arange(1, hi - lo + 1) + (start_age if n == 0 else 0)
        pace[idx] = model.predict_lap(driver, comp, ages, laps[idx])
    for s_lap in later:
        if s_lap >= T:
            continue
        loss = model.pit_loss_under(statuses.get(s_lap))
        i = s_lap - start_lap - 1
        pit[i] += PIT_IN_SHARE * loss
        if i + 1 < len(laps):
            pit[i + 1] += (1 - PIT_IN_SHARE) * loss   # the out-lap
    return pace, pit


_CTX: dict[tuple, dict] = {}


def _context(race: RaceData, start_lap: int) -> dict:
    """Everything about the real race that every simulation from ``start_lap`` reuses."""
    key = (race.key, start_lap)
    if key in _CTX:
        return _CTX[key]
    T = race.total_laps
    last_lap = race.laps.groupby("driver")["lap"].max().to_dict()
    finishers = {d for d, v in race.drivers.items() if v.status != "Retired" and last_lap.get(d, 0) >= T - 1}
    if start_lap == 0:
        drivers = sorted([d for d in race.drivers if d in last_lap], key=lambda d: race.drivers[d].grid or 99)
        cum0 = [GRID_GAP * i for i in range(len(drivers))]
        ages0 = [0] * len(drivers)
    else:
        at = race.laps[race.laps["lap"] == start_lap].set_index("driver")
        drivers = sorted(at.index, key=lambda d: at.loc[d, "end_time_s"])
        cum0 = [float(at.loc[d, "end_time_s"]) for d in drivers]
        ages0 = [current_state(race, d, start_lap).age for d in drivers]
    slow = race.laps[~race.laps["pit_in"] & ~race.laps["pit_out"]].groupby("lap")["time_s"].median()
    ctx = {"drivers": drivers, "cum0": cum0, "ages0": ages0, "last_lap": last_lap,
           "finishers": finishers, "plans": real_plans(race),
           "real_slow": {int(k): float(v) for k, v in slow.items()},
           "real_status": {lap: race.neutralised(lap) for lap in range(T + 1)},
           "neutralised": {lap: st for lap, st in race.track_status_by_lap.items() if st in ("SC", "VSC", "RED")}}
    if len(_CTX) > 512:
        _CTX.clear()
    _CTX[key] = ctx
    return ctx


def simulate_race(race: RaceData, plans: dict[str, PlanSpec] | None = None,
                  model: TyreModel | None = None, start_lap: int = 1, mc: bool = False,
                  rng: np.random.Generator | None = None, overtake_delta: float | None = None,
                  neutralised: dict[int, str] | None = None, retirements: bool = True) -> SimResult:
    """Simulate the race from the end of ``start_lap`` (0 = from the grid).

    ``plans`` overrides drivers' strategies (default: what they really did).
    ``neutralised`` maps lap -> 'SC'/'VSC' (default: the real race's).
    """
    model = model or model_for(race)
    T = race.total_laps
    ctx = _context(race, start_lap)
    plans = {**ctx["plans"], **(plans or {})}
    if overtake_delta is None:
        overtake_delta = estimate_overtake_delta(race)[0]
    if neutralised is None:
        neutralised = ctx["neutralised"]
    rng = rng or np.random.default_rng(0)
    noise_sd = model.rmse if np.isfinite(model.rmse) else 0.3

    drivers = ctx["drivers"]
    retire_after = [ctx["last_lap"][d] if retirements and d not in ctx["finishers"] else T for d in drivers]
    statuses = {lap: neutralised.get(lap) for lap in range(T + 1)}
    n, L = len(drivers), T - start_lap
    pace, pit = np.zeros((n, L)), np.zeros((n, L))
    for i, d in enumerate(drivers):
        pace[i], pit[i] = _lap_times(model, d, plans[d], start_lap, ctx["ages0"][i], statuses)
    if start_lap == 0:
        pace[:, 0] += LAP1_EXTRA
    if mc:
        pace = pace + rng.normal(0.0, noise_sd, size=pace.shape)
    pace_l, pit_l = pace.T.tolist(), pit.T.tolist()          # plain floats: fast inner loop
    stop_laps = [set(plans[d][1]) for d in drivers]
    uniform = rng.random((L, n, n)).tolist() if mc else None
    k_scale = 1.0 / PASS_PROBABILITY_SCALE

    cum = np.zeros((n, L + 1))
    cur = list(ctx["cum0"])
    cum[:, 0] = cur
    for j in range(L):
        lap = start_lap + 1 + j
        status = statuses.get(lap)
        alive = [i for i in range(n) if lap <= retire_after[i]]
        p_lap, x_lap = pace_l[j], pit_l[j]
        if status:
            green = float(np.median([p_lap[i] for i in alive])) if alive else 0.0
            observed = ctx["real_slow"].get(lap) if ctx["real_status"].get(lap) == status else None
            factor = VSC_PACE_FACTOR if status == "VSC" else SC_PACE_FACTOR
            slow = observed if observed is not None and np.isfinite(observed) else factor * green
        order = sorted(alive, key=cur.__getitem__)
        new = list(cur)
        placed: list[int] = []                                   # car indices, in road order
        for i in order:
            pit_now = lap in stop_laps[i] or (lap - 1) in stop_laps[i]
            if status in ("SC", "RED"):
                n_i = cur[i] + slow + x_lap[i]
                if placed:
                    ahead = new[placed[-1]]
                    n_i = max(n_i, ahead)                        # no passing under the SC
                    n_i = ahead + max(SC_RESTART_GAP, 0.5 * (n_i - ahead))
            elif status == "VSC":
                n_i = cur[i] + slow + x_lap[i]
            else:
                n_i = cur[i] + p_lap[i] + x_lap[i]
                for k in reversed(placed):                       # try to pass, one car at a time
                    if n_i >= new[k] + DIRTY_AIR_GAP:
                        break
                    if pit_now or lap in stop_laps[k] or (lap - 1) in stop_laps[k] or n_i < new[k] - PASS_IGNORE_MARGIN:
                        continue                                 # pit-lane swaps aren't overtakes
                    advantage = (new[k] - cur[k]) - (n_i - cur[i])
                    if mc:
                        passed = uniform[j][i][k] < 1.0 / (1.0 + np.exp(-(advantage - overtake_delta) * k_scale))
                    else:
                        passed = advantage >= overtake_delta
                    if not passed:
                        n_i = new[k] + DIRTY_AIR_GAP
                        break
            new[i] = n_i
            # keep `placed` in road order (insertion; at most a few swaps)
            pos = len(placed)
            while pos > 0 and new[placed[pos - 1]] > n_i:
                pos -= 1
            placed.insert(pos, i)
        cur = new
        cum[:, j + 1] = cur

    finished = {d: retire_after[i] >= T for i, d in enumerate(drivers)}
    fin = sorted([d for d in drivers if finished[d]], key=lambda d: cum[drivers.index(d), -1])
    dnf = sorted([d for d in drivers if not finished[d]], key=lambda d: -retire_after[drivers.index(d)])
    return SimResult(start_lap, drivers, cum, np.arange(start_lap, T + 1), finished, fin + dnf)


# --------------------------------------------------------------------------- validation
def spearman(a: list[float], b: list[float]) -> float:
    """Spearman rank correlation: Pearson correlation of the two rankings.

    +1 means the same order, 0 no relation, -1 reversed.
    """
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    if len(ra) < 2 or ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def validate(race: RaceData, model: TyreModel | None = None) -> dict:
    """Replay every driver's real strategy from lap 1 and compare with reality."""
    model = model or model_for(race)
    od, n_passes = estimate_overtake_delta(race)
    res = simulate_race(race, model=model, start_lap=1, overtake_delta=od)
    T = race.total_laps
    real_end = race.laps[race.laps["lap"] == T].set_index("driver")["end_time_s"]
    common = [d for d in real_end.index if res.finished.get(d)]
    real_t = [float(real_end[d]) for d in common]
    sim_t = [res.final_time(d) for d in common]
    errors = {d: s - r for d, s, r in zip(common, sim_t, real_t)}
    real_pos = {d: i + 1 for i, d in enumerate(sorted(common, key=lambda d: real_end[d]))}
    sim_pos = {d: i + 1 for i, d in enumerate(sorted(common, key=lambda d: res.final_time(d)))}
    return {
        "order_correlation": round(spearman(real_t, sim_t), 3),
        "time_mae": round(float(np.mean(np.abs(list(errors.values())))), 2),
        "finishers": len(common),
        "overtake_delta": round(od, 3), "passes_seen": n_passes,
        "position_errors": {d: sim_pos[d] - real_pos[d] for d in common},
        "time_errors": {d: round(e, 2) for d, e in errors.items()},
    }


def monte_carlo(race: RaceData, plans: dict[str, PlanSpec] | None = None, runs: int = 200,
                start_lap: int = 1, model: TyreModel | None = None, seed: int = 0,
                **kw) -> dict[str, list[float]]:
    """Probability of each finishing position for every driver."""
    model = model or model_for(race)
    rng = np.random.default_rng(seed)
    od = estimate_overtake_delta(race)[0]
    counts: dict[str, np.ndarray] = {}
    for _ in range(runs):
        res = simulate_race(race, plans, model, start_lap, mc=True, rng=rng, overtake_delta=od, **kw)
        for pos, d in enumerate(res.order):
            counts.setdefault(d, np.zeros(len(res.order)))[pos] += 1
    return {d: (c / runs).round(4).tolist() for d, c in counts.items()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Simulator validation report.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=0, help="0 = every demo round")
    a = p.parse_args(argv)
    year = DEMO_YEAR if a.demo else a.year
    rounds = [a.round] if a.round else [1, 2, 3]
    for rnd in rounds:
        race = load_race(year, rnd)
        v = validate(race)
        print(f"{race.meta['event']}: order correlation {v['order_correlation']:+.3f}, "
              f"time MAE {v['time_mae']:.2f} s, OVERTAKE_DELTA {v['overtake_delta']:.2f} s "
              f"(from {v['passes_seen']} passes)")


if __name__ == "__main__":
    main()
