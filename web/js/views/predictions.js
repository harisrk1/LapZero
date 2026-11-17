// Predictions: the locked pre-race prediction, its hash, and its score.

import { get } from "../api.js";
import { LETTER, planBar, planStints } from "../charts.js";
import { esc, gloss } from "../glossary.js";
import { errorBox } from "../app.js";

export async function render(main, { year, round }) {
  let rec;
  try { rec = await get("/api/prediction", { year, round }); }
  catch (e) { main.innerHTML = errorBox(e.message) + '<p class="note">Predictions are locked before each race starts. Check back before the next one.</p>'; return; }
  const p = rec.prediction;
  const T = p.total_laps;
  const sc = rec.score;
  const locked = !p.backtest;
  main.innerHTML = `
  <div class="grid two">
    <section class="panel"><header><h2>${esc(p.event)}: pre-race prediction</h2>
        <span class="chip ${locked ? "good" : "warn"}">${locked ? "LOCKED before the race" : "BACKTEST (made after the race, from practice only)"}</span></header>
      <p class="big">Best plan: ${p.best.label} <span class="dim num" style="font-size:15px">stops ${p.best.stops.join(", ") || "none"}</span></p>
      ${planBar(planStints(p.best, T), T)}
      <h2 class="label" style="margin:14px 0 6px">How often each plan won (${p.monte_carlo_runs} ${gloss("Monte Carlo")} runs)</h2>
      <table><tbody>${p.probabilities.map((t) => `<tr><td class="num" style="width:80px"><b>${t.label}</b></td><td style="width:55%"><div class="probbar"><i style="width:${t.probability * 100}%"></i></div></td><td class="r num" style="width:60px">${(t.probability * 100).toFixed(0)}%</td><td class="faint num">~L${t.typical_stops.join(", L")}</td></tr>`).join("")}</tbody></table>
      <p class="note">Includes a ${Math.round(p.sc_probability * 100)}% chance of a ${gloss("safety car")}. Wear from practice long runs (${Object.entries(p.inputs.long_runs).map(([c, v]) => `${LETTER[c]} ${v.b.toFixed(3)}s/lap from ${v.laps} laps`).join(", ")}), other values from ${esc(p.inputs.prior)}.</p>
    </section>
    <section class="panel"><h2>Proof it wasn't changed</h2>
      <p>SHA-256 fingerprint of the prediction:</p>
      <p class="hash" id="hash">${rec.sha256}</p>
      <div class="row"><button class="btn" id="copy" type="button">Copy hash</button>
        <span class="chip ${rec.verified ? "good" : "bad"}">${rec.verified ? "✓ content matches the hash" : "✗ content does NOT match the hash"}</span></div>
      <p class="note">Created ${esc(p.created_utc)} · race start ${esc(p.race_start_utc || "unknown")}. Change a single character of the prediction and this fingerprint changes completely. The file is committed to git before the race, so its history proves when it existed.</p>
      ${sc ? `<h2 class="label" style="margin-top:14px">Score after the race</h2>
        <div class="kv"><div><span class="label">Stop count right</span><b>${Math.round(sc.stop_count_accuracy * 100)}%</b></div>
        <div><span class="label">First stop off by</span><b>${sc.mean_pit_lap_error} laps</b></div></div>` : '<p class="note">Not scored yet: the race hasn\'t been run.</p>'}
      <button class="btn" id="share" type="button" style="margin-top:10px">Share card</button>
    </section>
  </div>
  <section class="panel" style="margin-top:10px"><h2>Predicted strategy by team</h2><div class="scroll-x"><table>
    <thead><tr><th>Team</th><th>Plan</th><th>Stops</th><th>First ${gloss("pit window")}</th><th class="r">Wear vs field</th>${sc ? "<th>What they did</th><th class=r>First stop error</th>" : ""}</tr></thead>
    <tbody>${Object.entries(p.teams).map(([team, t]) => {
      const s = sc?.teams?.[team];
      return `<tr><td>${esc(team)}</td><td class="num"><b>${t.label}</b></td><td class="num">${t.stops.join(", ") || "–"}</td>
        <td class="num">${t.first_window ? `L${t.first_window[0]}–${t.first_window[1]}` : "–"}</td><td class="r num">×${t.wear_vs_field.toFixed(2)}</td>
        ${sc ? `<td class="num">${s ? s.drivers.map((d) => `${d.driver}: ${d.real.join(",") || "–"} ${d.stop_count_ok ? "✓" : "✗"}`).join(" · ") : "–"}</td><td class="r num">${s?.mean_pit_lap_error ?? "–"}</td>` : ""}</tr>`;
    }).join("")}</tbody></table></div></section>`;
  main.querySelector("#copy").addEventListener("click", async (e) => {
    try { await navigator.clipboard.writeText(rec.sha256); e.target.textContent = "Copied"; }
    catch { const r = document.createRange(); r.selectNodeContents(main.querySelector("#hash")); getSelection().removeAllRanges(); getSelection().addRange(r); }
  });
  main.querySelector("#share").addEventListener("click", async () => {
    const { shareCard } = await import("../cards.js");
    shareCard({ kind: locked ? "LOCKED PREDICTION" : "BACKTEST PREDICTION", title: p.event,
      headline: `Predicted: ${p.best.label}, stopping on lap ${p.best.stops.join(" and ")}. It won ${Math.round((p.probabilities[0]?.probability || 0) * 100)}% of ${p.monte_carlo_runs} simulations.`,
      stats: sc ? [["Stop count right", `${Math.round(sc.stop_count_accuracy * 100)}%`], ["First stop off by", `${sc.mean_pit_lap_error} laps`]] : [["Plans tested", String(p.monte_carlo_runs)]],
      footer: `SHA-256 ${rec.sha256.slice(0, 24)}…` });
  });
}
