// Home: what Lap Zero is, the latest race card, the next locked prediction.

import { get } from "../api.js";
import { esc, gloss } from "../glossary.js";
import { href } from "../router.js";
import { say } from "../state.js";

export async function render(main, { year }) {
  const [home, acc] = await Promise.all([get("/api/home", { year }), get("/api/accuracy", { year }).catch(() => null)]);
  const L = home.latest;
  const wv = L?.worst_verdict, bv = L?.best_verdict, wi = L?.top_whatif, ps = L?.prediction_score;
  main.innerHTML = `
  <section class="home-hero">
    <h1>Lap Zero tells you what the right call was, proves it, and lets you rewrite the race.</h1>
    <p>Replay any race with a live engineer making pit calls, see every team's strategy graded, change one decision and re-run the race, and check our locked pre-race predictions. We publish our own hit rate, misses included.</p>
  </section>
  ${year === 0 ? '<p class="note">You are viewing the <b>demo season</b>: three fictional races generated offline. Drivers and teams are made up.</p>' : ""}
  <div class="grid three" style="margin-top:12px">
    <section class="panel"><h2>Latest race</h2>
      ${L ? `<p class="big">${esc(L.race.event)}</p>
        <p><a class="btn primary" href="${href("replay", year, L.race.round)}">Replay it</a>
           <a class="btn" href="${href("verdicts", year, L.race.round)}">Verdicts</a></p>` : '<p class="note">No race published yet.</p>'}
    </section>
    <section class="panel"><h2>Headline verdict</h2>
      ${wv ? `<p><span class="grade g-${wv.grade}">${wv.grade}</span> <b>${esc(wv.driver)}</b> · ${esc(wv.decision)}</p>
        <p>${gloss(say(wv.radio))}</p><p class="note">${esc(wv.note)}</p>` : '<p class="note">No verdicts yet.</p>'}
      ${bv ? `<p class="dim">Best call: <b>${esc(bv.driver)}</b> L${bv.lap} (${bv.grade}, ${bv.tags.join(", ")})</p>` : ""}
    </section>
    <section class="panel"><h2>Biggest what-if</h2>
      ${wi ? `<p>${gloss(say(wi.summary))}</p><p><a class="btn" href="${href("whatif", year, L.race.round, { driver: wi.driver, change: wi.change })}">Run it yourself</a></p>` : '<p class="note">No what-ifs yet.</p>'}
    </section>
    <section class="panel"><h2>Prediction score</h2>
      ${ps ? `<p class="big num">${Math.round(ps.stop_count_accuracy * 100)}%</p><p>of drivers' stop counts predicted correctly${ps.kind === "backtest" ? " (backtest from practice data)" : " (locked before the race)"}; first stops off by ${ps.mean_pit_lap_error} laps on average.</p>` : '<p class="note">No prediction scored yet.</p>'}
    </section>
    <section class="panel"><h2>How accurate are we?</h2>
      ${acc ? `<p>${gloss(acc.summary)}</p><p><a class="btn" href="#/accuracy/${year}">See the misses</a></p>` : '<p class="note">Not scored yet.</p>'}
    </section>
    <section class="panel"><h2>Next race</h2>
      ${home.next ? `<p class="big">${esc(home.next.race.event)}</p>${home.next.prediction ? `<p>Predicted: <b>${esc(home.next.prediction.prediction.best.label)}</b>. Locked with hash <span class="hash">${home.next.prediction.sha256.slice(0, 16)}…</span></p>` : '<p class="note">No prediction locked yet.</p>'}` : '<p class="note">Season complete.</p>'}
    </section>
  </div>`;
}
