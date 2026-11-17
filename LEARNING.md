# Lap Zero: what was built, and why

One section per phase, written so you can explain every part in an interview.
Each section ends with questions an interviewer might ask, and short answers.

---

## Phase 0: Setup

**What:** the folder layout, `config.py`, `requirements.txt`, `.gitignore`, a
virtual environment and a starter test suite. Plus a `pytest.ini` so pytest can
import the `lapzero` package from the repo root.

**Why:** `config.py` holds every number the model uses (fuel effect, pit-loss
limits, grade thresholds), so all the assumptions are in one readable place.
The **virtual environment** (`.venv`) is a private copy of Python plus this
project's packages, so other projects can't break it.

**Interview questions**
- *Why put constants in one file?* So assumptions are visible and testable,
  and changing one doesn't mean hunting through the code.
- *What does a virtual environment solve?* Version conflicts between projects,
  and a reproducible install (`pip install -r requirements.txt`).

---

## Phase 1: Data and the demo weekend

**What:** `data.py` loads timing data and *normalises* it into `RaceData` /
`PracticeData`. `demo.py` generates a fake but realistic weekend (3 practice
sessions + race) for 3 demo rounds, with a fixed random seed.

**Key ideas**
- **Normalisation:** FastF1 gives Timedelta times, float lap numbers, NaT
  gaps and codes like `TrackStatus = "41"`. `normalize()` turns that into simple
  columns (`time_s`, `pit_in`, `tyre_age`...) so no other module ever touches
  FastF1. If FastF1 changes, only `data.py` changes.
- **Recovering missing data:** FastF1 often has no lap time for lap 1. We
  rebuild it from the session clock: `time = this lap's end - previous lap's end`.
- **Track status per lap:** if *any* car's lap carries SC code `4`, the whole lap
  counts as SC. The worst status wins (RED > SC > VSC > YELLOW > GREEN).
- **The demo has a known truth.** Every demo lap comes from known tyre and
  fuel parameters (`demo.TRUTH`). So in Phase 2 we can *prove* the model works:
  it should recover those exact numbers. The demo also produces FastF1's exact
  column names and types, so it tests the real `normalize()` path.
- **Demo story (round 1, 57 laps):** mixed 1- and 2-stop strategies, a safety
  car on laps 31–34 (most cars due a stop take the cheap stop, a few don't), one
  retirement (NOV, lap 38) and on-track passes. Overtaking needs a 0.75s pace
  edge, otherwise a car is stuck 0.3s behind ("dirty air").

**Try it:** `python -m lapzero.data --demo` prints 10 laps plus an example
in-lap, out-lap and SC lap.

**Not done (needs real data):** printing a real 2026 race. The code path
exists (`load_race(2026, n)`), but FastF1 3.9+ needs an F1TV login for full
timing.

**Interview questions**
- *Why a demo mode?* Tests run offline and are deterministic, and a known
  ground truth lets you verify the model, not just run it.
- *What's a fixed random seed?* It makes "random" numbers identical on every
  run, so results and tests are reproducible.
- *Why isolate FastF1 in one module?* Separation of concerns: the data source
  can change without touching the maths.

---

## Phase 2: Tyre model (`model.py`)

**What:** cleans laps, removes the fuel effect, fits one joint tyre model for
the whole race, estimates pit loss, and gives `predict_lap` and `stint_cost`.

**Key ideas**
- **Clean laps:** only laps that show true pace. No lap 1, in- or out-laps, SC/VSC
  or red-flag laps, missing times, or laps slower than 107% of that driver's median.
- **Fuel correction:** a car with more fuel is slower. `corrected = time - 0.06 x
  laps_of_fuel_left`, so every lap is compared on an "empty tank" basis.
- **Least squares:** we want numbers (driver pace, compound offsets, wear rates)
  that make predicted lap times as close as possible to the real ones. Least
  squares picks the numbers that minimise the *sum of squared errors*.
  `numpy.linalg.lstsq` solves it in one step from a matrix `X` (one column per
  unknown) and a vector `y` (the corrected lap times).
- **The model:** `corrected = driver_offset + compound_offset + b x age + q x age²`.
  `b` is steady wear and `q` makes wear speed up as the tyre ages (the "cliff").
  The most-used compound is the reference (offset 0).
- **Robust refit:** fit, drop laps whose error is more than 3 x MAD (median
  absolute deviation, a spread measure that outliers can't drag around), then
  refit. If a compound's `q` comes out negative (unphysical), refit it as a straight
  line. If `b` is negative, clamp it to 0.
- **Standard errors:** how sure we are about each number. Later phases (predictions,
  verdict confidence) use them.
- **Identifiability (an extra safeguard):** early in a race, before any stops,
  each driver has only used one compound. Then "is this car fast, or is its
  compound fast?" can't be answered from data. In that case the compound offset
  is fixed at a typical value (`COMPOUND_PRIORS` in `config.py`) and the model
  says so in `notes`.
- **Pit loss:** for each green-flag stop, `(in-lap + out-lap) - 2 x driver's
  normal lap`. Take the median (robust to one slow stop) and clamp to 15–35 s. Under
  SC it's x0.45, under VSC x0.6, because everyone else is driving slowly too.
- **Closed-form stint cost:** a stint's tyre time is a sum over ages. Using
  `1+2+...+n = n(n+1)/2` and `1²+...+n² = n(n+1)(2n+1)/6`, any stint costs a few
  multiplications instead of a loop. That's what makes Phase 3 fast.

**Check result:** pit loss is 21.9 / 21.5 / 21.4 s on the three demo rounds
(truth: 22.0). Wear curves are within 0.35 s of the truth at every age. Lap-time
RMSE is ~0.26 s (demo noise: 0.25 s).

**Interview questions**
- *Why fit all drivers together instead of one by one?* Every lap teaches the
  model about tyres, and driver pace is separated out by its own column.
- *Why a fixed fuel effect instead of fitting it?* Before stops, fuel burn and
  tyre wear both grow by one per lap, so the data can't tell them apart.
- *Why median for pit loss?* One botched stop (a slow wheel nut) would drag a
  mean but barely moves a median.
- *What does RMSE 0.26 s mean?* A typical prediction is about a quarter of a
  second off a real lap.

---

## Phase 3: Optimizer and pit windows (`strategy.py`)

**What:** `optimize()` scores every 1- and 2-stop plan exactly, and 3-stop plans
on a 2-lap grid. It returns the top 8 compound sequences, each with its best pit
laps, total time, delta to the best plan, and a **pit window** per stop.

**Key ideas**
- **Plan time = base + stints + pit losses.** Base (driver pace + fuel) is the same
  for every plan, so only stints and stops decide the ranking.
- **Vectorised search:** instead of looping over every (lap1, lap2) pair in Python,
  we build numpy grids of all pairs and cost them in one go. That's ~3,000
  two-stop combinations per compound sequence, priced in microseconds, thanks to
  Phase 2's closed-form stint cost.
- **Rules:** a dry race must use 2 different dry compounds, stints are at least
  5 laps, and no stint can exceed a compound's max stint.
- **Pit window:** for each stop, the laps where pitting keeps the plan within
  +1.0 s of its best version. A wide window means flexibility; a narrow one
  means "you must stop *now*".
- **Correctness checks:** tests compare the fast maths with a slow lap-by-lap sum
  (they agree to the microsecond), check the best 1-stop against brute force, and
  confirm the optimizer's best plan is never slower than any real plan on the
  same model.

**Check result:** 61–105 ms per race (target < 2 s). On demo round 1 the best
plan is a 2-stop (S-S-M, stops ~18 and ~36), with the best 1-stop 5.7 s slower.
The top finishers mostly one-stopped or stopped under the SC.
Pre-race costing prices every stop at full green-flag loss, so a stop that
really happened under the SC looks worse here than it was. The race simulator
(Phase 5) and Verdicts (Phase 8) price that correctly.

**Interview questions**
- *Why can you search every plan instead of using a heuristic?* Each stint is
  O(1) to price, so even ~100k plans take milliseconds.
- *Why do S-S-M and S-M-S tie?* Without traffic, stint order doesn't change
  total time: fuel burn is the same whatever you do. Traffic and track position
  break the tie, which is the simulator's job.
- *What's a pit window for?* It turns one "optimal lap" into a range, which is
  what real strategists plan around, because the race rarely goes exactly to plan.
