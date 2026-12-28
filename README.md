# LAP ZERO

**The race strategy app that tells you what the right call was, proves it, and lets you rewrite the race.**

![Replay: the engineer calls BOX as the safety car comes out](docs/replay.gif)

Lap Zero loads public timing data with [FastF1](https://docs.fastf1.dev/), models tyres, fuel, pit loss and on-track battles, and then:

1. **Replays** any race lap by lap with a live race engineer making pit calls (BOX / STAY OUT / BOX IN k), using only what was known at each lap.
2. **Grades** every team's real strategy decisions (**Verdicts**): what the engine would have said at the time, how much the best alternative would have gained, a grade, tags and a confidence level.
3. **Rewrites the race** (**What-If Machine**): change one decision, re-run every car from that lap, and see the new finishing order.
4. **Predicts** each race's strategy before it starts, **locked** with a timestamp and SHA-256 fingerprint.
5. **Publishes its own hit rate** (**Accuracy Record**), misses first.

Most race apps *show* data. Lap Zero makes *judgements*, and is open about how accurate they are.

---

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
python run.py --demo
```

Open http://localhost:8000. `--demo` needs no internet: it opens on a three-race **demo season** with fictional drivers and teams, generated from a fixed random seed.

Real races:

```bash
python -m lapzero.pipeline --year 2026 --round 20
```

> **Data access:** since FastF1 3.9, the full timing feed (tyre compounds, track status, practice sessions) requires signing in with an F1 account that has F1TV. Set `F1_USERNAME` and `F1_PASSWORD` in your environment. Without them, real races report "data unavailable" and the demo season still works.

Tests (109, all offline):

```bash
pytest -q --cov=lapzero
```

---

## Screenshots

| | |
|---|---|
| ![Home](docs/screenshot-home.png) | ![What-If](docs/screenshot-whatif.png) |
| ![Verdicts](docs/screenshot-verdicts.png) | ![Accuracy](docs/screenshot-accuracy.png) |
| ![Predictions](docs/screenshot-predictions.png) | ![Model](docs/screenshot-model.png) |

Share cards (1080×1350 and 1200×675): [portrait](docs/card-verdict-portrait.png) · [landscape](docs/card-verdict-landscape.png)

---

## How the model works

**1. Clean laps.** Drop lap 1, in- and out-laps, safety car / VSC / red-flag laps, missing times, unknown compounds, and laps slower than 107% of the driver's median.

**2. Fuel correction.** A car with more fuel is slower:

```
corrected = lap_time − 0.06 × (total_laps − lap)
```

**3. Tyre model.** One joint least-squares fit over every clean lap of the race:

```
corrected = driver_offset[d] + compound_offset[c] + b[c]·age + q[c]·age²
```

The most-used compound is the reference (offset 0). Fit, drop residuals beyond 3×MAD, refit. Negative curvature is refitted as linear wear, negative wear is clamped to 0. Every parameter gets a standard error from `σ²(XᵀX)⁻¹`. When a compound's pace can't be separated from driver pace (too few drivers ran it and the reference), its offset is fixed at a typical value, and the model says so.

**4. Pit loss.** Median over green-flag stops of `(in-lap + out-lap) − 2 × driver's median clean lap within ±5 laps`, clamped to 15–35 s. A stop costs ×0.45 under a safety car and ×0.6 under a VSC.

**5. Closed-form stint cost.** The tyre time of a stint of length *n* on a set already *s* laps old:

```
Σ (offset + b·a + q·a²)  for a = s+1 … s+n
  = n·offset + b·(S₁(s+n) − S₁(s)) + q·(S₂(s+n) − S₂(s))
S₁(n) = n(n+1)/2      S₂(n) = n(n+1)(2n+1)/6
```

That makes every stint O(1), so the optimizer scores every 1- and 2-stop plan exactly (and 3-stop on a 2-lap grid) as numpy arrays in **~70 ms**.

**6. Race simulator.** All cars, lap by lap. A car that would pass the car ahead but has less than `OVERTAKE_DELTA` of pace advantage that lap is stuck 0.3 s behind. `OVERTAKE_DELTA` is estimated per race from real on-track passes (20th percentile of the pace advantage at which passes happened). Under a safety car the field bunches to ~0.8 s per position. **Monte Carlo** mode adds lap-time noise (sized by the model's RMSE) and makes passing probabilistic: `P(pass) = sigmoid((advantage − OVERTAKE_DELTA)/0.25)`. One race simulates in 1.5 ms.

**7. Verdicts and what-ifs** re-run the race from the lap of a decision, with every other car's real decisions fixed, and compare against a *simulated* replay of reality, so the model's own error cancels out. Verdict confidence = the share of 30 Monte Carlo runs (same random numbers on both sides) in which the verdict holds.

**8. Predictions** fit tyre wear from practice long runs (≥ 5 consecutive laps on one set, each run with its own intercept for the unknown fuel load), blend with priors (`b = (n·measured + 30·prior)/(n + 30)`), then run 500 Monte Carlo samples over parameter uncertainty and safety car chance. The result is saved with a UTC timestamp and SHA-256 hash, and **refused** after race start.

---

## Accuracy Record (demo season)

> Across 3 races, Lap Zero predicts unseen lap times to within 0.36 s (RMSE), gets 45% of real first stops inside its pit window, and reproduces finishing orders with 0.98 rank correlation.

| Race | Lap-time RMSE (unseen 40%) | Pit-window hits | Sim order correlation | Sim time error |
|---|---|---|---|---|
| Port Aurora (SC) | 0.345 s | 35% | 0.975 | 4.1 s |
| Valmora (SC) | 0.411 s | 40% | 0.984 | 3.3 s |
| Cedar Ridge | 0.335 s | 58% | 0.977 | 3.0 s |

**Where we got it wrong:** demo teams follow fixed, imperfect scripts (stopping early to cover a rival, extending stints), so many real stops fall outside the optimal window, and the app lists exactly those. A modest number with reasons beats a suspiciously perfect one. Real-race numbers will be published as races are added.

---

## Quality

Every tab renders in < 0.2 s, a what-if takes < 40 ms, 200 Monte Carlo runs take ~0.7 s, Lighthouse scores 98–100 on every page, text meets WCAG AA contrast, layouts work from 360 px, and test coverage is 88%. Details: [docs/QUALITY.md](docs/QUALITY.md).

## Architecture

```
lapzero/
  data.py      FastF1 → normalised RaceData / PracticeData (the only module touching FastF1)
  demo.py      offline demo weekends in FastF1's exact DataFrame shape (known ground truth)
  model.py     clean laps, fuel correction, joint tyre model, pit loss, closed-form stint cost
  strategy.py  optimizer + pit windows, live calls, undercut/threat, simulate(plan)
  sim.py       multi-car simulator (traffic, overtakes, SC), Monte Carlo, validation
  whatif.py    change a decision → re-run from that lap; auto-found presets
  verdicts.py  grade every real decision; season table
  predict.py   practice long runs + priors + Monte Carlo; SHA-256 locking
  accuracy.py  train/test RMSE, pit-window hits, simulator validation, "where we got it wrong"
  radio.py     template engineer radio, Beginner and Expert variants (no AI service)
  pipeline.py  publish deterministic JSON per race
  api.py       FastAPI: JSON API + static web app
web/           vanilla JS ES modules, hand-written SVG charts, Canvas share cards (no build step)
```

`LEARNING.md` explains every part, phase by phase, with interview questions.

## Limitations

- Public timing only: no team radio, damage reports, real fuel loads or tyre allocations.
- Wet races and red flags are shown, not modelled for strategy.
- Traffic uses one passing threshold per race; DRS trains and track-specific overtaking spots aren't modelled.
- Practice gives wear slopes, not absolute pace (fuel loads are secret), so predictions lean on priors.
- Real-race results depend on FastF1 data access (F1TV login since FastF1 3.9).

## Lap Zero Pro (accounts and payments)

Free: Replay, Planner, single what-ifs, every race's verdicts, the locked predictions and the full Accuracy Record. **Pro** ($4.99/month or $49/year) adds Monte Carlo what-ifs, rival what-ifs, the season verdict table and the printable Strategy Report.

- **Accounts** (`lapzero/accounts.py`): email + password in SQLite, passwords hashed with scrypt, sign-in kept in an HTTP-only cookie signed with HMAC-SHA256, failed sign-ins and new accounts rate-limited, password change (signs out other devices), "sign out everywhere", self-service account deletion, and automatic database upgrades.
- **Payments** (`lapzero/billing.py`): a Stripe customer is created before checkout (so Stripe can block a second subscription), then Stripe Checkout and the Stripe billing portal, called with Python's standard library (no SDK). Webhooks are signature-checked, replay-protected and applied once; the subscription state is always re-read from Stripe, so duplicate or out-of-order events can't grant or remove access wrongly.
- **Paywall**: enforced in the API (HTTP 402 with `code: "pro_required"`), not just hidden in the page.
- Without Stripe settings the app runs as before, with upgrades shown as "not switched on". **Private preview:** set `LAPZERO_SITE_PASSWORD` and the whole site (pages and API) sits behind one password, with `noindex` so search engines skip it; Stripe's webhook and the health check stay reachable. Remove the setting to go public. In private mode a **Note** button on every page saves review notes (page, screen size, text) to `#/notes`, which copies them as one list.

Owner commands (run on the server): `python -m lapzero.admin stats | grant-pro EMAIL | revoke-pro EMAIL | reset-password EMAIL`.

Settings (environment variables): `LAPZERO_SITE_PASSWORD`, `LAPZERO_SECRET`, `LAPZERO_DB`, `LAPZERO_PUBLIC_URL`, `LAPZERO_CONTACT_EMAIL`, `LAPZERO_OPERATOR`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_MONTHLY`, `STRIPE_PRICE_YEARLY`. Setup steps: [YOUR_TODO.md](YOUR_TODO.md).

## Deploy

`render.yaml` deploys to Render (starter plan with a 1 GB disk for the accounts database) and the `Procfile` works on Railway. GitHub Actions publish the latest race every Monday (`publish-after-race.yml`) and lock the next prediction on Saturday evening (`lock-prediction.yml`). Both need `F1_USERNAME` and `F1_PASSWORD` repository secrets.

---

*Lap Zero is unofficial and not associated in any way with the Formula 1 companies. F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP, GRAND PRIX and related marks are trade marks of Formula One Licensing B.V. Data via FastF1.*
