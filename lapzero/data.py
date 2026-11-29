"""Loading and normalising timing data.

This is the **only** module that touches FastF1 objects. Everything else in
Lap Zero works with the plain :class:`RaceData` / :class:`PracticeData`
produced by :func:`normalize`, which is identical for real and demo data.

Run ``python -m lapzero.data --demo`` to print normalised demo laps.
"""

from __future__ import annotations

import argparse
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import demo
from .config import CACHE_DIR, DEMO_YEAR, KNOWN_COMPOUNDS, TRACK_STATUS

LAP_COLUMNS = ["driver", "team", "lap", "time_s", "end_time_s", "compound", "tyre_age",
               "stint", "position", "pit_in", "pit_out", "track_status"]


class DataUnavailable(LookupError):
    """Raised with a human-readable message when timing data can't be loaded."""


@dataclass
class Driver:
    code: str
    name: str
    team: str
    color: str          # "#rrggbb"
    grid: int | None
    finish_pos: int | None
    status: str


@dataclass
class RaceData:
    meta: dict                       # year, round, event, location, total_laps, is_sprint, race_start_utc
    drivers: dict[str, Driver]
    laps: pd.DataFrame               # LAP_COLUMNS, one row per driver per lap
    track_status_by_lap: dict[int, str] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.meta['year']}-{self.meta['round']}"

    @property
    def total_laps(self) -> int:
        return int(self.meta["total_laps"])

    def driver_laps(self, code: str) -> pd.DataFrame:
        return self.laps[self.laps["driver"] == code]

    def neutralised(self, lap: int) -> str | None:
        """'SC', 'VSC' or 'RED' if that lap was run under neutralisation, else None."""
        s = self.track_status_by_lap.get(int(lap), "GREEN")
        return s if s in ("SC", "VSC", "RED") else None


@dataclass
class PracticeData:
    meta: dict
    laps: pd.DataFrame               # LAP_COLUMNS + "session"


# --------------------------------------------------------------------------- normalise
def _secs(s: pd.Series) -> pd.Series:
    return pd.to_timedelta(s).dt.total_seconds()


def _lap_status(codes: pd.Series) -> str:
    """Worst status among all drivers' TrackStatus strings for one lap."""
    s = "".join(str(c) for c in codes.dropna())
    for code, label in (("5", "RED"), ("4", "SC"), ("6", "VSC"), ("7", "VSC"), ("2", "YELLOW")):
        if code in s:
            return label
    return "GREEN"


def normalize_laps(raw: pd.DataFrame, is_race: bool = True) -> pd.DataFrame:
    """FastF1-shaped laps -> our LAP_COLUMNS. Handles NaT/NaN anywhere.

    ``is_race``: in a race, a pit-out flag on lap 1 is just the start from the
    grid. In practice, lap 1 really is an out-lap from the garage, so it stays.
    """
    if raw is None or len(raw) == 0:
        return pd.DataFrame(columns=LAP_COLUMNS)
    df = pd.DataFrame({
        "driver": raw["Driver"].astype(str),
        "team": raw["Team"].astype(str) if "Team" in raw else "",
        "lap": pd.to_numeric(raw["LapNumber"], errors="coerce"),
        "time_s": _secs(raw["LapTime"]),
        "session_end": _secs(raw["Time"]),
        "session_start": _secs(raw["LapStartTime"]) if "LapStartTime" in raw else np.nan,
        "compound": raw["Compound"].astype(str).str.upper(),
        "tyre_age": pd.to_numeric(raw["TyreLife"], errors="coerce"),
        "stint": pd.to_numeric(raw["Stint"], errors="coerce"),
        "position": pd.to_numeric(raw["Position"], errors="coerce"),
        "pit_in": raw["PitInTime"].notna(),
        "pit_out": raw["PitOutTime"].notna(),
        "track_status": raw["TrackStatus"].fillna("").astype(str),
    })
    df = df[df["lap"].notna()].copy()
    df["lap"] = df["lap"].astype(int)
    df = df.sort_values(["driver", "lap"]).reset_index(drop=True)
    df.loc[~df["compound"].isin(KNOWN_COMPOUNDS), "compound"] = "UNKNOWN"

    # Elapsed time from the start (lap 1's start for this session).
    t0 = df.loc[df["lap"] == df["lap"].min(), "session_start"].min()
    if not np.isfinite(t0):
        t0 = (df["session_end"] - df["time_s"]).min()
    df["end_time_s"] = df["session_end"] - t0
    # Recover missing lap times (e.g. FastF1's lap 1) from consecutive end times.
    prev_end = df.groupby("driver")["end_time_s"].shift(1)
    prev_end = prev_end.where(df["lap"] != df.groupby("driver")["lap"].transform("min"),
                              df["session_start"] - t0)
    recovered = df["end_time_s"] - prev_end
    df["time_s"] = df["time_s"].where(df["time_s"].notna(), recovered)
    # In a race, a pit-out flag on lap 1 is the start from the grid, not a stop.
    if is_race:
        first = df["lap"] == df.groupby("driver")["lap"].transform("min")
        df.loc[first & (df["lap"] == 1), "pit_out"] = False

    # Stint and tyre age: fill gaps from pit-in markers.
    if df["stint"].isna().any():
        prev_in = df.groupby("driver")["pit_in"].shift(1, fill_value=False).astype(int)
        derived = prev_in.groupby(df["driver"]).cumsum() + 1
        df["stint"] = df["stint"].fillna(derived)
    df["stint"] = df["stint"].astype(int)
    derived_age = df.groupby(["driver", "stint"]).cumcount() + 1
    df["tyre_age"] = df["tyre_age"].fillna(derived_age).astype(int)
    return df[LAP_COLUMNS]


def normalize(meta: dict, laps: pd.DataFrame, results: pd.DataFrame) -> RaceData:
    """Turn FastF1-shaped race laps + results into a RaceData."""
    norm = normalize_laps(laps)
    drivers: dict[str, Driver] = {}
    for _, r in results.iterrows():
        col = str(r.get("TeamColor") or "").strip().lstrip("#")
        code = str(r["Abbreviation"])
        drivers[code] = Driver(
            code=code,
            name=str(r.get("FullName") or code),
            team=str(r.get("TeamName") or ""),
            color=f"#{col}" if len(col) == 6 else "#9aa0a6",
            grid=int(r["GridPosition"]) if pd.notna(r.get("GridPosition")) and r["GridPosition"] > 0 else None,
            finish_pos=int(r["Position"]) if pd.notna(r.get("Position")) else None,
            status=str(r.get("Status") or ""),
        )
    # Drivers with laps but missing from results (rare in real data).
    for code in sorted(set(norm["driver"]) - set(drivers)):
        drivers[code] = Driver(code, code, "", "#9aa0a6", None, None, "")
    status = {int(lap): _lap_status(codes) for lap, codes in norm.groupby("lap")["track_status"]}
    meta = dict(meta)
    if not meta.get("total_laps"):
        meta["total_laps"] = int(norm["lap"].max())
    return RaceData(meta=meta, drivers=drivers, laps=norm, track_status_by_lap=status)


def normalize_practice(meta: dict, sessions: dict[str, pd.DataFrame]) -> PracticeData:
    parts = []
    for name, raw in sessions.items():
        df = normalize_laps(raw, is_race=False)
        df["session"] = name
        parts.append(df)
    laps = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=LAP_COLUMNS + ["session"])
    return PracticeData(meta=dict(meta), laps=laps)


# --------------------------------------------------------------------------- loading
_cache_ready = False


def _fastf1():
    """Import FastF1 with the cache enabled (always first, per CLAUDE.md)."""
    global _cache_ready
    import fastf1
    if not _cache_ready:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            fastf1.Cache.enable_cache(str(CACHE_DIR))
        fastf1.set_log_level("ERROR")
        _cache_ready = True
    return fastf1


def schedule(year: int) -> list[dict]:
    """Races of a season: round, event, location, date, sprint flag."""
    if year == DEMO_YEAR:
        rows = demo.rounds()
    else:
        try:
            ev = _fastf1().get_event_schedule(year, include_testing=False)
        except Exception as exc:
            raise DataUnavailable(f"The {year} calendar isn't available right now.") from exc
        rows = ev.to_dict("records")
    return [{
        "round": int(r["RoundNumber"]), "event": str(r["EventName"]),
        "location": str(r["Location"]), "date": str(pd.Timestamp(r["EventDate"]).date()),
        "is_sprint": "sprint" in str(r.get("EventFormat", "")).lower(),
        "race_start_utc": (str(r["RaceStartUTC"].isoformat()) if "RaceStartUTC" in r
                           else str(pd.Timestamp(r["Session5DateUtc"]).isoformat())
                           if pd.notna(r.get("Session5DateUtc")) else None),
    } for r in rows]


def load_race(year: int, rnd: int) -> RaceData:
    if year == DEMO_YEAR:
        w = demo.weekend(rnd)
        return normalize(w["meta"], w["laps"], w["results"])
    ff1 = _fastf1()
    try:
        session = ff1.get_session(year, rnd, "R")
        session.load(laps=True, telemetry=False, weather=True, messages=False)
        laps, results = session.laps, session.results
    except Exception as exc:
        raise DataUnavailable(
            "Timing data for this race isn't available yet. It usually appears a few hours "
            "after the flag. (Since FastF1 3.9, full timing also needs an F1TV login.)"
        ) from exc
    if laps is None or laps.empty:
        raise DataUnavailable("Timing data for this race isn't available yet.")
    ev = session.event
    total = getattr(session, "total_laps", None) or int(laps["LapNumber"].max())
    meta = {"year": year, "round": rnd, "event": str(ev["EventName"]),
            "location": str(ev["Location"]), "total_laps": int(total),
            "is_sprint": "sprint" in str(ev.get("EventFormat", "")).lower(),
            "race_start_utc": str(pd.Timestamp(session.date).isoformat()) if session.date is not None else None}
    return normalize(meta, laps, results)


def load_practice(year: int, rnd: int) -> PracticeData:
    if year == DEMO_YEAR:
        w = demo.weekend(rnd)
        return normalize_practice(w["meta"], w["practice"])
    ff1 = _fastf1()
    sessions = {}
    for name in ("FP1", "FP2", "FP3"):
        try:
            s = ff1.get_session(year, rnd, name)
            s.load(laps=True, telemetry=False, weather=False, messages=False)
            sessions[name] = s.laps
        except Exception:  # sprint weekends have only FP1; missing sessions are normal
            continue
    if not sessions:
        raise DataUnavailable("No practice data is available for this weekend.")
    return normalize_practice({"year": year, "round": rnd}, sessions)


# --------------------------------------------------------------------------- CLI
def _show(race: RaceData, n: int = 10) -> None:
    pd.set_option("display.width", 160)
    print(f"\n{race.meta['event']} ({race.meta['year']} R{race.meta['round']}), "
          f"{race.total_laps} laps, {len(race.drivers)} drivers")
    print(race.laps.head(n).to_string(index=False))
    examples = [
        ("in-lap", race.laps[race.laps["pit_in"]].head(1)),
        ("out-lap", race.laps[race.laps["pit_out"]].head(1)),
        ("SC lap", race.laps[race.laps["lap"].map(race.track_status_by_lap) == "SC"].head(1)),
    ]
    for label, row in examples:
        print(f"\n{label}:")
        print(row.to_string(index=False) if len(row) else "  (none in this race)")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Print normalised laps.")
    p.add_argument("--demo", action="store_true", help="use demo round 1")
    p.add_argument("--year", type=int)
    p.add_argument("--round", type=int, default=1)
    a = p.parse_args(argv)
    year = DEMO_YEAR if a.demo or a.year is None else a.year
    try:
        _show(load_race(year, a.round))
    except DataUnavailable as exc:
        print(f"Couldn't load that race: {exc}")


if __name__ == "__main__":
    main()
