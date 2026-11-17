"""The real-data path of data.py, driven by a fake FastF1 (no network, no login)."""

import types

import pandas as pd
import pytest

from lapzero import data, demo


class FakeSession:
    def __init__(self, name, fail=False):
        w = demo.weekend(1)
        self.name, self.fail = name, fail
        self.laps = w["laps"] if name == "R" else w["practice"].get(name)
        self.results = w["results"]
        self.event = {"EventName": "Fake Grand Prix", "Location": "Nowhere", "EventFormat": "conventional"}
        self.total_laps = 57
        self.date = pd.Timestamp("2026-05-01 13:00")

    def load(self, **kw):
        if self.fail:
            raise RuntimeError("401 unauthorised")


def fake_fastf1(fail=False):
    def get_session(year, rnd, name):
        if name == "FP3":
            raise ValueError("no FP3 on a sprint weekend")
        return FakeSession(name, fail)

    def get_event_schedule(year, include_testing=False):
        if fail:
            raise RuntimeError("offline")
        return pd.DataFrame([{"RoundNumber": 1, "EventName": "Fake Grand Prix", "Country": "X",
                              "Location": "Nowhere", "EventDate": pd.Timestamp("2026-05-03"),
                              "EventFormat": "sprint_qualifying"}])
    return types.SimpleNamespace(get_session=get_session, get_event_schedule=get_event_schedule)


def test_load_race_via_fastf1(monkeypatch):
    monkeypatch.setattr(data, "_fastf1", lambda: fake_fastf1())
    r = data.load_race(2026, 1)
    assert r.meta["event"] == "Fake Grand Prix" and r.total_laps == 57
    assert r.meta["race_start_utc"].startswith("2026-05-01")
    assert len(r.drivers) == 20 and r.track_status_by_lap[31] == "SC"


def test_practice_and_schedule_via_fastf1(monkeypatch):
    monkeypatch.setattr(data, "_fastf1", lambda: fake_fastf1())
    p = data.load_practice(2026, 1)
    assert set(p.laps["session"]) == {"FP1", "FP2"}        # FP3 missing is fine
    s = data.schedule(2026)
    assert s[0]["is_sprint"] and s[0]["round"] == 1


def test_friendly_error_when_feed_refused(monkeypatch):
    monkeypatch.setattr(data, "_fastf1", lambda: fake_fastf1(fail=True))
    with pytest.raises(data.DataUnavailable, match="isn't available yet"):
        data.load_race(2026, 1)
    with pytest.raises(data.DataUnavailable):
        data.schedule(2026)


def test_cli_prints_demo(capsys):
    data.main(["--demo"])
    out = capsys.readouterr().out
    assert "in-lap" in out and "SC lap" in out
