"""Phase 10: publishing pipeline."""

import json
import math

import numpy as np

from lapzero.pipeline import clean, publish


def test_clean_makes_json_stable():
    out = clean({"a": np.float64(1.234567891), "b": [np.int64(3), float("nan")], "c": {2, 1},
                 "d": np.bool_(True), 4: np.array([1.0, 2.0])})
    assert out == {"a": 1.2346, "b": [3, None], "c": [1, 2], "d": True, "4": [1.0, 2.0]}
    assert json.dumps(out)
    assert clean(math.inf) is None


def test_publish_is_deterministic(tmp_path):
    a = publish(0, 3, root=tmp_path / "a")
    b = publish(0, 3, root=tmp_path / "b")
    assert set(a) == {"race", "strategies", "verdicts", "whatif_presets", "accuracy"}
    for name in a:
        assert a[name].read_bytes() == b[name].read_bytes(), name


def test_published_contents(tmp_path):
    paths = publish(0, 1, root=tmp_path)
    race = json.loads(paths["race"].read_text())
    assert race["meta"]["total_laps"] == 57 and len(race["drivers"]) == 20
    assert len(race["laps"]["driver"]) == len(race["laps"]["time_s"])
    assert race["track_status"]["31"] == "SC"
    presets = json.loads(paths["whatif_presets"].read_text())
    assert len(presets) == 3 and all("gap_chart" in p["result"] for p in presets)
    verdicts = json.loads(paths["verdicts"].read_text())
    assert verdicts["verdicts"] and verdicts["note"]


def test_latest_finished_round():
    from datetime import datetime, timezone

    from lapzero.pipeline import latest_finished_round
    assert latest_finished_round(0, now=datetime(2026, 3, 1, tzinfo=timezone.utc)) is None
    assert latest_finished_round(0, now=datetime(2026, 3, 23, tzinfo=timezone.utc)) == 2
    assert latest_finished_round(0, now=datetime(2026, 12, 1, tzinfo=timezone.utc)) == 3
