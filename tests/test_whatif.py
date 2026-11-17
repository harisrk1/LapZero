"""Phase 7: the What-If Machine."""

import time

import pytest

from lapzero.data import load_race
from lapzero.whatif import (
    WhatIfError, apply_change, change_to_text, check_plan, parse_change, presets, run,
)
from lapzero.model import model_for


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


def test_parse_round_trip():
    for text in ("move:24>18", "add:31:M", "remove:31", "tyre:2:H"):
        assert change_to_text(parse_change(text, "ROS")) == text
    assert parse_change("pit:18", "X")["type"] == "add"
    with pytest.raises(WhatIfError):
        parse_change("teleport:3", "X")


def test_apply_change_rules():
    plan = (("MEDIUM", "HARD"), (24,))
    assert apply_change(plan, {"type": "move", "driver": "X", "from": 24, "to": 18}, 57) == ((("MEDIUM", "HARD"), (18,)), 18)
    new, first = apply_change(plan, {"type": "add", "driver": "X", "lap": 40, "compound": "SOFT"}, 57)
    assert new == (("MEDIUM", "HARD", "SOFT"), (24, 40)) and first == 40
    assert apply_change(plan, {"type": "remove", "driver": "X", "lap": 24}, 57)[0] == (("MEDIUM",), ())
    assert apply_change(plan, {"type": "tyre", "driver": "X", "stint": 2, "compound": "SOFT"}, 57)[1] == 24
    for bad in ({"type": "move", "driver": "X", "from": 10, "to": 5},
                {"type": "add", "driver": "X", "lap": 24},
                {"type": "remove", "driver": "X", "lap": 3},
                {"type": "tyre", "driver": "X", "stint": 5, "compound": "SOFT"}):
        with pytest.raises(WhatIfError):
            apply_change(plan, bad, 57)


def test_sc_stop_what_if_makes_racing_sense(race):
    # KAI stopped on lap 20 and ran hards long; a cheap SC stop on lap 31 should help.
    t0 = time.perf_counter()
    r = run(race, [{"type": "add", "driver": "KAI", "lap": 31, "compound": "MEDIUM"}])
    assert time.perf_counter() - t0 < 1.0                       # the Phase 7 check
    assert r["position"]["gained"] > 0 and r["time_delta"] < 0
    assert "safety car" in r["summary"]["expert"]
    assert len(r["gap_chart"]["laps"]) == len(r["gap_chart"]["delta"])
    assert r["gap_chart"]["delta"][0] == 0                      # identical until the change
    assert r["warnings"] == []


def test_unchanged_drivers_keep_their_plans(race):
    r = run(race, [{"type": "move", "driver": "KAI", "from": 20, "to": 17}])
    assert r["start_lap"] == 16
    assert {o["driver"] for o in r["order"]} == set(race.drivers)


def test_rival_change_and_illegal_warning(race):
    r = run(race, [{"type": "move", "driver": "KAI", "from": 20, "to": 17},
                   {"type": "move", "driver": "OKO", "from": 18, "to": 16}])
    assert r["driver"] == "KAI"
    bad = run(race, [{"type": "remove", "driver": "ROS", "lap": 31}])
    assert bad["warnings"]
    assert check_plan((("MEDIUM", "HARD"), (24,)), model_for(race), 57) == []


def test_errors(race):
    with pytest.raises(WhatIfError):
        run(race, [])
    with pytest.raises(WhatIfError):
        run(race, [{"type": "add", "driver": "NOV", "lap": 50, "compound": "SOFT"}])   # retired
    with pytest.raises(WhatIfError):
        run(race, [{"type": "add", "driver": "ZZZ", "lap": 5}])


def test_monte_carlo(race):
    t0 = time.perf_counter()
    r = run(race, [{"type": "add", "driver": "KAI", "lap": 31, "compound": "MEDIUM"}], mc=True)
    assert time.perf_counter() - t0 < 5.0
    m = r["monte_carlo"]
    assert sum(m["whatif"]) == pytest.approx(1.0) and 0 <= m["p_better"] <= 1


def test_presets_are_legal_and_distinct(race):
    ps = presets(race)
    assert len(ps) == 3 and len({p["driver"] for p in ps}) == 3
    assert all(p["position"]["gained"] != 0 for p in ps)
