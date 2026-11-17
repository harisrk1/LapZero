"""Phase 1: demo weekend + normalize()."""

import pandas as pd
import pytest

from lapzero import demo
from lapzero.data import LAP_COLUMNS, DataUnavailable, load_practice, load_race, normalize_laps, schedule


@pytest.fixture(scope="module")
def race():
    return load_race(0, 1)


def test_demo_has_fastf1_shape():
    w = demo.weekend(1)
    laps = w["laps"]
    for col in ("Driver", "Team", "LapNumber", "LapTime", "Time", "Stint", "Compound",
                "TyreLife", "PitInTime", "PitOutTime", "TrackStatus", "Position"):
        assert col in laps.columns
    assert pd.api.types.is_timedelta64_dtype(laps["LapTime"])
    assert pd.api.types.is_timedelta64_dtype(laps["Time"])
    assert laps["LapNumber"].dtype == float
    assert laps.loc[laps["LapNumber"] == 1, "LapTime"].isna().all()  # like FastF1
    assert set(w["results"].columns) >= {"Abbreviation", "FullName", "TeamName", "TeamColor",
                                         "Position", "GridPosition", "Status"}


def test_demo_is_deterministic():
    a, b = demo.weekend(1)["laps"], demo.weekend(1)["laps"]
    pd.testing.assert_frame_equal(a, b)


def test_normalized_columns_and_recovery(race):
    assert list(race.laps.columns) == LAP_COLUMNS
    assert race.laps["time_s"].notna().all()          # lap-1 and dropped times recovered
    lap1 = race.laps[race.laps["lap"] == 1]["time_s"]
    assert (lap1 > 90).all() and (lap1 < 110).all()


def test_race_story(race):
    assert race.total_laps == 57 and len(race.drivers) == 20
    assert {race.track_status_by_lap[l] for l in range(31, 35)} == {"SC"}
    assert race.neutralised(32) == "SC" and race.neutralised(10) is None
    retired = [d for d in race.drivers.values() if d.status == "Retired"]
    assert len(retired) == 1 and race.driver_laps(retired[0].code)["lap"].max() < 57
    stops = race.laps.groupby("driver")["pit_in"].sum()
    assert {1, 2} <= set(stops)                       # mixed 1- and 2-stop strategies


def test_positions_are_a_permutation_every_lap(race):
    for _, d in race.laps.groupby("lap"):
        assert sorted(d["position"].astype(int)) == list(range(1, len(d) + 1))


def test_pit_flags_and_stints(race):
    d = race.laps
    after_in = d[d.groupby("driver")["pit_in"].shift(1, fill_value=False)]
    assert after_in["pit_out"].all() and (after_in["tyre_age"] == 1).all()
    assert not d.loc[d["lap"] == 1, "pit_out"].any()


def test_on_track_overtakes_exist(race):
    passes = 0
    for lap in range(3, 30):
        a, b = race.laps[race.laps["lap"] == lap - 1], race.laps[race.laps["lap"] == lap]
        moved = b.set_index("driver")["position"] < a.set_index("driver")["position"]
        pitted = set(a[a["pit_in"]]["driver"]) | set(b[b["pit_in"] | b["pit_out"]]["driver"])
        passes += sum(1 for drv, m in moved.items() if m and drv not in pitted)
    assert passes > 0


def test_normalize_handles_missing_stint_and_unknown_compound():
    raw = demo.weekend(1)["laps"].head(30).copy()
    raw["Stint"] = float("nan")
    raw["TyreLife"] = float("nan")
    raw.loc[0, "Compound"] = "TEST_UNKNOWN"
    out = normalize_laps(raw)
    assert out["stint"].min() == 1 and out["tyre_age"].min() == 1
    assert "UNKNOWN" in set(out["compound"])


def test_practice_and_schedule():
    p = load_practice(0, 1)
    assert set(p.laps["session"]) == {"FP1", "FP2", "FP3"}
    assert len(schedule(0)) == 3
    with pytest.raises(LookupError):
        load_race(0, 99)


def test_data_unavailable_is_lookup_error():
    assert issubclass(DataUnavailable, LookupError)
