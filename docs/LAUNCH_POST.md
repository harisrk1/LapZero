# Launch post draft (r/F1Technical)

Before posting:
- Read the subreddit's current rules on self-promotion; some subs want this in a weekly thread.
- Replace every **[bracket]** with the live numbers from your Accuracy page once real races are published.
- Post from your own account and stay around to answer questions for the first few hours.

---

**Title:** I built a strategy model that grades every pit call, lets you re-run races with one decision changed, and publishes its own misses

**Body:**

Hi all. I'm a first-year computer engineering student, and I've spent the last few months building **Lap Zero**, an open-source strategy tool built on public timing data (via the FastF1 library).

What it does:

- **Replay** a race lap by lap with an "engineer" making BOX / STAY OUT calls, using only the information available at that lap.
- **Verdicts:** every real pit stop (and every driver who stayed out under a safety car) gets a grade: what the model would have called at the time, and how much the best alternative would have gained once the race is re-simulated with everyone else's real decisions.
- **What-If Machine:** change one decision ("pit on lap 18 instead of 24", "take the SC stop") and re-run the whole field, traffic included.
- **Pre-race predictions** from practice long runs, locked with a SHA-256 hash before lights out (the files are in the git history).
- **Accuracy record:** [lap-time RMSE on unseen laps], [% of first stops inside the predicted window], [simulator rank correlation], plus a "where we got it wrong" list at the top.

How the model works, briefly:
- A joint least-squares tyre model, `driver + compound offset + b·age + q·age²`, on fuel-corrected clean laps, with a robust refit and standard errors.
- Closed-form stint costs (sums of a and a²), so every 1- and 2-stop plan is scored exactly in ~70 ms.
- A multi-car simulator where passing needs a per-race pace threshold estimated from real passes, plus safety car bunching and Monte Carlo mode.

Things I'd love feedback on:
1. Is a single per-race overtaking threshold too crude? What would you use instead?
2. How would you judge an SC decision when the SC timing itself was luck?
3. The obvious thing it gets wrong that I haven't spotted yet.

Link: **[your deployed URL]** · Code: **[your GitHub repo URL]**

It's unofficial, uses only public timing data, and every verdict is a model estimate, not a judgement of any team.
