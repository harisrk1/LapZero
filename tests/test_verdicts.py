"""Phase 8: Verdicts."""

import pytest

from lapzero.data import load_race
from lapzero.sim import real_plans
from lapzero.verdicts import DISCLAIMER, decisions, grade, race_verdicts, season_table, verdict


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


@pytest.fixture(scope="module")
def rv(race):
    return race_verdicts(race, with_confidence=False)


def test_grades():
    assert [grade(x) for x in (0.0, 0.49, 0.5, 1.4, 2.9, 5.9, 9.9, 10.0, 40)] == \
        ["A+", "A+", "A", "A", "B", "C", "D", "F", "F"]


def test_every_decision_is_covered(race):
    decs = decisions(race)
    n_stops = sum(len(p[1]) for p in real_plans(race).values())
    assert sum(d["kind"] == "pit" for d in decs) == n_stops
    sc = [d for d in decs if d["kind"] == "sc_no_pit"]
    assert sc and all(d["lap"] == 31 for d in sc)


def test_verdict_fields(rv):
    for v in rv["verdicts"]:
        assert v["cost_s"] >= 0 and v["grade"] in {"A+", "A", "B", "C", "D", "F"}
        assert v["note"] == DISCLAIMER and v["radio"]["expert"] and v["radio"]["beginner"]
        assert "model estimate" in v["note"].lower()
        if v["cost_s"] > 0:
            assert v["best_alternative"]["time_gain"] == pytest.approx(v["cost_s"])


def test_missed_sc_window_is_flagged_and_matches_call(rv):
    missed = [v for v in rv["verdicts"] if "Missed SC window" in v["tags"]]
    assert missed
    for v in missed:
        assert v["kind"] == "sc_no_pit" and v["cost_s"] >= 1.5
        assert v["call_at_time"]["action"].startswith("BOX")   # the engine said stop


def test_team_cards_and_worst(rv):
    costs = [t["cost_s"] for t in rv["teams"]]
    assert costs == sorted(costs)
    assert sum(t["decisions"] for t in rv["teams"]) == len(rv["verdicts"])
    worst = [v["cost_s"] for v in rv["worst"]]
    assert worst == sorted(worst, reverse=True) and len(worst) == 3


def test_confidence_runs(race):
    dec = next(d for d in decisions(race) if d["kind"] == "sc_no_pit")
    v = verdict(race, dec, with_confidence=True)
    assert v["confidence"] in {"low", "medium", "high"} and 0 <= v["confidence_share"] <= 1


def test_season_table():
    st = season_table(0)
    assert len(st["table"]) == 10 and all(t["races"] >= 1 for t in st["table"])
    assert len(st["worst_calls"]) == 3
