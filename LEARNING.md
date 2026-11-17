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
