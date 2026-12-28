# Lap Zero — project guide for Claude Code

**Lap Zero is the F1 strategy app that tells you what the right call was, proves it,
and lets you rewrite the race.**

It loads real Formula 1 timing data with FastF1, models tyres, fuel, pit loss and
on-track battles, and then:
1. replays any race lap by lap with a live "race engineer" making pit calls,
2. grades every team's real strategy decisions (**Verdicts**),
3. lets you change one decision and re-run the race (**What-If Machine**),
4. predicts each race's strategy before it starts, locked and timestamped
   (**Pre-Race Predictions**),
5. publishes its own hit rate, misses included (**Accuracy Record**).

Most rival apps only *show* data. Lap Zero makes *judgements* and is open about how
accurate they are. Every feature should serve that idea.

## Who I am and how to work with me

- I'm a first-semester computer engineering student. This is my portfolio project and I
  must be able to explain every part of it in an interview.
- After each change, give me a short plain-English summary of **what** you changed and
  **why**. Explain any new concept (least squares, Monte Carlo, closed-form sums, REST)
  in 2–3 sentences the first time it appears.
- Work in small steps. Run the tests after every step. Don't start the next phase in
  `BUILD_PLAN.md` until the current phase's check passes.
- Ask me before adding a dependency, changing the folder layout, or changing a product
  decision below.

## Product decisions (already made — don't change without asking)

| Decision | Choice |
|---|---|
| Name | **Lap Zero** (wordmark: `LAP ZERO`, package name `lapzero`) |
| Platform | Web app: Python backend + browser dashboard, run on my laptop first, deployed later |
| Core focus | Pit strategy: calls, verdicts, what-ifs, predictions |
| Look | Pit-wall engineer screens: dark, dense, monospace numbers, timing tower, thin telemetry-style traces |
| Audience | Fans (Beginner mode) **and** recruiters/data nerds (Expert mode) |
| Data | Public timing data via FastF1 only. No live-timing claims, no broadcast footage, no official team radio audio |
| Monetization | **Lap Zero Pro via Stripe**, $4.99/month or $49/year (decided Dec 28). Pro = Monte Carlo what-ifs, rival what-ifs, the season verdict table and the Strategy Report. Replay, Planner, single what-ifs, race verdicts, Predictions and the Accuracy Record stay free. Enforced on the server. No new dependencies: Stripe is called with the standard library. Real-race data goes behind the paywall only after its licence is checked. |
| Data, current status | **Build on the offline demo weekend for now.** Since FastF1 3.9, full timing (compounds, track status, practice) needs an F1TV login, which isn't set up. Steps in BUILD_PLAN.md that say "a real race" run on the demo until a real-data source is chosen. Keep `data.py` FastF1-ready so real data plugs in later. |

### Legal and brand rules
- Never use "F1", "Formula 1", the F1 logo, team logos or official fonts in Lap Zero's
  name, logo or marketing. Driver codes and team names from the data are fine.
- Footer on every page: *"Lap Zero is unofficial and not associated in any way with the
  Formula 1 companies. F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP,
  GRAND PRIX and related marks are trade marks of Formula One Licensing B.V. Data via
  FastF1."*
- Verdicts are always phrased as *model estimates*, never as facts about a team's
  competence.

## Tech stack

- Python 3.11+, **FastF1** (brings pandas and numpy), **FastAPI** + **uvicorn**, **pytest**.
- Frontend: plain HTML + CSS + vanilla JavaScript **ES modules** (no build step, no
  framework, no chart library). Charts are hand-written **SVG**. Share cards use
  **Canvas**.
- FastF1 cache in `./cache`. Always call `fastf1.Cache.enable_cache("cache")` first.
- Config constants live in `lapzero/config.py`, never as magic numbers inside functions.

## Folder layout

```
lapzero/                      # repo root
  CLAUDE.md  BUILD_PLAN.md  README.md  requirements.txt  run.py
  lapzero/
    __init__.py
    config.py                 # all tunable constants
    data.py                   # FastF1 loading + normalize() -> RaceData / PracticeData
    demo.py                   # synthetic race + practice in FastF1's exact DataFrame shape
    model.py                  # cleaning, fuel correction, tyre model, pit loss
    strategy.py               # optimizer, live calls, undercut/threat, simulate(plan)
    sim.py                    # multi-car race simulator (traffic, overtakes, SC)
    whatif.py                 # change a decision -> re-run race from that lap
    verdicts.py               # grade every real strategy decision
    predict.py                # pre-race predictions from practice + priors, locking
    accuracy.py               # backtests + the public Accuracy Record
    radio.py                  # engineer radio text (beginner + expert variants)
    pipeline.py               # precompute + publish all JSON for a race
    api.py                    # FastAPI app, serves /web and /published
  web/
    index.html  style.css
    js/ app.js  api.js  state.js  router.js  charts.js  cards.js  glossary.js
    js/views/ replay.js  planner.js  whatif.js  verdicts.js  predictions.js  accuracy.js  model.js
  published/                  # generated JSON per race (git-ignored except samples)
  predictions/                # locked prediction files (committed: they're the proof)
  tests/
  cache/                      # git-ignored
```

## Demo mode (important)

`demo.py` builds a fake but realistic weekend: practice sessions with long runs, and a
57-lap race with fictional drivers and teams, mixed 1- and 2-stop strategies, on-track
overtakes, one safety car and one retirement. It outputs DataFrames with **the same
column names and dtypes as FastF1**, which go through the same `normalize()`. All tests
run offline on demo data, and `python run.py --demo` needs no internet. Use a fixed
random seed.

## FastF1 facts you'll need

- Schedule: `fastf1.get_event_schedule(year, include_testing=False)` gives
  `RoundNumber, EventName, Country, Location, EventDate, EventFormat`. A
  `"sprint..."` format means a sprint weekend, which has only one practice session.
- Session: `fastf1.get_session(year, round, "R" | "FP1" | "FP2" | "FP3" | "S")`, then
  `.load(laps=True, telemetry=False, weather=True, messages=False)`.
- `session.laps` columns used: `Driver, Team, LapNumber, LapTime, Time, Stint, Compound,
  TyreLife, PitInTime, PitOutTime, TrackStatus, Position`. Times are Timedelta, so use
  `.dt.total_seconds()`. Expect NaT/NaN anywhere.
- `session.results` provides `Abbreviation, FullName, TeamName, TeamColor` (hex without `#`),
  `Position, GridPosition, Status`.
- Total laps: use `session.total_laps` if present, else the max `LapNumber`.
- `TrackStatus` codes: `1` green, `2` yellow, `4` SC, `5` red, `6` VSC, `7` VSC ending.
- `Compound`: `SOFT, MEDIUM, HARD, INTERMEDIATE, WET`. Treat anything else as unknown.
- Good data exists from 2018 onward. Data appears some time after a session ends.
  The 2026 cars, tyres and power units differ a lot from earlier seasons, so models are
  fitted **per race**. Older seasons are only used as weak priors.

## Normalized data

`RaceData`: `meta` (year, round, event, location, total_laps, is_sprint), `drivers`
(code, name, team, color, grid, finish_pos, status), `laps` DataFrame
(`driver, lap, time_s, end_time_s, compound, tyre_age, stint, position, pit_in, pit_out, track_status`),
`track_status_by_lap` (lap -> GREEN/SC/VSC/RED/YELLOW).
`PracticeData`: the same lap columns per session, plus a `session` column.
Nothing outside `data.py` touches FastF1 objects.

## 1. Tyre and race model (`model.py`)

1. **Clean laps**: exclude lap 1, in-laps, out-laps, laps with track status containing
   4/5/6/7, missing times, unknown compounds, and laps > 107% of the driver's median.
2. **Fuel correction**: `corrected = time_s - FUEL_EFFECT * (total_laps - lap)`,
   with `FUEL_EFFECT = 0.06` s/lap.
3. **Tyre model**: one joint least-squares fit (`numpy.linalg.lstsq`):
   `corrected = driver_offset[d] + compound_offset[c] + b[c]*age + q[c]*age²`.
   The reference compound (most used) has offset 0. Fit, drop residuals > 3×MAD, refit.
   If `q<0`, refit that compound as linear. If `b<0`, clamp to 0. Only model compounds
   with ≥ 15 clean laps. Report the RMSE, laps used and the standard error of each
   parameter, since predictions need that uncertainty later.
4. **Max stint** per compound = observed max age × 1.1, at least 10 laps.
5. **Pit loss**: median over green-flag stops of `(in + out) − 2 × driver's median
   clean lap within ±5 laps`, clamped to 15–35 s, with 22 s as the fallback. Multiply
   by 0.45 under SC and 0.6 under VSC.
6. `predict_lap(driver, compound, age, lap)` and a closed-form
   `stint_cost(compound, start_age, length)` using Σa = n(n+1)/2 and Σa² = n(n+1)(2n+1)/6.

## 2. Strategy engine (`strategy.py`)

- **Race-start optimizer**: 1-, 2- and 3-stop plans. A dry race must use ≥ 2 different
  dry compounds. Respect stint limits and a 5-lap minimum stint. 1- and 2-stop plans are
  searched exactly, 3-stop on a 2-lap grid. Return the top 8 compound sequences with
  pit laps, total time, delta, and **pit window** (laps within +1.0 s of that plan's
  best). Target: under 2 s.
- **Live call** (driver, lap): compare *pit now* / *pit in k* (k ≤ 10) / *no more stops*,
  each with its best follow-up plan. Output `BOX` / `STAY OUT` / `BOX IN k`, the time
  deltas, and confidence (low under 0.5 s).
- **Undercut/threat**: gain ≈ the rival's next lap on old tyres − our out-lap on new
  tyres (+ `OUTLAP_PENALTY = 1.0` s). It's "ON" when gain > gap.
- `simulate(plan)` scores a single-car plan against the optimum.

## 3. Race simulator (`sim.py`): the engine behind What-If and Verdicts

A lap-by-lap simulation of **all cars together**.
- Each lap: every car's time = `predict_lap(...)` + pit loss on in/out laps (+ noise in
  Monte Carlo mode).
- **Traffic and overtaking**: if a car would pass the car ahead on track but its pace
  advantage that lap is below `OVERTAKE_DELTA`, it gets stuck at
  `ahead_time + DIRTY_AIR_GAP` (0.3 s). Estimate `OVERTAKE_DELTA` **per race** from the
  data (the smallest pace gaps at which real on-track passes happened), with 0.8 s as
  the fallback. In Monte Carlo mode, use pass probability
  `sigmoid((delta − OVERTAKE_DELTA)/0.25)`. Pit-lane position changes are not overtakes.
- **Safety car**: all cars run at 1.4× median lap time, and the field closes up to about
  0.8 s per position by the restart.
- **Start from any lap**: initialise from the real race state (real cumulative times,
  compounds and tyre ages) at lap L, then simulate forward. Pre-race mode starts from
  the grid.
- **Validation (must pass before What-If/Verdicts ship)**: replay every driver's real
  strategy from lap 1 and compare to the real result. Report the Spearman correlation of
  finishing order and the mean absolute error of final race time. Show both in the
  Accuracy Record.

## 4. What-If Machine (`whatif.py`)

Input: race, driver, change (e.g. "pit on lap 18 instead of 24", "hards instead of
mediums", "no stop under the SC", "pit under the SC on lap 31"), optionally a rival's
change too. Run the simulator from the lap before the first changed decision, keeping
everyone else's real decisions. Output: new finishing order, positions gained/lost, time
delta, a lap-by-lap gap chart (real vs what-if), and a radio-style one-line summary
("Pitting under the SC would have jumped LEC ahead of SAI — P3 instead of P5"). Add a
Monte Carlo option (200 runs) giving the probability of each finishing position.

## 5. Verdicts (`verdicts.py`)

For every real pit decision (and every SC/VSC where a driver did *not* pit):
- **Call at the time**: what the live engine would have recommended with only the
  information known on that lap.
- **Cost**: simulated result with the real decision vs the best alternative, from
  that lap with all other cars' real decisions fixed. Report seconds and positions.
- **Grade**: cost < 0.5 s **A+**, < 1.5 **A**, < 3 **B**, < 6 **C**, < 10 **D**, else **F**.
- **Tags**: *Masterstroke* (went against the model and gained), *Gamble paid off*,
  *Costly*, *Textbook*, *Missed SC window*.
- **Season table**: total strategy time lost per team, best and worst calls of the season.
- Always state that it's a model estimate and show its confidence.

## 6. Pre-Race Predictions (`predict.py`)

- **Long runs** from practice: ≥ 5 consecutive laps within 107% on one set of tyres.
  Practice fuel loads are unknown, so use long runs mainly for **degradation slopes**
  and take compound offsets from priors.
- **Priors**: the previous season's race model at the same circuit (if any), blended by
  number of laps. Historic SC/VSC rate at the circuit comes from past races' track
  status.
- **Output**: the predicted best strategy, top 3 alternatives with probabilities
  (Monte Carlo, 500 runs over parameter uncertainty + SC chance), pit windows, and the
  predicted strategy for each team.
- **Locking (key for trust)**: save to `predictions/{year}_{round}.json` with a UTC
  timestamp and SHA-256 hash, refuse to overwrite once the race start time has passed,
  and show the hash in the UI. Commit these files so git history proves they weren't
  edited.

## 7. Accuracy Record (`accuracy.py`)

For each race and the season to date:
- lap-time RMSE (fit on laps ≤ 60% of the race, test on the rest),
- % of real green-flag first stops inside the predicted pit window,
- pre-race prediction scores: stop-count accuracy and mean pit-lap error per team,
- simulator validation (order correlation, time MAE),
- a **"Where we got it wrong"** list with the 3 biggest misses and a likely reason.
Never hide bad results. Honesty is the selling point.

## 8. Engineer radio (`radio.py`) and Beginner/Expert modes

Template-based (no AI API, no keys, no cost). Each message has two variants:
- Expert: `"Box this lap. Hards. Undercut on NOR worth 1.6, gap 1.1. Δ vs stay out −2.3s."`
- Beginner: `"Pit now for hard tyres. Fresh tyres should let us jump Norris, who's just
  1.1s ahead."`
A Beginner/Expert toggle switches all wording in the UI. Beginner mode adds glossary
tooltips (undercut, overcut, degradation, pit loss, delta, stint, SC/VSC) from
`glossary.js`.

## 9. Pipeline and API

- `python -m lapzero.pipeline --year 2026 --round 20` loads the race (and practice),
  fits everything, and writes `published/2026/20/{race,strategies,verdicts,whatif_presets,accuracy}.json`.
  Running it twice gives the same output. `--demo` publishes the demo race.
- The API serves published JSON when it exists and computes (then caches) otherwise.

| Endpoint | Returns |
|---|---|
| `GET /api/schedule?year=` | races + which have published data |
| `GET /api/race?year=&round=` | meta, drivers, laps, stints, track status, model summary, strategies |
| `GET /api/call?year=&round=&driver=&lap=` | live call, options, undercut/threat, radio (both modes) |
| `GET /api/simulate?year=&round=&plan=` | single-car plan vs optimum |
| `POST /api/whatif` | body: race + changes (+ `mc: true`) → what-if result |
| `GET /api/verdicts?year=&round=` and `GET /api/verdicts/season?year=` | grades |
| `GET /api/prediction?year=&round=` | locked prediction + hash + score if race done |
| `GET /api/accuracy?year=` | the Accuracy Record |

`year=0` is the demo. Errors return JSON with a human message, e.g. "Timing data for
this race isn't available yet. It usually appears a few hours after the flag."

## 10. Dashboard (`web/`)

Pit-wall style: near-black background, thin 1px borders, small-caps labels, monospace
tabular numbers, and colour only where it means something.

- **Home**: latest race card (headline verdict, biggest what-if, prediction score) and
  the next race's locked prediction.
- **Tabs**: Replay · Planner · What-If · Verdicts · Predictions · Accuracy · Model.
- **Replay**: timing tower, stint chart with lap cursor and SC/VSC shading, engineer
  panel (big BOX/STAY OUT, options, undercut/threat, radio feed), lap scrubber with
  play/pause and speed (1×/2×/5×). Keyboard: ←/→ lap, space play.
- **What-If**: choose driver → decision → change → result with real-vs-what-if gap chart
  and finishing order diff. Presets: the 3 most interesting what-ifs per race
  (precomputed by the pipeline).
- **Verdicts**: per-race grade cards by team, plus a season table.
- **Predictions / Accuracy / Model**: as described above.
- **Deep links**: the URL hash holds the full view state
  (`#/whatif/2026/20?driver=LEC&change=pit:18`), so any view can be shared.
- **Share cards** (`cards.js`): any verdict, what-if or prediction exports a PNG
  (1080×1350 and 1200×675) with the LAP ZERO wordmark and the data credit.

Chart rules: one y-axis per chart, hover tooltips everywhere, compound shown by **letter
(S/M/H/I/W) as well as colour** (soft red, medium yellow, hard light grey, inter green,
wet blue), recessive grids, and direct labels only where useful.

## Quality bar ("best in the world" means these numbers)

- A published race renders in **under 2 s**, and UI interactions respond in **under 100 ms**.
- A What-If returns in **under 1 s**, and Monte Carlo in **under 5 s**.
- Works from **360 px** phones up to 4K, with a single-column layout under 768 px.
- Keyboard-accessible, visible focus, text contrast WCAG AA, and Lighthouse ≥ 90.
- Zero console errors, and every error state has a friendly message.
- Test coverage ≥ 80% on `lapzero/`.

## Commands

```
pip install -r requirements.txt
python run.py --demo                              # offline demo
python run.py                                     # http://localhost:8000
python -m lapzero.pipeline --year 2026 --round 20 # publish a race
pytest -q
```

## Definition of done for any change

Tests pass, `python run.py --demo` loads with no console errors, the quality bar isn't
made worse, and you've told me in plain English what changed and why.
