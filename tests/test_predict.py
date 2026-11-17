"""Phase 9: pre-race predictions and locking."""

import json
from datetime import datetime, timezone

import pytest

from lapzero import predict as P
from lapzero.data import load_practice, load_race


@pytest.fixture
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PREDICTIONS_DIR", tmp_path)
    monkeypatch.setattr(P, "BACKTEST_DIR", tmp_path / "backtests")
    return tmp_path


def test_long_runs_recover_wear():
    lr = P.fit_long_runs(P.long_runs(load_practice(0, 1)))
    for c, lo, hi in (("SOFT", 0.05, 0.13), ("MEDIUM", 0.03, 0.09), ("HARD", 0.015, 0.07)):
        assert lo < lr["compounds"][c]["b"] < hi
    assert all(0.6 <= m <= 1.6 for m in lr["teams"].values())


def test_long_run_definition():
    runs = P.long_runs(load_practice(0, 1))
    assert (runs.groupby("run").size() >= 5).all()
    assert not runs["pit_in"].any() and not runs["pit_out"].any()


def test_prediction_content():
    pr = P.predict(0, 1, runs=60)
    assert pr["best"]["label"] and len(pr["alternatives"]) == 3
    probs = [t["probability"] for t in pr["probabilities"]]
    assert probs == sorted(probs, reverse=True) and sum(probs) <= 1.0
    assert len(pr["teams"]) == 10 and all(t["first_window"] for t in pr["teams"].values() if t["n_stops"])


def test_lock_refuses_after_race_start(tmp_dirs):
    before = datetime(2026, 3, 7, tzinfo=timezone.utc)
    after = datetime(2026, 3, 8, 15, tzinfo=timezone.utc)
    rec = P.lock(0, 1, now=before, runs=30)
    assert (tmp_dirs / "0_1.json").exists()
    assert rec["sha256"] == P.fingerprint(rec["prediction"])
    with pytest.raises(P.PredictionLocked):
        P.lock(0, 1, now=after, runs=30)                     # the Phase 9 check
    saved = json.loads((tmp_dirs / "0_1.json").read_text())
    assert saved["prediction"]["created_utc"] == before.isoformat()   # untouched


def test_tampering_is_detected(tmp_dirs):
    P.lock(0, 1, now=datetime(2026, 3, 1, tzinfo=timezone.utc), runs=30)
    f = tmp_dirs / "0_1.json"
    rec = json.loads(f.read_text())
    assert P.load_prediction(0, 1)["verified"]
    rec["prediction"]["best"]["label"] = "S-H"
    f.write_text(json.dumps(rec))
    assert not P.load_prediction(0, 1)["verified"]


def test_backtest_is_separate_and_scored(tmp_dirs):
    rec = P.lock(0, 1, backtest=True, runs=30)
    assert rec["prediction"]["backtest"] and (tmp_dirs / "backtests" / "0_1.json").exists()
    sc = P.score(rec["prediction"], load_race(0, 1))
    assert 0 <= sc["stop_count_accuracy"] <= 1 and sc["mean_pit_lap_error"] >= 0
