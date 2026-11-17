# What's left for you

Everything Claude could do alone is done (Phases 0–18, 103 tests, all checks run).
These steps need your accounts, your judgement or your voice.

## 1. Save the code to GitHub (do this first)
1. Create an empty repo named `lapzero` on GitHub (no README, no .gitignore).
2. Tell Claude the repo name (e.g. `yourname/lapzero`) and it will push, or run:
   ```bash
   git remote add origin https://github.com/YOURNAME/lapzero.git
   ```
   ```bash
   git push -u origin main
   ```

## 2. Decide on real data
FastF1 3.9+ needs an F1 account with F1TV for full timing (tyre compounds, safety car
status, practice). Options:
- **F1TV login:** set `F1_USERNAME` / `F1_PASSWORD` locally, then run
  `python -m lapzero.pipeline --year 2026 --round N` for the races you want.
- **Stay on the demo** for now (everything works offline).
- **Ask Claude to add a free second source** (changes the "FastF1 only" decision in CLAUDE.md).

With real data, also run the checks that need it:
- Phase 1: print 10 normalised laps of a real 2026 race (`python -m lapzero.data --year 2026 --round N`).
- Phase 2: pit loss on a real race should be 18–28 s (`python -m lapzero.model --year 2026 --round N`).
- Phase 5: simulator order correlation on three real races (`python -m lapzero.sim --year 2026 --round N`), aim for > 0.8.
- Phase 8: compare the verdicts with what commentators said, and explain any disagreement.

## 3. Phase 16 check
Show a share card (Verdicts or What-If tab, then "Share card") to a friend who doesn't
watch racing. Do they understand it? Note what confused them.

## 4. Deploy (Render, free)
1. render.com, then sign in with GitHub, then **New → Blueprint**, then pick the `lapzero` repo.
2. It reads `render.yaml`; click **Apply**. You get a URL like `lapzero.onrender.com`.
3. (Railway alternative: New Project → Deploy from GitHub; the `Procfile` is picked up.)

## 5. Turn on automation (only after step 2, with an F1TV login)
GitHub repo → Settings → Secrets and variables → Actions → add `F1_USERNAME` and
`F1_PASSWORD`. The workflows then publish each race on Monday and lock predictions on
Saturday evening. The prediction workflow uses the race start time from FastF1's schedule.

## 6. Make it yours
- Add your name and links to the README (top) and the About page (`web/js/views/about.js`).
- Read `LEARNING.md` start to finish, and for each phase ask Claude: "Quiz me on this
  like an interviewer would."

## 7. Launch
Edit `docs/LAUNCH_POST.md` (fill the [brackets] with live numbers and your URLs), check
r/F1Technical's self-promotion rules, then post from your account.
