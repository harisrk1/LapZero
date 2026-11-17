"""Phase 3: race-start optimizer and pit windows."""

import time

import numpy as np
import pytest

from lapzero.config import MIN_STINT
from lapzero.data import load_race
from lapzero.model import model_for
from lapzero.strategy import Start, best_by_stops, optimize, plan_time, real_plan, search


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


def _slow_time(model, driver, compounds, stops):
    """Lap-by-lap sum with predict_lap: the reference the fast maths must match."""
    T = model.total_laps
    bounds = [0] + list(stops) + [T]
    t = 0.0
    for k, c in enumerate(compounds):
        for i, lap in enumerate(range(bounds[k] + 1, bounds[k + 1] + 1)):
            t += model.predict_lap(driver, c, i + 1, lap)
    return t + model.pit_loss * len(stops)


def test_closed_form_matches_lap_by_lap(race):
    m = model_for(race)
    for comps, stops in [(("MEDIUM", "HARD"), (22,)), (("SOFT", "MEDIUM", "SOFT"), (15, 35))]:
        assert plan_time(m, "ROS", comps, stops) == pytest.approx(_slow_time(m, "ROS", comps, stops))


def test_optimizer_fast_and_ranked(race):
    t0 = time.perf_counter()
    plans = optimize(race)
    assert time.perf_counter() - t0 < 2.0
    assert 1 <= len(plans) <= 8
    assert [p.total_time for p in plans] == sorted(p.total_time for p in plans)
    assert plans[0].delta == 0
    assert len({p.compounds for p in plans}) == len(plans)         # distinct sequences


def test_plans_respect_rules(race):
    m = model_for(race)
    plans, _ = search(m, None, Start())
    T = race.total_laps
    for p in plans:
        assert len(set(p.compounds)) >= 2                            # two dry compounds
        bounds = [0] + list(p.stops) + [T]
        for k, c in enumerate(p.compounds):
            n = bounds[k + 1] - bounds[k]
            assert MIN_STINT <= n <= m.compounds[c].max_stint
        for (lo, hi), s in zip(p.windows, p.stops):
            assert lo <= s <= hi


def test_best_plan_beats_every_real_plan(race):
    m = model_for(race)
    best = optimize(race, model=m)[0]
    for d in race.drivers:
        rp = real_plan(race, d)
        if race.drivers[d].status == "Finished" and len(set(rp.compounds)) >= 2:
            assert plan_time(m, None, rp.compounds, rp.stops) >= best.total_time - 1e-6


def test_best_plan_matches_brute_force_one_stop(race):
    m = model_for(race)
    plans, _ = search(m, None, Start(), max_stops=1)
    brute = min(plan_time(m, None, (a, b), (p,))
                for a in ("SOFT", "MEDIUM", "HARD") for b in ("SOFT", "MEDIUM", "HARD") if a != b
                for p in range(MIN_STINT, race.total_laps - MIN_STINT + 1)
                if p <= m.compounds[a].max_stint and race.total_laps - p <= m.compounds[b].max_stint)
    assert plans[0].total_time == pytest.approx(brute)


def test_cheap_pit_lap_is_used(race):
    m = model_for(race)
    start = Start(lap=25, compound="MEDIUM", age=25, used=frozenset({"MEDIUM"}))
    loss = np.full(race.total_laps + 1, m.pit_loss)
    loss[26] = m.pit_loss_under("SC")
    plans, curve = search(m, None, start, pit_loss=loss)
    assert plans[0].stops[0] == 26
    assert min(curve, key=curve.get) == 26


def test_best_by_stops_and_real_plan(race):
    plans, _ = search(model_for(race), None, Start())
    by = best_by_stops(plans)
    assert set(by) >= {1, 2}
    rp = real_plan(race, "ROS")
    assert len(rp.compounds) == len(rp.stops) + 1
