# Lap Zero — build plan

Paste one prompt at a time into Claude Code. When a phase's check passes, commit
(`git commit -am "phase N"`) and run `/clear`, so Claude Code starts fresh and re-reads
CLAUDE.md. Before Phase 0, create a GitHub repo named `lapzero`.

**Realistic time:** about 5–6 months at 8–10 hours a week. Phases 0–8 give you a strong
portfolio piece (~3 months). Phases 9–18 make it one of a kind.

---

## Part A: the engine

### Phase 0: Setup
> Read CLAUDE.md. Set up the project: folder layout, config.py, requirements.txt
> (fastf1, fastapi, uvicorn, pytest, pytest-cov, httpx), .gitignore, a virtual
> environment, and an empty pytest suite. No app logic yet. Explain each file.

**Check:** `pytest -q` runs.

### Phase 1: Data and demo weekend
> Build data.py (RaceData, PracticeData, normalize) and demo.py exactly as CLAUDE.md
> describes, with the demo in FastF1's exact DataFrame shape. Write a script that prints
> 10 normalized laps for the demo and for a real 2026 race.

**Check:** Both print clean tables. Ask Claude Code to show you an in-lap, an out-lap
and an SC lap.

### Phase 2: Tyre model
> Build model.py: clean laps, fuel correction, the joint least-squares tyre model with
> robust refit and parameter standard errors, max stint, pit loss, predict_lap and the
> closed-form stint_cost. Add tests on the demo. Print and explain the fit for a real race.

**Check:** Tests pass and pit loss on a real race is roughly 18–28 s. Make sure you can
explain fuel correction.

### Phase 3: Optimizer
> Build the race-start optimizer with pit windows. Add tests. Compare the top 5 plans
> for a real race with what the top 5 finishers actually did.

**Check:** Runs in under 2 s and the best plan is sensible.

### Phase 4: Live calls and radio
> Build live calls, undercut/threat, simulate(plan), and radio.py with Beginner and
> Expert variants. Add tests, including an SC lap where pitting is favoured.

**Check:** On the demo SC lap, at least one driver gets a BOX call.

### Phase 5: Race simulator
> Build sim.py exactly as CLAUDE.md section 3 describes: multi-car, traffic,
> per-race OVERTAKE_DELTA, safety car, start from any lap, and Monte Carlo mode. Then
> run the validation on the demo and three real 2026 races and report the order
> correlation and time MAE.

**Check:** The order correlation is clearly positive (aim for > 0.8). If it isn't, ask
Claude Code to explain why and improve it before moving on. Everything after this
depends on the simulator.

### Phase 6: Accuracy core
> Build accuracy.py: lap-time RMSE with a train/test split, the pit-window hit rate and
> simulator validation, plus the "Where we got it wrong" list. Print a report for three
> real races.

**Check:** You can say in one sentence how accurate Lap Zero is.

### Phase 7: What-If Machine
> Build whatif.py per CLAUDE.md section 4, including rival changes, Monte Carlo and the
> one-line summary. Add tests. Then find the 3 most interesting what-ifs for a real race
> automatically (the biggest position swings from small changes).

**Check:** A what-if returns in under 1 s, and the results make racing sense.

### Phase 8: Verdicts
> Build verdicts.py per CLAUDE.md section 5: call-at-the-time, cost, grades, tags and the
> season table. Print the verdicts for a real race and explain the three worst calls.

**Check:** The verdicts match what commentators said about that race, or you can explain
why the model disagrees.

## Part B: the one-of-a-kind features

### Phase 9: Pre-race predictions and locking
> Build predict.py per CLAUDE.md section 6: long runs, priors, Monte Carlo, the
> per-team predictions and SHA-256 locking that refuses to overwrite after race start.
> Test the lock. Run a prediction for a past race using only its practice data, then
> score it.

**Check:** Re-running after the "race start" refuses to overwrite.

### Phase 10: Pipeline
> Build pipeline.py: publish all JSON for a race, plus the 3 what-if presets, with the
> same output every run. Add --demo.

**Check:** Publishing a race twice produces identical files.

### Phase 11: API
> Build api.py with every endpoint in CLAUDE.md section 9, serving published JSON first,
> with friendly errors. Add TestClient tests for all of them. Wire run.py.

**Check:** Every endpoint works in `http://localhost:8000/docs`.

## Part C: the experience

### Phase 12: Shell, routing, Replay
> Build the web shell (top bar, tabs, home page, footer disclaimer), the hash router
> with deep links, and the Replay tab (tower, engineer panel, scrubber, play speeds,
> keyboard controls). Vanilla JS ES modules.

### Phase 13: Charts
> Write charts.js: stint chart with cursor and SC shading, degradation curves over the
> scatter, lap-time actual vs model, and the what-if gap chart. Hover tooltips on all,
> compound letters as well as colours.

**Check:** Nothing overlaps at 1366×768 or at 390 px wide.

### Phase 14: Planner and What-If UI
> Build the Planner (ranked plans, pit windows, plan builder) and the What-If tab
> (driver → decision → change, presets, Monte Carlo toggle, order diff, gap chart).

### Phase 15: Verdicts, Predictions, Accuracy, Model
> Build those four tabs, with the prediction hash shown and the "Where we got it wrong"
> section front and center.

### Phase 16: Beginner/Expert, glossary, share cards
> Add the Beginner/Expert toggle across the app, glossary tooltips, and cards.js PNG
> export for verdicts, what-ifs and predictions in both sizes.

**Check:** Share a card with a friend who doesn't watch F1. Do they understand it?

### Phase 17: Hit the quality bar
> Measure everything in the CLAUDE.md quality bar (load time, interaction time, what-if
> time, mobile, keyboard, contrast, Lighthouse, coverage) and fix each failure. Show
> me a before/after table.

## Part D: launch

### Phase 18: Portfolio and launch
> Write the README (screenshots, GIF, how the model works with formulas, the accuracy
> record, limitations, how to run it) and an in-app About page. Then help me deploy
> (Render or Railway), set up a scheduled pipeline run after each race, and write a
> launch post for r/F1Technical.

**Check:** A stranger can open the link and understand Lap Zero in 30 seconds.

---

### After launch
- Accounts and a premium tier (Monte Carlo what-ifs, full season verdicts, card styles).
- Weekly "Strategy Report" post with the best and worst calls plus your prediction scores.
- Weather/rain strategy, qualifying pace, and 2026 energy-deployment effects.

### Tips
- Hit the Pro usage limit? Commit, and continue after it resets.
- When something breaks, paste the full error and ask for the cause before the fix.
- After each phase, ask: "Quiz me on this like an interviewer would."
