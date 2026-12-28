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

---

## Phase 4: Live calls and radio (`strategy.py`, `radio.py`)

**What:** for any driver at any lap, the engine compares *box this lap*, *box in
k laps* (k ≤ 10), *box later* and *no more stops*, each with its best follow-up
plan. It outputs `BOX`, `BOX IN k` or `STAY OUT`, the time deltas, a confidence
level, and the undercut/threat picture. `radio.py` turns that into Expert and
Beginner text.

**Key ideas**
- **No peeking:** a call at lap L uses a model fitted only on laps ≤ L
  (`live_model`). That's what a real pit wall would know, and Verdicts depend on it.
- **SC discount:** if the current lap is under SC/VSC, boxing next lap costs
  45%/60% of a normal stop. That's why most of the field gets `BOX` on demo lap 31.
- **Confidence:** the gap between the best "box now" option and the best "don't
  box now" option. Under 0.5 s is *low* ("marginal call"), under 1.5 s *medium*.
- **Undercut:** if we box next lap, our out-lap is on new tyres while the car
  ahead does one more lap on old ones. `gain = their old-tyre lap − (our new-tyre
  out-lap + 1.0 s out-lap penalty)`. It's ON when gain > gap. The **threat** is the
  same sum from the car behind's point of view.
- **`simulate(plan)`:** scores any plan string like `M-H:24` against the optimum,
  with warnings for illegal stints.
- **Templates, not AI:** every radio word comes from a template filled with the
  engine's numbers, so nothing is made up and it costs nothing to run.

**Two bugs found and fixed while building this (good interview stories):**
1. *Max stint mid-race.* At lap 10 nobody has done more than 10 laps on a set,
   so "observed max × 1.1" said tyres last 11 laps and the engine told half the
   field to box. Fix: mid-race, never go below the typical max stint, because
   the stints are still running. (This is called *censored data*.)
2. *Extrapolation.* A curve fitted on tyre ages 1–10 can do anything at age 25
   (here it predicted an 8 s cliff). Fix: mid-race, the fitted curve is used only
   up to the oldest age actually seen, then continues with the typical wear
   shape. The stint cost is still closed form, done in two pieces.

**Check result:** on the demo SC lap (31), 13 of 20 drivers get `BOX` (the
others had just stopped or are on fresh tyres).

**Interview questions**
- *Why fit the model only on laps so far?* Otherwise the call would use future
  information, which would make Verdicts unfair and accuracy numbers dishonest.
- *What's extrapolation risk?* Models are trustworthy inside the data they saw.
  Outside it, polynomials especially can swing wildly.
- *Why template radio instead of an AI model?* It's deterministic, free and
  explainable: every number in a message traces back to a calculation.

---

## Phase 5: Race simulator (`sim.py`)

**What:** a lap-by-lap simulation of all cars together. Each car's lap time comes
from the tyre model plus pit loss. Then the cars interact: traffic, overtakes and
the safety car. It can start from the grid or from the real race state at any lap.

**Key ideas**
- **Traffic:** if a car would pass the one ahead but its pace advantage that lap is
  below `OVERTAKE_DELTA`, it's stuck 0.3 s behind ("dirty air"). Pit-lane swaps don't
  count as overtakes.
- **`OVERTAKE_DELTA` per race:** found from real passes: a car directly behind
  (within 1.5 s) that's ahead one lap later, neither pitting, green flag. Its pace
  advantage is recorded, and the 20th percentile is "the advantage at which passes
  start to happen". The demo truth is 0.75 s; the estimate is 0.80–0.85 s.
- **Safety car:** everyone laps slowly and gaps halve each lap down to 0.8 s per
  position, so stopping under the SC costs places but not the gap. For SC laps that
  really happened, the simulator uses the field's *real* lap times. The 1.4x rule
  is only for hypothetical SCs.
- **Monte Carlo:** add random noise to every lap (sized by the model's RMSE) and
  make passes probabilistic (`sigmoid((advantage − OVERTAKE_DELTA)/0.25)`). Run it
  200 times and count where each driver finishes, which gives position *probabilities*.
- **Spearman correlation:** compares two *orderings*. +1 means the same order,
  0 no relation. It's the right metric for "did we get the finishing order right?"
- **Speed:** the first version took 64 ms per race (12 s for 200 Monte Carlo runs).
  Profiling showed most time went on work repeated every run (pandas lookups,
  per-lap model calls). Caching the race context and vectorising lap times per stint
  brought it to **1.5 ms per race and 0.4 s for 200 runs**: about 40x faster, with
  identical results.

**Validation (replay every real strategy from lap 1):**

| Race | Order correlation | Time MAE |
|---|---|---|
| Port Aurora (SC) | +0.975 | 4.1 s |
| Valmora (SC) | +0.984 | 3.3 s |
| Cedar Ridge (no SC) | +0.977 | 3.0 s |

The first version had 14–17 s error on SC races: the fixed 1.4x SC pace didn't
match how fast the field really lapped. Using observed SC lap times fixed it.

**Interview questions**
- *Why simulate all cars together instead of one at a time?* Strategy is
  relative: an undercut only works if you rejoin ahead of someone. Traffic and
  track position only exist with all cars on track.
- *Why is validation the gate for later phases?* What-ifs and verdicts are only
  as believable as the simulator. If it can't replay the real race, its
  alternatives mean nothing.
- *What made it 40x faster?* Not repeating work: cache what doesn't change between
  runs, vectorise with numpy, and keep the hot loop on plain Python floats.

---

## Phase 6: Accuracy Record (`accuracy.py`)

**What:** measures how good Lap Zero is, and lists its biggest misses.

**Key ideas**
- **Train/test split:** fit the tyre model on laps up to 60% of the race, then
  predict the last 40% and measure the error (RMSE). Testing on the same laps the
  model was fitted on would flatter it; holding data back is how you get an honest
  number.
- **Pit-window hit rate:** of the real *green-flag* first stops, how many fell
  inside our window? SC stops are excluded because nobody plans those. When a
  locked pre-race prediction exists (Phase 9) its windows are used; otherwise the
  race model's windows, clearly labelled "hindsight".
- **Simulator validation** comes from Phase 5.
- **"Where we got it wrong":** misses from all three checks are scored on one
  severity scale (2 places = 3 laps off a window = 0.3 s/lap bias) and the worst 3
  are listed, each with a likely reason.

**The one-sentence answer (demo season):**
> Across 3 races, Lap Zero predicts unseen lap times to within 0.36 s (RMSE),
> gets 45% of real first stops inside its pit window, and reproduces finishing
> orders with 0.98 rank correlation.

**Why 45% is fine to publish:** the demo teams follow fixed, deliberately imperfect
plans (some stop 7 laps early to cover a rival, some extend). A model that
*recommends* the optimal stop shouldn't match teams that don't follow it. The
"wrong" list says exactly that. Publishing a modest number with reasons is more
credible than a suspiciously perfect one.

**Interview questions**
- *Why not test on all laps?* The model was fitted on them, so it would partly
  measure memory, not prediction.
- *Why only green-flag first stops?* SC stops are reactions to a random event; no
  pre-race window could predict them, and including them would punish the model
  for the wrong thing.
- *Why rank misses on a common scale?* So the list shows the most important
  failures, not just the most numerous kind.

---

## Phase 7: What-If Machine (`whatif.py`)

**What:** change a decision (move a stop, add one, remove one, change a tyre),
optionally a rival's too, and re-run the race from the lap before the first change,
with everyone else keeping their real decisions.

**Key ideas**
- **Compare sim with sim:** the what-if is compared with a *baseline* simulation
  of the real decisions from the same lap, not with the real result. Both runs
  share the model's errors, so the difference isolates the effect of the decision.
  (Same idea as a control group in an experiment.)
- **Common random numbers:** in Monte Carlo mode, each what-if run reuses the
  *same* random noise as its baseline run, so luck cancels out and 200 runs give a
  stable "better in X% of runs".
- **Legality check:** a plan using one compound, or running a tyre past its
  max stint, gets a warning. Presets skip those, because "what if he never
  stopped" isn't an interesting question.
- **Presets:** try small changes for every driver (move a stop ±3/±5 laps, swap a
  compound, take or skip an SC stop), keep the legal ones, and rank by
  `positions swung / (1 + size of change)`, with gains counting double. Then take
  the top 3 different drivers.
- **URL form:** `move:24>18`, `add:31:M`, `remove:31`, `tyre:2:H`, so any what-if
  can be put in a shareable link.

**Check result:** a single what-if takes ~130 ms (target < 1 s), and Monte Carlo
200 runs take ~0.6 s (target < 5 s). Results make racing sense: e.g. in Valmora,
SVE pitting 3 laps later would have landed the stop under the safety car and
won the race.

**Interview questions**
- *Why re-run from the lap before the change, not lap 1?* Everything before the
  change really happened. Starting there keeps the real race state and saves time.
- *Why is a baseline needed?* The simulator isn't perfect; comparing two
  simulations with the same flaws shows the decision's effect, not the
  simulator's error.
- *What are common random numbers?* Giving both sides of a comparison the same
  random draws, so the difference isn't noise.

---

## Phase 8: Verdicts (`verdicts.py`)

**What:** every real pit stop, and every SC/VSC where a driver stayed out, gets a
grade.

**How one verdict is made**
1. **Call at the time:** the live engine (Phase 4) runs with the model fitted only
   on laps before the decision, plus the fact that the SC came out on that lap.
   That's what a strategist could have known.
2. **Cost:** the What-If Machine re-runs the race from that lap with each legal
   alternative: stop 1–5 laps earlier or later, another compound, skip the stop,
   or (for an SC stay-out) take the cheap stop or bring the next one forward.
   Cost = how much faster the best alternative was (0 if the real decision was best).
3. **Grade:** < 0.5 s A+, < 1.5 A, < 3 B, < 6 C, < 10 D, else F.
4. **Tags:** *Textbook* (agreed with the call, cheap), *Masterstroke* (went against
   the call and every alternative was ≥1.5 s worse), *Gamble paid off* (went against
   the call, still cheap), *Costly* (≥ 6 s), *Missed SC window* (stayed out under the
   SC and that cost ≥ 1.5 s).
5. **Confidence:** re-run real vs best alternative 30 times with Monte Carlo noise
   (same random numbers for both). The share of runs that agree with the verdict
   gives high (≥85%), medium (≥65%) or low.

**Fairness rules (each fixed a real bug found while building)**
- A stop decided during an SC lap is judged *knowing* the SC was out. Without
  this, the call ignored the cheap stop.
- Moving a green stop *into* an SC is credited to the SC verdict only, so the same
  missed opportunity isn't charged twice.

**Demo round 1, the three worst calls:** COR, ASH and FOX all stayed out under the
lap-31 safety car while the engine (with only the information of the time) said BOX.
Each lost 17–23 s and 1–6 places, with high confidence. That matches the classic
real-world lesson: a cheap SC stop is very hard to beat.

**Wording:** every verdict carries "Model estimate, not a judgement of the team".

**Interview questions**
- *How do you stop hindsight bias in "call at the time"?* The model is refitted on
  laps up to the decision only, and the call uses only that model.
- *Why can a team get an F and still win?* The grade is about one decision versus
  its alternatives, not the result: you can win despite a costly call.
- *Why Monte Carlo for confidence?* A 0.4 s "cost" might be noise. If the
  verdict flips in half the random runs, it's low confidence and we say so.

---

## Phase 9: Pre-race predictions and locking (`predict.py`)

**What:** before a race, predict each team's strategy from practice data, give
plan probabilities, and lock the prediction so it can't be changed after the start.

**Key ideas**
- **Long runs:** ≥ 5 consecutive practice laps within 107% on one set. Teams hide
  their fuel loads, so absolute lap times lie, but *how fast laps slow down*
  during a run still shows tyre wear.
- **Fuel inside a run:** the car burns 0.06 s/lap of fuel during a run, which
  hides some wear. Each run gets its own intercept (unknown fuel and driver), one
  slope per compound is fitted, and FUEL_EFFECT is added back. Demo truth is soft
  0.07–0.09, medium 0.045–0.06, hard 0.03–0.04 s/lap; we get 0.086 / 0.058 / 0.036.
- **Blending with priors:** `b = (n x measured + 30 x prior) / (n + 30)`. A prior
  (last year's race at this circuit, else typical values) counts as 30 laps of
  evidence, so a single noisy run can't dominate. Team wear multipliers are shrunk
  toward the field the same way.
- **Monte Carlo over uncertainty:** 500 times: draw wear, offsets and pit loss from
  their standard errors, maybe add an SC (a cheap lap to pit on), re-run the
  optimizer. "S-S-M wins 27%" means it was best in 27% of those plausible worlds.
- **Locking:** saved with a UTC timestamp and a **SHA-256** fingerprint of its
  content. After the race start, `lock()` refuses to write. The files are committed,
  so git history proves when they existed. Any later edit breaks the hash, and
  `load_prediction` reports `verified: false`.
- **Backtests** (predicting a past race from its practice only) are saved separately
  in `predictions/backtests/` and always labelled, never passed off as locked.

**Demo backtest scores:** stop count right for 32 / 37 / 58% of drivers, first-stop
error ~4–6 laps. The demo teams follow fixed scripts rather than the optimum,
which caps these numbers. With real teams (who do run strategy models) expect
better.

**Interview questions**
- *How do you prove a prediction wasn't edited after the race?* Hash plus
  timestamp, committed to git before the start. Change anything and the hash
  no longer matches.
- *Why can't practice give absolute pace?* Unknown fuel loads (and engine modes).
  Differences *within* a run are still informative.
- *What's a prior?* What you believe before seeing this race's data; it stops thin
  data from producing wild numbers.

---

## Phase 10: Pipeline (`pipeline.py`)

**What:** `python -m lapzero.pipeline --year Y --round R` computes everything for a
race and writes static JSON files (`race`, `strategies`, `verdicts`,
`whatif_presets`, `accuracy`) plus a season file. `--demo` publishes the whole demo
season. Those files are committed as the sample, so the app loads instantly.

**Key ideas**
- **Precompute, then serve:** heavy work (verdicts take ~8 s per race) runs once
  after a race, not every time someone opens the page. The website just reads JSON.
- **Determinism:** publishing twice gives *byte-identical* files. Keys are sorted,
  floats rounded to 4 decimals, NaN becomes null, and every random number has a
  fixed seed. **Bug found:** verdict confidence was seeded with Python's `hash()`,
  which is randomised per process for security. Switching to CRC32 (a stable
  checksum) fixed it. Determinism matters because it makes changes reviewable
  (a git diff shows only what really changed) and results reproducible.

**Check result:** 3 demo races published in ~37 s; a second run produced identical
SHA-256 hashes for every file.

**Interview questions**
- *Why not compute everything on request?* Verdicts take seconds per race; a page
  must load in under 2. Precompute once, serve many times.
- *Why does determinism matter?* Reproducibility and clean diffs. If output changed
  every run, you couldn't tell a real change from noise.

---

## Phase 11: API (`api.py`, `run.py`)

**What:** a FastAPI web server with every endpoint from the guide: schedule, race,
call, simulate, whatif (+ presets), verdicts (+ season), prediction, accuracy,
plus `config` and `home`. Interactive docs are at `/docs`.

**Key ideas**
- **REST API:** URLs that return data (JSON), not pages. The dashboard calls
  `/api/race?year=0&round=1` and draws what comes back. `GET` reads; `POST` is used
  for what-ifs because the request has a body (the list of changes).
- **Published first, computed second:** if the pipeline has written a race's JSON,
  it's served straight from disk (fast). Otherwise it's computed once and kept in
  an in-memory cache (`lru_cache`).
- **Friendly errors:** every failure returns `{"error": "<plain English>"}` with the
  right status code (404 not found, 400 bad request, 422 invalid parameter), never
  a stack trace. Unknown driver: "No driver 'ZZZ' in this race."
- **`python run.py --demo`** publishes the demo season on first run (no internet
  needed) and serves it on http://localhost:8000.

**Interview questions**
- *What's the difference between 400, 404 and 422?* 400: the request makes no sense
  (bad plan). 404: the thing doesn't exist (race or driver). 422: a parameter has the
  wrong type (year=abc).
- *Why cache live calls?* The same driver/lap is asked for repeatedly while scrubbing
  the replay, and each call is ~40 ms of maths.

---

## Phase 12: Web shell, routing and Replay (`web/`)

**What:** the dashboard: top bar (LAP ZERO wordmark, season and race pickers,
Beginner/Expert toggle), tabs, a Home page, the legal footer on every page, a hash
router with deep links, and the Replay tab.

**Key ideas**
- **No build step, no framework:** plain HTML, CSS and JavaScript **ES modules**
  (`import`/`export` natively in the browser). Each tab is a module in `js/views/`,
  loaded only when opened (`import()`), so the first page loads fast.
- **Hash router:** the part of the URL after `#` holds the whole view state, e.g.
  `#/replay/0/1?driver=KAI&lap=31`. Changing it doesn't reload the page, and any
  view can be shared by copying the link. While scrubbing laps, `history.replaceState`
  updates the URL without filling the back-button history.
- **Replay:** the timing tower is computed in the browser from the race's laps
  (gaps = difference in elapsed time at the line). The engineer panel calls
  `/api/call` for the focused driver and lap; the radio feed logs each new call
  while playing. The stint chart only shows laps up to the cursor (no spoilers),
  with the SC shaded. Keyboard: ←/→ and space.
- **Beginner/Expert:** one toggle switches every message between its two variants.
  The choice is remembered (in `localStorage`, wrapped in try/catch so private
  browsing doesn't break it).

**Interview questions**
- *Why hash routing instead of server routes?* The server only serves static
  files and the API; the browser handles navigation and every state is a shareable URL.
- *Why lazy-load views?* The Home page shouldn't wait for the What-If code.

---

## Phase 13: Charts (`web/js/charts.js`)

**What:** a small hand-written SVG chart library: line/scatter charts, bar charts,
the stint chart (lap cursor + SC/VSC shading + compound letters) and HTML plan bars.
The Model tab uses it to draw the fitted wear curves over the real laps, and
actual vs predicted lap times.

**Key ideas**
- **SVG** is vector graphics described as markup (`<line>`, `<rect>`, `<path>`).
  A chart is: map data values to pixels with a *linear scale*
  (`pixel = r0 + (v − d0) × (r1 − r0)/(d1 − d0)`), then draw shapes there.
- **Readable ticks:** steps are always 1, 2, 2.5 or 5 × a power of ten.
- **Tooltips everywhere:** an invisible rectangle over the plot finds the data
  point nearest the pointer (`scale.invert` maps pixels back to values).
- **Chart rules followed:** one y-axis per chart, compound shown by letter *and*
  colour (colour-blind friendly), quiet gridlines, a dashed line where a compound
  uses typical values instead of fitted ones.

**Check result:** no overlaps or sideways scrolling at 1366×768 or 390 px (checked
with screenshots). Two bugs fixed: a stray cursor line, and tooltip text leaking
onto axis labels.

**Interview questions**
- *Why no chart library?* Full control over the look, no dependency, and it
  shows you understand what a chart actually is: scales, axes and shapes.
- *How does the tooltip find the nearest point?* Convert the pointer's pixel x
  back to a data value with the inverse scale, then pick the closest point.

---

## Phase 14: Planner and What-If UI

**Planner:** the top 8 plans from the start with stint bars and pit windows, a bar
chart of "how much slower if the first stop is on lap N" (green = inside the
window), a plan builder (pick tyres and pit laps, score it via `/api/simulate`,
see rule warnings), and every driver's real plan priced on the same model.

**What-If:** pick a driver, then one of *their* decisions (each pit stop, the
starting tyre, or a safety car they stayed out under), then the change (pit on
another lap, don't stop, other tyre, take the SC stop). The result shows the
radio-style summary, real vs simulated vs what-if position, time gained, the
lap-by-lap time difference, the gap to the rival whose order flipped, the full
finishing-order changes and, with Monte Carlo on, the probability of each
finishing position for both choices. The three precomputed presets are one click away.

**Deep links:** `#/whatif/0/1?driver=KAI&change=add:31:M&mc=1` opens the page with
everything selected and runs it, so any what-if can be shared.

**Interview questions**
- *Why only offer the driver's own decisions?* Changing something a driver never
  had to decide isn't a meaningful question; a constrained form also prevents
  invalid input.
- *What does "simulated real" mean, and why show it next to the real result?* It's
  the simulator's replay of what actually happened. The what-if is compared with it,
  and showing both keeps the model honest about its own error.

---

## Phase 15: Verdicts, Predictions, Accuracy and Model tabs

- **Verdicts:** the three costliest calls and the best calls first, then a card per
  team (team grade = average cost per decision) listing every graded decision with
  tags, confidence (and the share of Monte Carlo runs behind it), what the engine
  said at the time, a "Try the alternative" link into the What-If Machine, and a
  share card. A Season tab shows strategy time lost per team. The page always says
  grades are model estimates.
- **Predictions:** LOCKED vs BACKTEST badge, the best plan, how often each plan won
  the Monte Carlo runs, the predicted plan per team, the full SHA-256 hash with a
  "content matches" check and a copy button, and the score once the race has run.
- **Accuracy:** the one-sentence answer at the top, then **"Where we got it wrong"**
  (front and center, as the guide asks), headline numbers, a race-by-race table
  and every first stop against its window.
- **Model:** built in Phase 13.

**Interview question**
- *Why put the misses at the top of the Accuracy page?* Trust. Anyone can show
  a good number; showing exactly where and why you were wrong is what makes the
  good numbers believable.

---

## Phase 16: Beginner/Expert, glossary, share cards

- **Beginner/Expert:** every message the engine produces has two versions
  (`{"expert": ..., "beginner": ...}`); one toggle in the top bar switches all of them
  and re-renders the page.
- **Glossary tooltips:** in Beginner mode, terms like *undercut*, *pit loss*, *stint*,
  *safety car* and *Monte Carlo* get a dotted underline. Hover or tab to them for a
  plain-English definition (keyboard users get it on focus).
- **Share cards (`cards.js`):** verdicts, what-ifs and predictions can be exported as
  PNGs in 1080×1350 (Instagram-style portrait) or 1200×675 (X/LinkedIn landscape).
  They're drawn with the Canvas API (`fillText`, `fillRect`, word wrapping done by
  measuring text width) and saved with `canvas.toDataURL("image/png")`. Every card
  carries the LAP ZERO wordmark and the data credit / unofficial notice. Examples:
  `docs/card-verdict-portrait.png`, `docs/card-verdict-landscape.png`.

**Check still to do (needs you):** show a card to a friend who doesn't watch F1.
Can they tell what it means?

---

## Phase 17: Hitting the quality bar

Everything in the guide's quality bar was measured with real tools (Playwright for
timing and layout, Lighthouse for performance/accessibility, pytest-cov for coverage).
The before/after table is in `docs/QUALITY.md`. Fixes: layout shift on Replay
(Lighthouse performance 79 → 98), button contrast (3.58:1 → 4.85:1), two accessible
names, text size, and tests for the real FastF1 path using a fake FastF1 (coverage
86% → 88%).

**Key ideas**
- **CLS (cumulative layout shift):** how much the page jumps while loading. The fix
  is to reserve space for content before it arrives.
- **Contrast ratio:** (lighter luminance + 0.05) / (darker + 0.05). AA needs 4.5:1
  for normal text.
- **Testing code that needs a service you can't reach:** replace the service with
  a *fake* that behaves the same way (here, a fake FastF1 returning the demo's
  FastF1-shaped tables). This is called mocking/faking.

**Interview question**
- *How do you know the app is fast?* I measured it: every tab renders in under
  0.2 s, a what-if takes under 40 ms and 200 Monte Carlo runs about 0.7 s.

---

## Phase 18: Portfolio and launch

- **README:** GIF, screenshots, the model with its formulas, the accuracy record
  (with its misses), limitations, architecture, how to run and deploy.
- **About page** in the app: what Lap Zero is, how it works in five steps, the live
  accuracy sentence, limitations, data credit and legal notice.
- **Deployment:** `render.yaml` (Render blueprint, free plan) and `Procfile`
  (Railway). The server is one command: `uvicorn lapzero.api:app`.
- **Automation (GitHub Actions):** `tests.yml` runs the tests on every push and
  fails under 80% coverage; `publish-after-race.yml` publishes the latest finished race
  every Monday and commits the JSON; `lock-prediction.yml` locks the next race's
  prediction every Saturday evening. New helpers: `pipeline --latest`, `predict --next`.
- **Launch post draft:** `docs/LAUNCH_POST.md`.

**Interview questions**
- *Why commit published JSON and predictions from a bot?* The repo becomes the
  public, timestamped record: anyone can see when each prediction was locked and
  that it was never edited.
- *What's a cron schedule?* A time rule like `43 20 * * 6` (20:43 UTC every Saturday)
  that tells the scheduler when to run a job.

## After launch: the 3D front page

Lap Zero now opens on a scroll-driven 3D story (`web/js/views/home.js` +
`web/js/landing/scene.js`). It rides one real driver's race from the demo season:
KAI's lap-31 safety car, the engineer's BOX call, the team staying out, the re-run
race (P4 → P2), the verdict, and the accuracy record. "Enter the pit wall" drops
you into Replay at that exact lap.

- **Three.js (the only new library, 3D only):** a JavaScript library that draws 3D
  scenes with the GPU through WebGL. It's vendored as one file in `web/vendor/`
  (copied from npm, MIT licence) and loaded with an **import map**, a small JSON
  block in `index.html` that tells the browser where `import "three"` lives, so
  there's still no build step.
- **The trace is real data:** one point per lap, x = lap number, height =
  `log(1 + |lap time − median|)`. The log squashes huge laps, like a 127 s
  safety-car lap, so normal 0.5 s differences still show.
- **A tube along a curve:** a Catmull-Rom spline (a smooth curve through every point)
  wrapped in a `TubeGeometry`. A small shader (a GPU program) colours the part the
  car has already driven red, the part ahead dim, and the safety-car laps amber.
- **Scroll is time:** each chapter turns "how far you've scrolled" into
  `{lap, camera shot, split reveal}`. The camera eases toward its target with
  exponential damping, `k = 1 − e^(−9·dt)`, so it glides instead of snapping.
- **Honesty:** every number comes from the API. The what-if tests the exact stop
  the engineer called (mediums), and the verdict names its own best alternative
  (hards) separately. There are no hard-coded claims.
- **Reduced motion:** if the OS asks for less motion, each chapter gets one still
  camera, text appears with no slide or blur, and page transitions are off.
- **Smooth page changes:** the **View Transitions API** fades between the front page
  and the app (95 ms out, 240 ms in). Tab switches inside the app stay instant.
- **Speed:** the server now **gzips** responses (Three.js goes from 690 KB to 170 KB)
  and lets browsers cache `/vendor` and `/fonts` for a week. Heavy work is split
  into short tasks and shaders compile asynchronously, so a phone stays responsive.
  Lighthouse: desktop 99–100 across the board, mobile 90–91 performance and 100 for
  the rest.

**Interview questions**
- *Why vendor Three.js instead of using a CDN?* No build step, it works offline
  in `--demo` mode, and it doesn't depend on another site staying up.
- *What's damping?* Each frame the camera moves a fixed fraction of the remaining
  distance, so it starts fast and slows down near the target, like an ease-out.
- *What did the design review catch?* The engineer called mediums, but the what-if
  tested hards. The page was "proving" a different call from the one it showed,
  and fixing that kept the story honest.

## After launch: accounts and Lap Zero Pro (`accounts.py`, `billing.py`, `report.py`)

**What it does.** Visitors can create an account and subscribe to Pro through Stripe. Pro unlocks
Monte Carlo what-ifs, rival what-ifs, the season verdict table and the Strategy Report.

**Key ideas, in plain English**
- **Password hashing (scrypt).** We never store passwords. We store `scrypt(password, salt)`, a
  one-way scramble that's slow on purpose, so a stolen database can't be guessed through quickly.
  The *salt* is a random value per user, so two people with the same password get different hashes.
- **Signed cookies (HMAC).** After sign-in the browser holds `user.epoch.expiry.signature`. The
  signature is an HMAC: a fingerprint of the message made with a secret only the server knows. Change
  one character and the fingerprint no longer matches, so cookies can't be forged. Bumping `epoch`
  signs a user out on every device.
- **Webhooks.** Stripe tells *us* when something changes (paid, renewed, cancelled) by POSTing to
  `/api/billing/webhook`. We verify Stripe's HMAC signature and timestamp, record the event id so a
  repeat is ignored, then re-read the subscription from Stripe instead of trusting the message.
- **Server-side paywall.** Hiding a button isn't security: anyone can call the API directly. So
  every Pro endpoint checks the signed-in user and returns HTTP 402 "Payment Required" if they
  aren't Pro. The page just turns that into an upgrade card.
- **CSRF.** Another website could make your browser POST to Lap Zero with your cookie. We set the
  cookie `SameSite=Lax` and reject POSTs whose `Origin` header isn't our own site.

**Interview questions to practise**
- *Why not store passwords encrypted instead of hashed?* Encryption can be reversed by whoever holds
  the key; a hash can't. We only ever need to check a password, never read it.
- *What stops someone getting Pro by editing JavaScript?* Nothing in the browser decides Pro. The
  server checks it on every request.
- *What if Stripe sends the same webhook twice, or out of order?* Each event id is stored once, and
  we always fetch the subscription's current state from Stripe, so order doesn't matter.
- *Why no Stripe SDK?* A deliberate choice to avoid a dependency: the API is plain HTTPS form posts,
  and the webhook check is about ten lines of `hmac`. The trade-off is more code we own and test.

**Hardening pass (things a reviewer would poke at)**
- *Free Pro by email was unsafe:* emails aren't verified, so anyone could sign up with the owner's
  address first. Free Pro is now a database flag that only someone with server access can set
  (`python -m lapzero.admin grant-pro`).
- *Double charges:* we create the Stripe customer before checkout, so Stripe's "one subscription
  per customer" setting can refuse a second one.
- *Abuse limits:* sign-ups per IP per hour, sign-in failures per email and IP, a cap on changes
  per what-if, and a rate limiter whose memory can't grow forever.
- *Migrations:* when a new column is added, older databases get it automatically on first open.
