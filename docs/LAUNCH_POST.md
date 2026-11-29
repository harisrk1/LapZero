# Portfolio post (LinkedIn, or r/learnprogramming / r/Python "show your project")

Before posting:
- Replace `<your-username>` with your GitHub username, and add the live link if you deploy it.
- On Reddit, check the subreddit's rules for project posts first.
- Brand rule from CLAUDE.md: Lap Zero's marketing never uses "F1" or "Formula 1".
  The post says "race strategy" and "motorsport"; the only mention is the FastF1 library credit.

---

**I built Lap Zero: a race strategy engine that grades pit-stop decisions, re-runs races with one call changed, and publishes its own error rate.**

As a first-semester computer engineering student, I wanted a project where I had to *prove* the
model works, not just show charts. So Lap Zero runs on a simulated three-race season with a
**known ground truth**: every lap was generated from known tyre and fuel parameters, which lets me
check that the model recovers them.

What it does:
- **Tyre model:** one joint least-squares fit over every clean lap
  (`driver pace + compound offset + b·age + q·age²`, fuel-corrected), with a robust refit and
  standard errors. It recovers the true pit loss to within 0.6 s and wear curves to within 0.35 s.
- **Strategy optimizer:** closed-form stint costs (sums of a and a²) score every 1- and 2-stop
  plan exactly in ~70 ms.
- **Race simulator:** all cars lap by lap, with traffic, overtaking thresholds learned from real
  passes, safety car bunching and Monte Carlo mode. It reproduces finishing orders with 0.98 rank
  correlation, and I sped it up 40× (64 ms to 1.5 ms per race) by profiling.
- **Verdicts and what-ifs:** every pit decision is graded by re-running the race from that lap
  with everyone else's decisions fixed.
- **Locked predictions:** made from practice data, then fingerprinted with SHA-256 so they can't be
  edited after the start.
- **Honest accuracy page:** it leads with "where we got it wrong".

Engineering: Python, numpy, FastAPI, 103 tests (88% coverage), byte-identical publishing runs,
and a vanilla-JavaScript dashboard with hand-written SVG charts. Lighthouse scores 98–100.

Bugs I learned the most from: censored data (mid-race tyre stints are still running),
polynomial extrapolation blowing up, and Python's `hash()` silently breaking reproducibility.

Code: https://github.com/<your-username>/lapzero

The pipeline is built for real timing data via the FastF1 library; this version runs fully offline
on the simulated season.
