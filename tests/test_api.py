"""Phase 11: every API endpoint (TestClient, demo data)."""

import pytest
from fastapi.testclient import TestClient

from lapzero.api import app

client = TestClient(app)


def ok(path, **kw):
    r = client.get(path, params=kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_config_and_schedule():
    assert ok("/api/config")["demo_year"] == 0
    s = ok("/api/schedule", year=0)
    assert len(s["races"]) == 3 and all(r["published"] for r in s["races"])


def test_race_serves_published_json():
    r = ok("/api/race", year=0, round=1)
    assert r["meta"]["event"] == "Port Aurora Grand Prix"
    assert r["strategies"]["plans"] and r["model"]["pit_loss"] > 15


def test_call_both_radio_modes():
    c = ok("/api/call", year=0, round=1, driver="kai", lap=31)
    assert c["action"] == "BOX" and c["radio"]["expert"] and c["radio"]["beginner"]


def test_simulate():
    s = ok("/api/simulate", year=0, round=1, plan="M-H:24")
    assert s["delta"] >= 0


def test_whatif_post_and_presets():
    r = client.post("/api/whatif", json={"year": 0, "round": 1,
                                         "changes": [{"driver": "KAI", "change": "add:31:M"}]})
    assert r.status_code == 200 and r.json()["position"]["gained"] > 0
    assert len(ok("/api/whatif/presets", year=0, round=1)) == 3


def test_verdicts_prediction_accuracy_home():
    assert ok("/api/verdicts", year=0, round=1)["verdicts"]
    assert ok("/api/verdicts/season", year=0)["table"]
    p = ok("/api/prediction", year=0, round=1)
    assert p["verified"] and p["score"]["stop_count_accuracy"] is not None
    a = ok("/api/accuracy", year=0)
    assert a["summary"].startswith("Across 3 races")
    h = ok("/api/home", year=0)
    assert h["latest"]["race"]["round"] == 3


@pytest.mark.parametrize("path,params,status", [
    ("/api/race", {"year": 0, "round": 9}, 404),
    ("/api/call", {"year": 0, "round": 1, "driver": "ZZZ", "lap": 3}, 404),
    ("/api/simulate", {"year": 0, "round": 1, "plan": "X-Y"}, 400),
    ("/api/simulate", {"year": 0, "round": 1}, 400),
    ("/api/race", {"year": "abc"}, 422),
])
def test_friendly_errors(path, params, status):
    r = client.get(path, params=params)
    assert r.status_code == status
    assert "error" in r.json() and "Traceback" not in r.text


def test_whatif_errors_are_friendly():
    r = client.post("/api/whatif", json={"year": 0, "round": 1,
                                         "changes": [{"driver": "KAI", "change": "remove:3"}]})
    assert r.status_code == 400 and "didn't stop" in r.json()["error"]
