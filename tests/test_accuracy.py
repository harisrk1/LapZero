"""Phase 6: the Accuracy Record."""

import pytest

from lapzero.accuracy import lap_time_rmse, pit_window_hits, race_accuracy, season_accuracy, summary_sentence
from lapzero.data import load_race


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


def test_lap_time_rmse_uses_unseen_laps(race):
    r = lap_time_rmse(race)
    assert r["train_laps"] == int(57 * 0.6)
    assert r["test_laps"] > 100
    assert 0.2 < r["rmse"] < 0.6


def test_pit_window_hits(race):
    h = pit_window_hits(race)
    assert h["source"].startswith("race model")
    assert 0 <= h["hit_rate"] <= 1 and h["stops"] > 5
    for row in h["detail"]:
        assert row["hit"] == (row["laps_off"] == 0)
        assert not race.neutralised(row["stop"])            # green-flag stops only


def test_race_accuracy_has_wrong_list(race):
    a = race_accuracy(race)
    assert 1 <= len(a["wrong"]) <= 3
    sev = [w["severity"] for w in a["wrong"]]
    assert sev == sorted(sev, reverse=True)
    assert all(w["why"] and w["what"] for w in a["wrong"])
    assert a["simulator"]["order_correlation"] > 0.8


def test_season_and_sentence():
    s = season_accuracy(0)
    assert s["races"] == 3 and len(s["wrong"]) == 3
    assert s["summary"].startswith("Across 3 races, Lap Zero") and s["summary"].endswith(".")
    assert summary_sentence({"races": 0}) == "No races scored yet."
