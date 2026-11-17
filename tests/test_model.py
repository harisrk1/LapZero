"""Phase 2: the tyre model recovers the demo's known truth."""

import numpy as np
import pytest

from lapzero import demo
from lapzero.config import FUEL_EFFECT, MIN_MAX_STINT, PIT_LOSS_FACTOR_SC
from lapzero.data import load_race
from lapzero.model import clean_laps, estimate_pit_loss, explain, fit_tyre_model, fuel_correct, model_for


@pytest.fixture(scope="module", params=[1, 2, 3])
def fitted(request):
    race = load_race(0, request.param)
    return race, fit_tyre_model(race), [r for r in demo.ROUNDS if r[0] == request.param][0][6]


def _truth_delta(c, age, ref, mult):
    t = demo.TRUTH[c]
    return t["offset"] - demo.TRUTH[ref]["offset"] + mult * (t["b"] * age + t["q"] * age ** 2)


def test_wear_curves_match_truth(fitted):
    race, m, mult = fitted
    for c, f in m.compounds.items():
        ages = np.arange(1, int(f.max_stint * 0.8))
        err = np.abs(f.delta(ages) - _truth_delta(c, ages, m.reference, mult))
        assert err.max() < 0.35, (c, err.max())


def test_pit_loss_in_range(fitted):
    race, m, _ = fitted
    assert 18 <= m.pit_loss <= 28
    assert abs(m.pit_loss - demo.TRUTH_PIT_LOSS) < 1.5
    assert m.pit_loss_under("SC") == pytest.approx(m.pit_loss * PIT_LOSS_FACTOR_SC)


def test_fit_quality_and_uncertainty(fitted):
    race, m, _ = fitted
    assert m.rmse < 0.4                       # demo noise is 0.25 s
    for f in m.compounds.values():
        assert f.fitted and f.se_b is not None and f.se_b > 0
        assert f.max_stint >= MIN_MAX_STINT and f.b >= 0
    assert m.compounds[m.reference].offset == 0.0


def test_clean_laps_rules():
    race = load_race(0, 1)
    c = clean_laps(race.laps)
    assert (c["lap"] > 1).all() and not c["pit_in"].any() and not c["pit_out"].any()
    assert not c["lap"].isin(range(31, 35)).any()          # SC laps removed
    med = c.groupby("driver")["time_s"].transform("median")
    assert (c["time_s"] <= 1.07 * med + 1e-9).all()


def test_fuel_correction():
    assert fuel_correct(100.0, 57, 57) == 100.0
    assert fuel_correct(100.0, 7, 57) == pytest.approx(100.0 - FUEL_EFFECT * 50)


def test_stint_cost_closed_form_matches_loop():
    m = fit_tyre_model(load_race(0, 1))
    for c in m.compounds:
        for start, n in [(0, 1), (0, 20), (5, 12), (17, 3)]:
            loop = sum(m.compounds[c].delta(a) for a in range(start + 1, start + n + 1))
            assert m.stint_cost(c, start, n) == pytest.approx(loop)
    arr = m.stint_cost("HARD", np.array([0, 3]), np.array([10, 10]))
    assert arr.shape == (2,)


def test_predict_lap_close_to_real_clean_laps():
    race = load_race(0, 1)
    m = fit_tyre_model(race)
    c = clean_laps(race.laps)
    pred = np.array([m.predict_lap(r.driver, r.compound, r.tyre_age, r.lap) for r in c.itertuples()])
    assert np.sqrt(np.mean((pred - c["time_s"].to_numpy()) ** 2)) < 0.45


def test_early_fit_falls_back_to_priors_safely():
    race = load_race(0, 1)
    m = fit_tyre_model(race, upto_lap=6)
    assert set(m.compounds) == {"SOFT", "MEDIUM", "HARD"}
    for f in m.compounds.values():
        assert -2 < f.offset < 3 and 0 <= f.b < 0.5
    assert m.notes                                         # it says what it assumed
    nothing = fit_tyre_model(race, upto_lap=1)
    assert not any(f.fitted for f in nothing.compounds.values())


def test_pit_loss_fallback_when_few_stops():
    race = load_race(0, 1)
    loss, n = estimate_pit_loss(race, upto_lap=5)
    assert n < 3 and loss == 22.0


def test_cache_and_explain():
    race = load_race(0, 1)
    assert model_for(race) is model_for(race)
    assert "Pit loss" in explain(model_for(race))
