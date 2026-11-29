"""Regression tests for the code-review findings (Nov 29)."""

from lapzero import demo
from lapzero.config import VERDICT_AGREE_WITHIN
from lapzero.data import Driver, load_practice, load_race, normalize_laps
from lapzero.model import fit_tyre_model
from lapzero.strategy import Start, live_call, search
from lapzero.verdicts import _agrees
from lapzero.whatif import apply_change, run

def test_driver_without_laps_is_out_not_a_crash():
    race = load_race(0, 1)
    race.drivers["DNS"] = Driver("DNS", "Did Not Start", "Nobody", "#999999", None, None, "Did not start")
    try:
        assert live_call(race, "DNS", 5)["action"] == "OUT"
    finally:
        race.drivers.pop("DNS")

def test_practice_keeps_lap1_out_lap():
    raw = demo.weekend(1)["practice"]["FP2"]
    assert normalize_laps(raw, is_race=False).query("lap == 1")["pit_out"].all()
    assert not normalize_laps(raw, is_race=True).query("lap == 1")["pit_out"].any()
    p = load_practice(0, 1)
    assert p.laps.query("lap == 1")["pit_out"].all()

def test_starting_tyre_what_if_runs_from_the_grid():
    race = load_race(0, 1)
    plan = (("MEDIUM", "HARD"), (24,))
    assert apply_change(plan, {"type": "tyre", "driver": "X", "stint": 1, "compound": "SOFT"}, 57)[1] == 0
    r = run(race, [{"type": "tyre", "driver": "ROS", "stint": 1, "compound": "MEDIUM"}])
    assert r["start_lap"] == 0

def test_tyres_past_their_limit_can_still_box():
    m = fit_tyre_model(load_race(0, 1))
    worn = Start(lap=30, compound="HARD", age=m.compounds["HARD"].max_stint + 3, used=frozenset({"HARD"}))
    plans, _ = search(m, None, worn)
    assert plans and plans[0].stops[0] == 31

def test_agree_threshold_matches_config():
    dec = {"kind": "pit"}
    assert _agrees({"action": f"BOX IN {VERDICT_AGREE_WITHIN}", "box_in": VERDICT_AGREE_WITHIN}, dec)
    assert not _agrees({"action": f"BOX IN {VERDICT_AGREE_WITHIN + 1}", "box_in": VERDICT_AGREE_WITHIN + 1}, dec)

def test_offsets_stay_sane_on_partial_fits():
    race = load_race(0, 1)
    for upto in (12, 15, 18, 22):
        m = fit_tyre_model(race, upto_lap=upto)
        for f in m.compounds.values():
            assert -2.5 < f.offset < 2.5
