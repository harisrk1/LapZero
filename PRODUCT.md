# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- **Primary (for the front page): recruiters and hiring managers** evaluating a first-semester
  computer engineering student's portfolio. They have a minute or two, often on a laptop, and are
  deciding whether this person builds serious, finished, well-engineered things. Their job: judge
  depth and polish quickly, then click into the app or the GitHub repo.
- **Inside the app:** racing fans (Beginner mode, plain-English explanations and glossary
  tooltips) and data-minded people (Expert mode, terse numbers), replaying races and testing
  strategy what-ifs.

## Product Purpose
Lap Zero is a race strategy app that tells you what the right call was, proves it, and lets you
rewrite the race. It replays a race lap by lap with a race engineer making pit calls, grades every
real strategy decision (Verdicts), re-runs the race with one decision changed (What-If Machine),
locks pre-race predictions with a SHA-256 hash, and publishes its own accuracy with the misses
first. Success for the portfolio: a recruiter leaves convinced of modelling, simulation,
engineering and design ability, and that every claim is backed by evidence.

## Positioning
Most race apps show data; Lap Zero makes judgements and is open about how accurate they are. The
model is verified against a known ground truth (a simulated season generated from known tyre and
fuel parameters), so its accuracy is proven rather than asserted.

## Operating Context
Opened from a LinkedIn post, a CV link or the GitHub README, typically on a laptop; also on
phones. The app itself is a dense pit-wall dashboard (timing tower, engineer calls, stint charts).
Hosted as a FastAPI app (Render free plan; cold starts possible). The demo season works fully
offline.

## Capabilities and Constraints
- Tabs: Home, Replay, Planner, What-If, Verdicts, Predictions, Accuracy, Model, About.
- Vanilla JavaScript ES modules, no build step, no framework. Charts are hand-written SVG; share
  cards use Canvas. **Three.js is approved (Dec 2026) for 3D scenes only.**
- Data: fictional demo season only (three races, fictional drivers and teams). Real races need an
  F1TV login and are not set up.
- Quality bar: published race renders < 2 s, interactions < 100 ms, works from 360 px to 4K,
  keyboard accessible, WCAG AA contrast, Lighthouse ≥ 90, zero console errors.

## Brand Commitments
- Name **Lap Zero**, wordmark `LAP ZERO`, existing red accent and dark pit-wall look in the app.
- Never use "F1", "Formula 1", the F1 logo, team logos or official fonts in Lap Zero's name, logo
  or marketing. Driver codes and team names from the data are fine.
- Footer disclaimer on every page (exact text in CLAUDE.md).
- Verdicts are always model estimates, never facts about a team's competence.

## Evidence on Hand
Real, measured numbers (demo season): finishing-order rank correlation 0.975–0.984; simulator 1.5 ms
per race (40× faster after profiling); 109 tests, 88% coverage; Lighthouse 98–100; lap-time RMSE
0.36 s on unseen laps; 45% of first stops inside the pit window (published honestly). Screenshots,
GIF and share cards in `docs/`. Code: https://github.com/harisrk1/LapZero. No testimonials, users,
press or real-race results exist: never imply them.

## Product Principles
1. Judgements, not just data: every screen should answer "was that the right call?"
2. Prove it: every claim links to evidence; misses are shown first.
3. Explainable: every number traces to a calculation; Beginner and Expert wording for everything.
4. Honest about scope: it's a simulated season and a portfolio project, said plainly.

## Accessibility & Inclusion
WCAG AA contrast, full keyboard use, visible focus, reduced-motion support, works at 360 px.
