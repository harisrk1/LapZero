"""Phase 4: live calls, undercut/threat, simulate(plan), radio."""

import numpy as np
import pytest

from lapzero import radio
from lapzero.data import load_race
from lapzero.model import fit_tyre_model
from lapzero.strategy import current_state, live_call, parse_plan, simulate, undercut


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


def test_sc_lap_produces_a_box_call(race):
    calls = [live_call(race, d, 31) for d in race.drivers]
    assert any(c["action"] == "BOX" for c in calls)            # the Phase 4 check
    boxed = [c for c in calls if c["action"] == "BOX"]
    assert all(c["status"] == "SC" for c in boxed)
    assert all(c["pit_loss"] < 15 for c in boxed)               # SC discount applied


def test_call_structure_and_consistency(race):
    c = live_call(race, "KAI", 15)
    assert c["action"] in {"BOX", "STAY OUT"} or c["action"].startswith("BOX IN ")
    assert min(c["deltas"].values()) == 0
    assert c["confidence"] in {"low", "medium", "high"}
    assert c["model_upto_lap"] == 15                           # no peeking at later laps
    if c["action"].startswith("BOX IN"):
        assert c["deltas"][f"box_in_{c['box_in']}"] == 0


def test_no_double_stop_after_fresh_tyres(race):
    stopped = race.laps[race.laps["pit_in"] & (race.laps["lap"] < 50)].iloc[0]
    c = live_call(race, stopped["driver"], int(stopped["lap"]))
    assert c["action"] != "BOX"


def test_current_state(race):
    s = current_state(race, "ROS", 10)
    assert s.lap == 10 and s.age >= 1 and s.compound in {"SOFT", "MEDIUM", "HARD"}
    pre = current_state(race, "ROS", 0)
    assert pre.compound is None


def test_undercut_maths(race):
    m = fit_tyre_model(race)
    u = undercut(race, m, "KAI", 17, "HARD")
    for side, key in (("ahead", "on"), ("behind", "threat")):
        if u[side]:
            assert u[side][key] == (u[side]["gain"] > u[side]["gap"])


def test_retired_driver(race):
    assert live_call(race, "NOV", 50)["action"] == "OUT"
    with pytest.raises(KeyError):
        live_call(race, "XXX", 10)


def test_parse_and_simulate(race):
    assert parse_plan("m-h:24") == (("MEDIUM", "HARD"), (24,))
    assert parse_plan("S-M-S:15,35")[1] == (15, 35)
    for bad in ("M-H", "X-H:3", "M-H:30,20", "S-M-S:40,20"):
        with pytest.raises(ValueError):
            parse_plan(bad)
    r = simulate(race, "M-H:24")
    assert r["delta"] >= 0 and r["warnings"] == []
    assert simulate(race, "M-M:24")["warnings"]                # one compound only
    assert simulate(race, "H-M:50")["warnings"] or simulate(race, "H-M:50")["delta"] > 0
    with pytest.raises(ValueError):
        simulate(race, "M-H:57")


def test_radio_both_variants(race):
    seen = set()
    for lap in (15, 20, 31, 45):
        for d in race.drivers:
            c = live_call(race, d, lap)
            msg = radio.call(race, c)
            assert msg["expert"] and msg["beginner"] and msg["expert"] != msg["beginner"]
            seen.add(c["action"].split(" IN ")[0])
            if c["action"] == "BOX" and c["status"] == "SC":
                assert "safety car" in msg["beginner"].lower()
    assert {"BOX", "STAY OUT"} <= seen
    assert radio.surname(race, "ROS") == "Rossi"
    assert "Retired" in radio.call(race, {"action": "OUT"})["expert"]


def test_partial_fit_does_not_explode(race):
    m = fit_tyre_model(race, upto_lap=10)
    soft = m.compounds["SOFT"]
    assert soft.data_max_age is not None
    assert float(soft.delta(25)) < 4.0                         # was ~8 s before the blend
    ages = np.arange(0, 30)
    loop = [sum(float(soft.delta(a)) for a in range(s + 1, s + 11)) for s in ages]
    assert np.allclose(soft.cum(ages, ages + 10), loop)
