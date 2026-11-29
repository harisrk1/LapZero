"""Tyre, fuel and pit-loss model.

The whole model fits on one idea. After removing the fuel effect, a clean
lap's time is

    corrected = driver_offset[d] + compound_offset[c] + b[c]*age + q[c]*age^2

where ``age`` is the tyre age in laps. ``driver_offset`` is each driver's
pace, ``compound_offset`` how much slower a compound is than the reference
one, and ``b`` and ``q`` describe how the tyre wears (linear + accelerating).

We fit every unknown at once with **least squares**: choose the numbers that
make the sum of squared differences between predicted and real lap times as
small as possible. ``numpy.linalg.lstsq`` solves that directly.

Run ``python -m lapzero.model --demo`` to see the fit next to the demo's truth.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .config import (
    CLEAN_LAP_MAX_RATIO, COMPOUND_PRIORS, DEMO_YEAR, DRY_COMPOUNDS, FUEL_EFFECT, MAD_OUTLIER_K,
    MAD_SCALE, MAX_STINT_FACTOR, MIN_COMPOUND_LAPS, MIN_MAX_STINT, MIN_SHARED_DRIVERS,
    NEUTRALISED_CODES, PIT_LOSS_DEFAULT, PIT_LOSS_FACTOR_SC, PIT_LOSS_FACTOR_VSC, PIT_LOSS_MAX,
    PIT_LOSS_MIN, PIT_LOSS_MIN_STOPS, PIT_LOSS_WINDOW,
)
from .data import RaceData, load_race


# --------------------------------------------------------------------------- 1. clean laps
def clean_laps(laps: pd.DataFrame, upto_lap: int | None = None) -> pd.DataFrame:
    """Laps that represent true race pace.

    Excludes: lap 1, in-laps, out-laps, laps whose track status contains
    4/5/6/7 (SC, red flag, VSC), missing times, unknown compounds, and laps
    slower than 107% of that driver's median (traffic, mistakes, damage).
    """
    d = laps if upto_lap is None else laps[laps["lap"] <= upto_lap]
    neutral = d["track_status"].astype(str).str.contains("|".join(NEUTRALISED_CODES), regex=True)
    m = ((d["lap"] > 1) & ~d["pit_in"] & ~d["pit_out"] & ~neutral
         & d["time_s"].notna() & (d["compound"] != "UNKNOWN"))
    d = d[m]
    med = d.groupby("driver")["time_s"].transform("median")
    return d[d["time_s"] <= CLEAN_LAP_MAX_RATIO * med].copy()


# --------------------------------------------------------------------------- 2. fuel
def fuel_correct(time_s: pd.Series | np.ndarray, lap, total_laps: int):
    """Remove the fuel effect: a car with more fuel left is slower.

    With ``total_laps - lap`` laps of fuel still on board, the car is
    ``FUEL_EFFECT`` s/lap x that many laps slower. Subtracting it puts every
    lap on the same "empty tank" basis, so what's left is tyre and driver.
    """
    return time_s - FUEL_EFFECT * (total_laps - np.asarray(lap))


# --------------------------------------------------------------------------- 3. tyre model
@dataclass
class CompoundFit:
    offset: float
    b: float
    q: float
    se_offset: float | None
    se_b: float | None
    se_q: float | None
    laps: int
    max_stint: int
    fitted: bool          # True: from this race's data. False: prior (too few laps)
    offset_fitted: bool   # False when pace offset couldn't be separated from driver pace
    linear: bool = False  # True when q was forced to 0 (fit gave q < 0)
    # Mid-race fits only: oldest tyre age seen in the data. Beyond it the curve
    # continues with the *typical* wear shape instead of stretching the fit.
    data_max_age: int | None = None
    prior_b: float = 0.0
    prior_q: float = 0.0

    def _fit_delta(self, a):
        return self.offset + self.b * a + self.q * a * a

    def delta(self, age):
        """Time this compound adds at a given tyre age (1 = first lap on the set)."""
        a = np.asarray(age, dtype=float)
        if self.data_max_age is None:
            return self._fit_delta(a)
        A = float(self.data_max_age)
        beyond = self._fit_delta(A) + self.prior_b * (a - A) + self.prior_q * (a * a - A * A)
        return np.where(a <= A, self._fit_delta(a), beyond)

    def cum(self, start_age, end_age):
        """Sum of delta(a) for a = start_age+1 ... end_age, in closed form."""
        s = np.asarray(start_age, dtype=float)
        e = np.asarray(end_age, dtype=float)

        def F(n):  # fitted curve summed over ages 1..n
            return self.offset * n + self.b * _s1(n) + self.q * _s2(n)

        if self.data_max_age is None:
            return F(e) - F(s)
        A = float(self.data_max_age)
        e1, s1 = np.minimum(e, A), np.minimum(s, A)
        e2, s2 = np.maximum(e, A), np.maximum(s, A)
        tail_const = self._fit_delta(A) - self.prior_b * A - self.prior_q * A * A
        return (F(e1) - F(s1)) + (e2 - s2) * tail_const \
            + self.prior_b * (_s1(e2) - _s1(s2)) + self.prior_q * (_s2(e2) - _s2(s2))


def _s1(n):
    """1 + 2 + ... + n = n(n+1)/2."""
    n = np.asarray(n, dtype=float)
    return n * (n + 1) / 2


def _s2(n):
    """1^2 + 2^2 + ... + n^2 = n(n+1)(2n+1)/6."""
    n = np.asarray(n, dtype=float)
    return n * (n + 1) * (2 * n + 1) / 6


@dataclass
class TyreModel:
    total_laps: int
    reference: str
    compounds: dict[str, CompoundFit]
    driver_offset: dict[str, float]
    rmse: float
    laps_used: int
    laps_dropped: int
    pit_loss: float
    pit_loss_stops: int
    fitted_upto_lap: int | None = None
    notes: list[str] = field(default_factory=list)

    # ---------------------------------------------------------------- prediction
    def offset_for(self, driver: str) -> float:
        if driver in self.driver_offset:
            return self.driver_offset[driver]
        return float(np.median(list(self.driver_offset.values()))) if self.driver_offset else 90.0

    def predict_lap(self, driver: str, compound: str, age, lap):
        """Predicted green-flag lap time (s) on ``compound`` at tyre ``age`` on ``lap``."""
        c = self.compounds[compound]
        return (self.offset_for(driver) + c.delta(age)
                + FUEL_EFFECT * (self.total_laps - np.asarray(lap)))

    def stint_cost(self, compound: str, start_age, length):
        """Total tyre time (s) for ``length`` laps on a set already ``start_age`` laps old.

        Sums offset + b*a + q*a^2 over ages a = start_age+1 ... start_age+length
        in closed form, using sum(a) = n(n+1)/2 and sum(a^2) = n(n+1)(2n+1)/6,
        so a stint of any length costs the same few multiplications. Works on
        numpy arrays, which lets the optimizer cost thousands of plans at once.
        Driver pace and fuel are left out: they're the same whatever the strategy.
        """
        s = np.asarray(start_age, dtype=float)
        return self.compounds[compound].cum(s, s + np.asarray(length, dtype=float))

    def pit_loss_under(self, status: str | None) -> float:
        if status == "SC":
            return self.pit_loss * PIT_LOSS_FACTOR_SC
        if status == "VSC":
            return self.pit_loss * PIT_LOSS_FACTOR_VSC
        return self.pit_loss

    def summary(self) -> dict:
        return {
            "reference": self.reference, "rmse": round(self.rmse, 3),
            "laps_used": self.laps_used, "laps_dropped": self.laps_dropped,
            "pit_loss": round(self.pit_loss, 2), "pit_loss_stops": self.pit_loss_stops,
            "fuel_effect": FUEL_EFFECT, "fitted_upto_lap": self.fitted_upto_lap,
            "compounds": {c: {k: (round(v, 5) if isinstance(v, float) else v)
                              for k, v in asdict(f).items()} for c, f in self.compounds.items()},
            "driver_offset": {d: round(v, 3) for d, v in sorted(self.driver_offset.items(), key=lambda kv: kv[1])},
            "notes": self.notes,
        }


def _prior(compound: str, ref: str, laps: int = 0) -> CompoundFit:
    p, r = COMPOUND_PRIORS[compound], COMPOUND_PRIORS.get(ref, COMPOUND_PRIORS["MEDIUM"])
    return CompoundFit(p["offset"] - r["offset"], p["b"], p["q"], None, None, None, laps,
                       p["max_stint"], fitted=False, offset_fitted=False)


def _max_stint(compound: str, observed_max_age: int, partial: bool) -> int:
    """Observed max age x 1.1, at least 10 laps.

    Mid-race (``partial``), stints are still running, so the longest *observed*
    stint understates what the tyre can do: never go below the typical value.
    """
    est = max(MIN_MAX_STINT, int(round(observed_max_age * MAX_STINT_FACTOR)))
    return max(est, COMPOUND_PRIORS[compound]["max_stint"]) if partial else est


def _solve(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Least squares + parameter standard errors.

    Standard error = how uncertain each fitted number is: sqrt of the diagonal
    of sigma^2 (X^T X)^-1, where sigma^2 is the residual variance.
    """
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    dof = max(len(y) - X.shape[1], 1)
    sigma2 = float(resid @ resid) / dof
    cov = sigma2 * np.linalg.pinv(X.T @ X)
    return coef, resid, np.sqrt(np.clip(np.diag(cov), 0, None))


def fit_tyre_model(race: RaceData, upto_lap: int | None = None) -> TyreModel:
    """Fit the joint tyre model on clean laps (optionally only laps <= ``upto_lap``)."""
    total = race.total_laps
    d = clean_laps(race.laps, upto_lap)
    d = d[d["compound"].isin(DRY_COMPOUNDS)]
    notes: list[str] = []
    counts = d["compound"].value_counts()
    modeled = [c for c in DRY_COMPOUNDS if counts.get(c, 0) >= MIN_COMPOUND_LAPS]
    pit_loss, n_stops = estimate_pit_loss(race, upto_lap)

    if not modeled:
        ref = "MEDIUM"
        notes.append("Not enough clean laps to fit any compound yet; using typical values.")
        base = float(fuel_correct(d["time_s"], d["lap"], total).median()) if len(d) else 90.0
        comps = {c: _prior(c, ref, int(counts.get(c, 0))) for c in DRY_COMPOUNDS}
        drivers = {drv: base for drv in race.drivers}
        return TyreModel(total, ref, comps, drivers, float("nan"), len(d), 0, pit_loss, n_stops,
                         upto_lap, notes)

    ref = max(modeled, key=lambda c: counts[c])        # most-used compound = reference
    d = d[d["compound"].isin(modeled)].copy()
    d["y"] = fuel_correct(d["time_s"], d["lap"], total)

    # Which non-reference offsets can be separated from driver pace?
    def identifiable(df) -> dict[str, bool]:
        on = {c: set(df.loc[df["compound"] == c, "driver"]) for c in modeled}
        return {c: (c == ref) or len(on[c] & on[ref]) >= MIN_SHARED_DRIVERS for c in modeled}

    offset_fitted = identifiable(d)
    linear = {c: False for c in modeled}

    def build(df):
        drv = sorted(df["driver"].unique())
        cols, names = [], []
        y = df["y"].to_numpy().copy()
        n = len(df)
        for name in drv:
            cols.append((df["driver"] == name).to_numpy(float)); names.append(("drv", name))
        age = df["tyre_age"].to_numpy(float)
        for c in modeled:
            is_c = (df["compound"] == c).to_numpy(float)
            if c != ref:
                if offset_fitted[c]:
                    cols.append(is_c); names.append(("off", c))
                else:  # fix the offset at its prior value by moving it to the left side
                    y -= is_c * _prior(c, ref).offset
            cols.append(is_c * age); names.append(("b", c))
            if not linear[c]:
                cols.append(is_c * age ** 2); names.append(("q", c))
        X = np.column_stack(cols) if cols else np.zeros((n, 0))
        return X, y, names

    # Fit, drop outliers (> 3 x MAD), refit. Then enforce q >= 0 by refitting linear.
    X, y, names = build(d)
    coef, resid, se = _solve(X, y)
    mad = MAD_SCALE * np.median(np.abs(resid - np.median(resid)))
    keep = np.abs(resid - np.median(resid)) <= MAD_OUTLIER_K * max(mad, 1e-6)
    dropped = int((~keep).sum())
    d = d[keep]
    offset_fitted = identifiable(d)                    # re-check: dropped laps may break it
    for _ in range(len(modeled) + 1):
        X, y, names = build(d)
        coef, resid, se = _solve(X, y)
        val = dict(zip(names, coef))
        neg = [c for c in modeled if not linear[c] and val.get(("q", c), 0.0) < 0]
        if not neg:
            break
        for c in neg:
            linear[c] = True
            notes.append(f"{c}: fitted curvature was negative, refitted as linear wear.")
    val, err = dict(zip(names, coef)), dict(zip(names, se))

    comps: dict[str, CompoundFit] = {}
    for c in DRY_COMPOUNDS:
        if c not in modeled:
            comps[c] = _prior(c, ref, int(counts.get(c, 0)))
            notes.append(f"{c}: only {int(counts.get(c, 0))} clean laps, using typical values.")
            continue
        off = 0.0 if c == ref else (val[("off", c)] if offset_fitted[c] else _prior(c, ref).offset)
        b = val[("b", c)]
        if b < 0:
            notes.append(f"{c}: fitted wear was negative, clamped to 0.")
            b = 0.0
        max_age = int(d.loc[d["compound"] == c, "tyre_age"].max())
        seen = race.laps if upto_lap is None else race.laps[race.laps["lap"] <= upto_lap]
        all_age = int(seen.loc[seen["compound"] == c, "tyre_age"].max())
        comps[c] = CompoundFit(
            offset=float(off), b=float(b), q=0.0 if linear[c] else float(val[("q", c)]),
            se_offset=(0.0 if c == ref else float(err[("off", c)]) if offset_fitted[c] else None),
            se_b=float(err[("b", c)]),
            se_q=None if linear[c] else float(err[("q", c)]),
            laps=int((d["compound"] == c).sum()),
            max_stint=_max_stint(c, max(max_age, all_age), partial=upto_lap is not None and upto_lap < total),
            fitted=True, offset_fitted=bool(offset_fitted[c]), linear=linear[c],
            data_max_age=max_age if (upto_lap is not None and upto_lap < total) else None,
            prior_b=COMPOUND_PRIORS[c]["b"], prior_q=COMPOUND_PRIORS[c]["q"],
        )
        if not offset_fitted[c]:
            notes.append(f"{c}: too few drivers ran it and {ref} to separate its pace; offset is typical.")
    drivers = {name: float(val[("drv", name)]) for kind, name in names if kind == "drv"}
    rmse = float(np.sqrt(np.mean(resid ** 2)))
    return TyreModel(total, ref, comps, drivers, rmse, len(d), dropped, pit_loss, n_stops,
                     upto_lap, notes)


# --------------------------------------------------------------------------- 5. pit loss
def estimate_pit_loss(race: RaceData, upto_lap: int | None = None) -> tuple[float, int]:
    """Median time lost to a green-flag stop.

    For each stop: (in-lap + out-lap) - 2 x the driver's median clean lap within
    +/-5 laps. Stops touching an SC/VSC are skipped. Returns (loss, stops used);
    falls back to 22 s when fewer than 3 usable stops exist. Clamped to 15-35 s.
    """
    laps = race.laps if upto_lap is None else race.laps[race.laps["lap"] <= upto_lap]
    clean = clean_laps(laps)
    by = laps.set_index(["driver", "lap"])
    losses = []
    for r in laps[laps["pit_in"]].itertuples():
        out_key = (r.driver, r.lap + 1)
        if out_key not in by.index:
            continue
        if race.neutralised(r.lap) or race.neutralised(r.lap + 1):
            continue
        near = clean[(clean["driver"] == r.driver) & (abs(clean["lap"] - r.lap) <= PIT_LOSS_WINDOW)]
        if len(near) < 2:
            continue
        pair = r.time_s + by.loc[out_key, "time_s"]
        if np.isfinite(pair):
            losses.append(pair - 2 * near["time_s"].median())
    if len(losses) < PIT_LOSS_MIN_STOPS:
        return PIT_LOSS_DEFAULT, len(losses)
    return float(np.clip(np.median(losses), PIT_LOSS_MIN, PIT_LOSS_MAX)), len(losses)


# --------------------------------------------------------------------------- cache + CLI
_CACHE: dict[tuple, TyreModel] = {}


def model_for(race: RaceData, upto_lap: int | None = None) -> TyreModel:
    """Cached fit (the same race and cutoff is never fitted twice)."""
    key = (race.key, upto_lap)
    if key not in _CACHE:
        if len(_CACHE) > 256:
            _CACHE.clear()
        _CACHE[key] = fit_tyre_model(race, upto_lap)
    return _CACHE[key]


def explain(m: TyreModel) -> str:
    lines = [f"Reference compound: {m.reference} (offsets are relative to it)",
             f"Laps used: {m.laps_used} (dropped {m.laps_dropped} outliers), RMSE {m.rmse:.3f} s",
             f"Pit loss: {m.pit_loss:.1f} s from {m.pit_loss_stops} green-flag stops",
             f"Fuel effect: {FUEL_EFFECT} s/lap (fixed)", "",
             f"{'compound':<8} {'offset':>14} {'b (s/lap)':>18} {'q (s/lap^2)':>20} {'laps':>5} {'max':>4}"]
    for c, f in m.compounds.items():
        def pm(v, s, nd):
            return f"{v:.{nd}f}" + (f" +/-{s:.{nd}f}" if s is not None else " (prior)")
        lines.append(f"{c:<8} {pm(f.offset, f.se_offset, 3):>14} {pm(f.b, f.se_b, 4):>18} "
                     f"{pm(f.q, f.se_q, 5):>20} {f.laps:>5} {f.max_stint:>4}")
    lines += [""] + [f"note: {n}" for n in m.notes]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Fit and explain the tyre model.")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--year", type=int, default=DEMO_YEAR)
    p.add_argument("--round", type=int, default=1)
    a = p.parse_args(argv)
    race = load_race(DEMO_YEAR if a.demo else a.year, a.round)
    m = fit_tyre_model(race)
    print(f"{race.meta['event']}\n")
    print(explain(m))
    if race.meta["year"] == DEMO_YEAR:
        from . import demo
        ref = demo.TRUTH[m.reference]["offset"]
        print("\nDemo truth (what the model should recover):")
        for c, t in demo.TRUTH.items():
            mult = [r for r in demo.ROUNDS if r[0] == a.round][0][6]
            print(f"  {c:<7} offset {t['offset'] - ref:+.3f}  b {t['b'] * mult:.4f}  q {t['q'] * mult:.5f}")
        print(f"  pit loss {demo.TRUTH_PIT_LOSS:.1f}")


if __name__ == "__main__":
    main()
