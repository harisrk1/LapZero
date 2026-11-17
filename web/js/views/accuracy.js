// Accuracy Record: one-sentence answer, the misses first, then the detail.

import { get } from "../api.js";
import { esc, gloss } from "../glossary.js";
import { href } from "../router.js";

const pct = (x) => (x == null ? "–" : `${Math.round(x * 100)}%`);

export async function render(main, { year }) {
  const a = await get("/api/accuracy", { year });
  main.innerHTML = `
  <section class="home-hero"><h1 style="font-size:clamp(20px,3vw,28px)">${gloss(a.summary)}</h1>
    <p>We publish every number, including the bad ones. Honest misses are worth more than a perfect-looking score.</p></section>
  <section class="panel wrong" style="margin-top:10px"><h2>Where we got it wrong</h2>
    <ol style="margin:0;padding-left:20px">${a.wrong.map((w) => `<li style="margin:8px 0"><b>${esc(w.what)}</b> <span class="dim">(${esc(w.race)})</span><br><span class="dim">Likely reason: ${esc(w.why)}.</span></li>`).join("")}</ol></section>
  <div class="grid three" style="margin-top:10px">
    <section class="panel"><h2>Lap times</h2><p class="big num">${a.lap_rmse?.toFixed(2) ?? "–"}s</p><p class="dim">${gloss("RMSE")} on laps the model never saw (fit on the first 60% of each race, tested on the rest).</p></section>
    <section class="panel"><h2>${gloss("Pit window")}</h2><p class="big num">${pct(a.pit_window_hit_rate)}</p><p class="dim">of real green-flag first stops fell inside our window.</p></section>
    <section class="panel"><h2>Simulator</h2><p class="big num">${a.order_correlation?.toFixed(2) ?? "–"}</p><p class="dim">rank correlation with the real finishing order (1 = identical), mean final-time error ${a.time_mae?.toFixed(1) ?? "–"}s.</p></section>
  </div>
  <section class="panel" style="margin-top:10px"><h2>Race by race</h2><div class="scroll-x"><table>
    <thead><tr><th>Race</th><th class="r">Lap RMSE</th><th class="r">Window hits</th><th>Window source</th><th class="r">Order corr.</th><th class="r">Time MAE</th><th>Pre-race prediction</th></tr></thead>
    <tbody>${a.by_race.map((r) => `<tr><td><a href="${href("verdicts", year, r.round)}">${esc(r.event)}</a></td>
      <td class="r num">${r.lap_time.rmse?.toFixed(3) ?? "–"}s</td><td class="r num">${pct(r.pit_window.hit_rate)} <span class="faint">of ${r.pit_window.stops}</span></td>
      <td class="dim">${esc(r.pit_window.source)}</td><td class="r num">${r.simulator.order_correlation.toFixed(3)}</td><td class="r num">${r.simulator.time_mae.toFixed(1)}s</td>
      <td>${r.predictions ? `${r.predictions.kind === "locked" ? "locked" : "backtest"}: stop count ${pct(r.predictions.stop_count_accuracy)}, first stop ±${r.predictions.mean_pit_lap_error} laps` : '<span class="faint">none</span>'}</td></tr>`).join("")}</tbody></table></div></section>
  ${a.by_race.map((r) => `<details class="panel" style="margin-top:10px"><summary>${esc(r.event)}: every first stop vs our window</summary><div class="scroll-x"><table>
    <thead><tr><th>Car</th><th class="r">Stopped</th><th class="r">Window</th><th class="r">Off by</th></tr></thead>
    <tbody>${r.pit_window_detail.map((d) => `<tr><td class="num">${d.driver}</td><td class="r num">L${d.stop}</td><td class="r num">L${d.window[0]}–${d.window[1]}</td><td class="r num" style="color:${d.hit ? "var(--green)" : "var(--accent)"}">${d.hit ? "inside" : d.laps_off + " laps"}</td></tr>`).join("")}</tbody></table></div></details>`).join("")}`;
}
