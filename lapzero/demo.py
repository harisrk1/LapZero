"""Demo weekends: fake but realistic race + practice data, fully offline.

Everything here is generated from a fixed random seed, so the demo is
identical on every run and every machine. Output DataFrames use **the same
column names and dtypes as FastF1** (Timedelta times, float lap numbers,
string TrackStatus codes, NaT where FastF1 has NaT), so they go through the
exact same ``data.normalize()`` as real data.

The demo has a *known truth*: the tyre/fuel parameters below generated every
lap. Tests check that ``model.py`` recovers them, which proves the model works.

Drivers, teams and circuits are fictional on purpose.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import DEMO_SEED, DEMO_TOTAL_LAPS, FUEL_EFFECT

# --------------------------------------------------------------------------- the truth
# Lap time = BASE + driver pace + offset[c] + b[c]*age + q[c]*age^2 + FUEL_EFFECT*(laps left) + noise
TRUTH_BASE = 91.0
TRUTH = {
    "SOFT":   {"offset": 0.00, "b": 0.070, "q": 0.0025},
    "MEDIUM": {"offset": 0.55, "b": 0.045, "q": 0.0012},
    "HARD":   {"offset": 1.00, "b": 0.030, "q": 0.0006},
}
TRUTH_PIT_LOSS = 22.0          # green-flag stop: in-lap + out-lap time lost
PIT_IN_SHARE = 0.25            # part of the loss on the in-lap; the rest on the out-lap
LAP_NOISE = 0.25               # s, random lap-to-lap variation
LAP1_EXTRA = 3.0               # s, standing start
GRID_GAP = 0.35                # s between grid slots at the line on lap 1
PASS_DELTA = 0.75              # s pace advantage needed to overtake (truth)
DIRTY_AIR = 0.3                # s, stuck behind a car
SC_LAP_FACTOR = 1.4
SC_GAP = 0.8
SC_PIT_FACTOR = 0.45
SESSION_OFFSET = 3600.0        # FastF1 "Time" is session time; the race starts ~1h in

TEAMS = [  # (name, colour hex without '#', as FastF1 gives it)
    ("Apex Racing", "E10600"), ("Vortex GP", "00A3E0"), ("Nordlys", "00C389"),
    ("Solaris", "FFB800"), ("Kestrel", "9B59FF"), ("Meridian", "FF6B9E"),
    ("Ironbark", "8D99AE"), ("Halcyon", "3DDC97"), ("Cobalt", "3A6FF7"), ("Tempest", "FF7A00"),
]
DRIVERS = [  # (code, number, full name); two per team in TEAMS order
    ("ROS", "4", "Elena Rossi"), ("KAI", "7", "Kai Nakamura"),
    ("BRA", "11", "Lucas Brandt"), ("OKO", "21", "Ada Okoye"),
    ("MOR", "9", "Theo Morel"), ("SVE", "33", "Ingrid Svensson"),
    ("DAL", "5", "Marco Dalla"), ("REY", "17", "Sofia Reyes"),
    ("HAL", "2", "Finn Hallorann"), ("NOV", "28", "Pavel Novak"),
    ("ASH", "14", "Riley Ashford"), ("LIN", "8", "Mei Lin"),
    ("COR", "19", "Diego Cortez"), ("WEB", "6", "Jonas Weber"),
    ("PAR", "12", "Noor Parvez"), ("QUI", "30", "Ana Quintero"),
    ("FOX", "23", "Callum Fox"), ("TAN", "16", "Yuki Tanabe"),
    ("ELL", "40", "Sam Ellery"), ("VOS", "3", "Lars Vos"),
]
# Team pace (s/lap slower than the best) and per-driver tweak.
TEAM_PACE = [0.0, 0.15, 0.35, 0.45, 0.6, 0.75, 0.9, 1.05, 1.2, 1.4]

# Demo season: (round, event name, location, laps, SC laps, retirement (code, lap), deg multiplier, race date)
ROUNDS = [
    (1, "Port Aurora Grand Prix", "Port Aurora", DEMO_TOTAL_LAPS, (31, 34), ("NOV", 38), 1.0, "2026-03-08"),
    (2, "Valmora Grand Prix", "Valmora", 52, (18, 20), ("TAN", 44), 1.35, "2026-03-22"),
    (3, "Cedar Ridge Grand Prix", "Cedar Ridge", 61, None, ("WEB", 12), 0.8, "2026-04-05"),
]
RACE_START_HOUR_UTC = 14


def rounds() -> list[dict]:
    """The demo season schedule, shaped like a FastF1 event schedule row."""
    out = []
    for rnd, name, loc, *_rest, date in ROUNDS:
        out.append({
            "RoundNumber": rnd, "EventName": name, "Country": "Demo", "Location": loc,
            "EventDate": pd.Timestamp(date), "EventFormat": "conventional",
            "RaceStartUTC": pd.Timestamp(date) + pd.Timedelta(RACE_START_HOUR_UTC, unit="h"),
        })
    return out


def _round(rnd: int) -> tuple:
    for r in ROUNDS:
        if r[0] == rnd:
            return r
    raise LookupError(f"The demo season has rounds 1-{len(ROUNDS)}; there is no round {rnd}.")


def _tyre(compound: str, age: np.ndarray | float, deg_mult: float) -> np.ndarray | float:
    t = TRUTH[compound]
    return t["offset"] + deg_mult * (t["b"] * age + t["q"] * np.asarray(age, dtype=float) ** 2)


def _driver_pace(rng: np.random.Generator) -> dict[str, float]:
    return {code: TEAM_PACE[i // 2] + rng.normal(0, 0.08) for i, (code, *_x) in enumerate(DRIVERS)}


def _plans(rng: np.random.Generator, total: int, sc: tuple | None) -> dict[str, list]:
    """Each driver's planned stints: [(compound, last_lap_of_stint), ...]."""
    plans = {}
    f = total / DEMO_TOTAL_LAPS
    for i, (code, *_x) in enumerate(DRIVERS):
        kind = (i * 7 + int(rng.integers(0, 4))) % 5
        if kind == 0:
            plan = [("MEDIUM", int(rng.integers(20, 27) * f)), ("HARD", total)]
        elif kind == 1:
            plan = [("SOFT", int(rng.integers(14, 19) * f)), ("HARD", total)]
        elif kind == 2:
            a = int(rng.integers(12, 16) * f)
            plan = [("SOFT", a), ("MEDIUM", a + int(rng.integers(18, 23) * f)), ("SOFT", total)]
        elif kind == 3:
            plan = [("HARD", int(rng.integers(30, 36) * f)), ("MEDIUM", total)]
        else:
            a = int(rng.integers(16, 20) * f)
            plan = [("MEDIUM", a), ("HARD", a + int(rng.integers(18, 22) * f)), ("SOFT", total)]
        # Most teams with a stop due soon after the SC starts take the cheap stop;
        # a few deliberately don't (gives Verdicts something to judge).
        if sc is not None:
            for k, (comp, end) in enumerate(plan[:-1]):
                if sc[0] <= end <= sc[0] + 9 and rng.random() < 0.7:
                    plan[k] = (comp, sc[0])
                    break
        plans[code] = plan
    return plans


def _race(rnd: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    _, name, loc, total, sc, retire, deg_mult, date = _round(rnd)
    rng = np.random.default_rng(DEMO_SEED + rnd)
    pace = _driver_pace(rng)
    plans = _plans(rng, total, sc)
    grid = sorted(pace, key=lambda d: pace[d] + rng.normal(0, 0.15))
    sc_laps = set(range(sc[0], sc[1] + 1)) if sc else set()

    cum = {d: GRID_GAP * i for i, d in enumerate(grid)}   # gap at the line before lap 1
    stint_i = {d: 0 for d in grid}
    age = {d: 0 for d in grid}
    rows = []
    for lap in range(1, total + 1):
        running = [d for d in sorted(cum, key=cum.get)
                   if not (d == retire[0] and lap > retire[1])]
        lt, info = {}, {}
        for d in running:
            comp, end = plans[d][stint_i[d]]
            age[d] += 1
            t = (TRUTH_BASE + pace[d] + _tyre(comp, age[d], deg_mult)
                 + FUEL_EFFECT * (total - lap) + rng.normal(0, LAP_NOISE))
            if lap == 1:
                t += LAP1_EXTRA
            pit_in = lap == end and lap < total
            pit_out = lap > 1 and age[d] == 1
            loss = TRUTH_PIT_LOSS * (SC_PIT_FACTOR if lap in sc_laps else 1.0)
            if lap in sc_laps:
                t = (TRUTH_BASE + 1.0) * SC_LAP_FACTOR + rng.normal(0, 0.3)
            if pit_in:
                t += PIT_IN_SHARE * loss
            if pit_out:
                prev_sc = (lap - 1) in sc_laps
                t += (1 - PIT_IN_SHARE) * TRUTH_PIT_LOSS * (SC_PIT_FACTOR if prev_sc else 1.0)
            lt[d] = t
            info[d] = (comp, age[d], pit_in, pit_out, stint_i[d] + 1)

        new = {}
        prev = None
        for d in running:  # in track order from the previous lap
            n = cum[d] + lt[d]
            if prev is not None:
                pits = info[d][2] or info[d][3] or info[prev][2] or info[prev][3]
                if lap in sc_laps:
                    natural_gap = n - new[prev]
                    n = new[prev] + max(SC_GAP, 0.5 * natural_gap)
                elif not pits and lap > 1 and n < new[prev] + DIRTY_AIR:
                    advantage = (new[prev] - cum[prev]) - lt[d]
                    if advantage < PASS_DELTA + rng.normal(0, 0.15):
                        n = new[prev] + DIRTY_AIR + abs(rng.normal(0, 0.1))
            new[d] = n
            prev = d
        for d in running:
            comp, a, pin, pout, st = info[d]
            rows.append((d, lap, new[d] - cum[d], cum[d], new[d], comp, a, pin, pout, st,
                         "4" if lap in sc_laps else "1"))
            cum[d] = new[d]
            if pin:
                stint_i[d] += 1
                age[d] = 0
        if lap > retire[1]:
            cum.pop(retire[0], None)

    df = pd.DataFrame(rows, columns=["Driver", "LapNumber", "lt", "start", "end", "Compound",
                                     "TyreLife", "pin", "pout", "Stint", "TrackStatus"])
    df["Position"] = df.groupby("LapNumber")["end"].rank(method="first")
    td = lambda s: pd.to_timedelta(s, unit="s")  # noqa: E731
    team_of = {code: TEAMS[i // 2][0] for i, (code, *_x) in enumerate(DRIVERS)}
    num_of = {code: n for code, n, _ in DRIVERS}
    laps = pd.DataFrame({
        "Time": td(SESSION_OFFSET + df["end"]),
        "Driver": df["Driver"].astype(object),
        "DriverNumber": df["Driver"].map(num_of).astype(object),
        "LapTime": td(df["lt"]),
        "LapNumber": df["LapNumber"].astype(float),
        "Stint": df["Stint"].astype(float),
        "PitOutTime": td(np.where(df["pout"], SESSION_OFFSET + df["start"] + 20.0, np.nan)),
        "PitInTime": td(np.where(df["pin"], SESSION_OFFSET + df["end"] - 6.0, np.nan)),
        "Compound": df["Compound"].astype(object),
        "TyreLife": df["TyreLife"].astype(float),
        "LapStartTime": td(SESSION_OFFSET + df["start"]),
        "Team": df["Driver"].map(team_of).astype(object),
        "TrackStatus": df["TrackStatus"].astype(object),
        "Position": df["Position"].astype(float),
    })
    # Like FastF1, the first lap's LapTime is usually missing.
    laps.loc[laps["LapNumber"] == 1, "LapTime"] = pd.NaT
    # And like real data, the odd lap time is missing for no reason.
    drop = rng.choice(len(laps), size=3, replace=False)
    drop = [i for i in drop if laps.at[i, "LapNumber"] > 1 and pd.isna(laps.at[i, "PitInTime"])]
    laps.loc[drop, "LapTime"] = pd.NaT

    finish = df[df["LapNumber"] == total].sort_values("end")["Driver"].tolist()
    status = {d: "Finished" for d in finish}
    status[retire[0]] = "Retired"
    order = finish + [retire[0]]
    results = pd.DataFrame({
        "Abbreviation": [d for d in order],
        "FullName": [next(n for c, _, n in DRIVERS if c == d) for d in order],
        "TeamName": [team_of[d] for d in order],
        "TeamColor": [TEAMS[[c for c, *_x in DRIVERS].index(d) // 2][1] for d in order],
        "Position": [float(i + 1) for i in range(len(order))],
        "GridPosition": [float(grid.index(d) + 1) for d in order],
        "Status": [status[d] for d in order],
    })
    return laps, results


def _practice(rnd: int, session: str) -> pd.DataFrame:
    """A practice session: short runs on softs, long runs on mediums/hards.

    Fuel loads are random and unknown (as in reality), so practice gives good
    degradation slopes but unreliable absolute pace.
    """
    _, _, _, _total, _sc, _ret, deg_mult, _date = _round(rnd)
    s_idx = {"FP1": 1, "FP2": 2, "FP3": 3}[session]
    rng = np.random.default_rng(DEMO_SEED * 10 + rnd * 3 + s_idx)
    pace = _driver_pace(np.random.default_rng(DEMO_SEED + rnd))  # same drivers' pace as the race
    rows = []
    for d, *_x in DRIVERS:
        t_clock = 300.0 + rng.uniform(0, 600)
        stint = 0
        runs = [("SOFT", 4)] + ([(rng.choice(["MEDIUM", "HARD"]), int(rng.integers(8, 15)))]
                                if s_idx == 2 else [(rng.choice(["MEDIUM", "SOFT"]), 5)])
        for comp, n in runs:
            stint += 1
            fuel_laps = rng.uniform(20, 45)        # unknown fuel load, burns off during the run
            for k in range(n + 2):                 # out-lap + n push laps + in-lap
                a = k + 1
                t = (TRUTH_BASE + pace[d] + _tyre(comp, a, deg_mult)
                     + FUEL_EFFECT * (fuel_laps - k) - 0.3 * (s_idx - 1) + rng.normal(0, LAP_NOISE))
                pout, pin = k == 0, k == n + 1
                if pout or pin:
                    t += 12.0
                start = t_clock
                t_clock += t
                rows.append((d, start, t_clock, t, comp, a, stint, pin, pout))
            t_clock += rng.uniform(300, 900)       # in the garage
    df = pd.DataFrame(rows, columns=["Driver", "start", "end", "lt", "Compound", "TyreLife",
                                     "Stint", "pin", "pout"])
    df["LapNumber"] = df.groupby("Driver").cumcount() + 1
    team_of = {code: TEAMS[i // 2][0] for i, (code, *_x) in enumerate(DRIVERS)}
    td = lambda s: pd.to_timedelta(s, unit="s")  # noqa: E731
    return pd.DataFrame({
        "Time": td(df["end"]), "Driver": df["Driver"].astype(object),
        "LapTime": td(df["lt"]), "LapNumber": df["LapNumber"].astype(float),
        "Stint": df["Stint"].astype(float),
        "PitOutTime": td(np.where(df["pout"], df["start"] + 5.0, np.nan)),
        "PitInTime": td(np.where(df["pin"], df["end"] - 5.0, np.nan)),
        "Compound": df["Compound"].astype(object), "TyreLife": df["TyreLife"].astype(float),
        "LapStartTime": td(df["start"]), "Team": df["Driver"].map(team_of).astype(object),
        "TrackStatus": "1", "Position": np.nan,
    })


def weekend(rnd: int = 1) -> dict:
    """Everything FastF1 would give us for one demo weekend."""
    r, name, loc, total, *_x, date = _round(rnd)
    laps, results = _race(rnd)
    return {
        "meta": {"year": 0, "round": r, "event": name, "location": loc, "total_laps": total,
                 "is_sprint": False,
                 "race_start_utc": (pd.Timestamp(date) + pd.Timedelta(RACE_START_HOUR_UTC, unit="h")).isoformat()},
        "laps": laps,
        "results": results,
        "practice": {s: _practice(rnd, s) for s in ("FP1", "FP2", "FP3")},
    }
