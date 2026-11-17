"""Phase 5: multi-car race simulator."""

import time

import numpy as np
import pytest

from lapzero.config import DIRTY_AIR_GAP
from lapzero.data import load_race
from lapzero.model import model_for
from lapzero.sim import (
    estimate_overtake_delta, monte_carlo, real_plans, simulate_race, spearman, validate,
)


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


@pytest.mark.parametrize("rnd", [1, 2, 3])
def test_validation_passes(rnd):
    v = validate(load_race(0, rnd))
    assert v["order_correlation"] > 0.8                       # the Phase 5 check
    assert v["time_mae"] < 8.0


def test_start_state_matches_reality(race):
    res = simulate_race(race, start_lap=20)
    at = race.laps[race.laps["lap"] == 20].set_index("driver")["end_time_s"]
    for d in res.drivers:
        assert res.cum[res.drivers.index(d), 0] == pytest.approx(at[d])
    assert res.laps[0] == 20 and res.laps[-1] == race.total_laps


def test_retirement_is_kept(race):
    res = simulate_race(race, start_lap=1)
    assert res.order[-1] == "NOV" and not res.finished["NOV"]
    full = simulate_race(race, start_lap=1, retirements=False)
    assert full.finished["NOV"]


def test_traffic_blocks_small_pace_advantage(race):
    """With passing made impossible, no car gets past another on a green lap
    unless one of them is pitting."""
    res = simulate_race(race, model=model_for(race), start_lap=5, overtake_delta=99.0)
    stops = {d: set(p[1]) for d, p in real_plans(race).items()}
    alive_until = race.laps.groupby("driver")["lap"].max().to_dict()
    swaps = 0
    for j in range(1, res.cum.shape[1]):
        lap = int(res.laps[j])
        if race.neutralised(lap) or race.neutralised(lap - 1):
            continue
        running = [d for d in res.drivers if alive_until[d] >= lap]
        before = sorted(running, key=lambda d: res.cum[res.drivers.index(d), j - 1])
        after = sorted(running, key=lambda d: res.cum[res.drivers.index(d), j])
        for x in range(len(before)):
            for y in range(x + 1, len(before)):
                a, b = before[x], before[y]                    # a was ahead of b
                busy = {lap, lap - 1} & (stops[a] | stops[b])
                if not busy and after.index(b) < after.index(a):
                    swaps += 1
    assert swaps == 0


def test_safety_car_compresses_field(race):
    res = simulate_race(race, start_lap=28)
    col = {int(l): j for j, l in enumerate(res.laps)}
    def spread(lap):
        c = res.cum[:, col[lap]]
        fin = [i for i, d in enumerate(res.drivers) if res.finished[d]]
        return np.ptp(c[fin])
    assert spread(34) < spread(30)


def test_hypothetical_safety_car(race):
    base = simulate_race(race, start_lap=1, neutralised={})
    with_sc = simulate_race(race, start_lap=1, neutralised={20: "SC", 21: "SC"})
    assert with_sc.final_time(with_sc.order[0]) > base.final_time(base.order[0])


def test_grid_start_and_determinism(race):
    a = simulate_race(race, start_lap=0)
    b = simulate_race(race, start_lap=0)
    assert a.order == b.order and np.allclose(a.cum, b.cum)
    assert a.cum[:, 0].min() == 0


def test_monte_carlo_probabilities_and_speed(race):
    t0 = time.perf_counter()
    probs = monte_carlo(race, runs=200)
    assert time.perf_counter() - t0 < 5.0
    for p in probs.values():
        assert sum(p) == pytest.approx(1.0)
    assert max(probs["ROS"]) > 0.3


def test_overtake_delta_estimate(race):
    od, n = estimate_overtake_delta(race)
    assert n >= 5 and 0.2 <= od <= 2.0
    assert abs(od - 0.75) < 0.4                                 # demo truth is 0.75


def test_spearman():
    assert spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1.0)
    assert spearman([1, 2, 3], [30, 20, 10]) == pytest.approx(-1.0)
    assert np.isnan(spearman([1], [2]))
