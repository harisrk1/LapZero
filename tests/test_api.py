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
    assert client.get("/api/verdicts/season", params={"year": 0}).status_code == 402   # Pro only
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


def test_landing_assets_are_compressed_and_cached():
    """The 3D front page's library and fonts ship gzipped and cacheable."""
    r = client.get("/vendor/three.module.min.js", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
    assert "max-age=" in r.headers.get("cache-control", "")
    f = client.get("/fonts/archivo-var-latin.woff2")
    assert f.status_code == 200 and "max-age=" in f.headers.get("cache-control", "")
    # App pages and data are not long-cached: they change with each publish.
    assert "max-age" not in client.get("/api/config").headers.get("cache-control", "")
    page = client.get("/").text
    assert '"three": "/vendor/three.module.min.js"' in page
