// About: what Lap Zero is, how it works, how accurate it is, and the small print.

import { get } from "../api.js";
import { gloss } from "../glossary.js";
import { state } from "../state.js";

export async function render(main) {
  let acc = null;
  try { acc = await get("/api/accuracy", { year: state.year }); } catch { /* optional */ }
  main.innerHTML = `
  <section class="home-hero"><h1>About Lap Zero</h1>
    <p>Most race apps <em>show</em> data. Lap Zero makes <em>judgements</em> (what the right call was, what a different call would have done, what will happen next) and is open about how often it's right.</p></section>
  <div class="grid two" style="margin-top:12px">
    <section class="panel"><h2>How it works</h2>
      <ol style="padding-left:18px;margin:0">
        <li><b>Tyre model.</b> Every clean racing lap is fitted at once with least squares: <span class="num">lap = driver pace + tyre offset + b·age + q·age² + 0.06·fuel laps left</span>. Outliers are dropped and the fit is repeated; each number gets an uncertainty.</li>
        <li><b>Strategy engine.</b> Each stint's cost has a closed form, so every 1-, 2- and 3-stop plan can be scored in milliseconds, with a ${gloss("pit window")} for each stop.</li>
        <li><b>Race simulator.</b> All cars, lap by lap, with traffic (you need a real pace advantage to pass), ${gloss("pit loss")} and ${gloss("safety car")} bunching. Replaying the real strategies reproduces the real finishing order with ~0.98 rank correlation on the demo season.</li>
        <li><b>Verdicts and what-ifs</b> re-run the race from the moment of a decision with everyone else's real decisions fixed, and compare with a replay of what actually happened.</li>
        <li><b>Predictions</b> come from practice long runs plus ${gloss("Monte Carlo")}, and are locked with a SHA-256 fingerprint before the race starts.</li>
      </ol></section>
    <section class="panel"><h2>How accurate is it?</h2>
      <p>${acc ? gloss(acc.summary) : "Not scored yet."}</p>
      <p><a class="btn" href="#/accuracy/${state.year}">The full record, misses first</a></p>
      <h2 style="margin-top:16px">Limitations</h2>
      <ul style="padding-left:18px;margin:0">
        <li>Public timing data only: no team radio, damage reports or real fuel loads.</li>
        <li>Wet races and red flags are shown but not modelled for strategy.</li>
        <li>The simulator simplifies traffic: one pace threshold per race for passing.</li>
        <li>Since FastF1 3.9, full timing (tyre compounds, practice) needs an F1TV account; the demo season works fully offline.</li>
      </ul></section>
  </div>
  <section class="panel" style="margin-top:10px"><h2>Data and small print</h2>
    <p>Timing data is loaded with the open-source <a href="https://docs.fastf1.dev/" rel="noopener">FastF1</a> library. Engineer radio is template text filled with the model's numbers (no AI service). Verdicts are model estimates, never a judgement of any team's competence.</p>
    <p class="note">Lap Zero is unofficial and not associated in any way with the Formula 1 companies. F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP, GRAND PRIX and related marks are trade marks of Formula One Licensing B.V.</p></section>`;
}
