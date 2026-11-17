// Planner: ranked race-start plans with pit windows, the cost of the first
// stop on each lap, a plan builder, and what every driver actually did.

import { get } from "../api.js";
import { barChart, LETTER, planBar, planStints } from "../charts.js";
import { esc, gloss } from "../glossary.js";
import { href } from "../router.js";
import { errorBox } from "../app.js";

const COMPS = ["SOFT", "MEDIUM", "HARD"];

export async function render(main, { year, round, race }) {
  const st = race.strategies;
  const T = race.meta.total_laps;
  const realRows = Object.entries(st.real).sort((a, b) => a[1].model_delta - b[1].model_delta);

  main.innerHTML = `
  <div class="grid two">
    <section class="panel"><header><h2>Best plans from the start</h2><span class="note">typical driver · no traffic</span></header>
      <div class="plans">${st.plans.map((p, i) => `
        <div class="plan"><span><b>${p.label}</b><br><span class="faint">${p.n_stops} stop${p.n_stops === 1 ? "" : "s"}</span></span>
          ${planBar(planStints(p, T), T)}
          <span class="r num" style="text-align:right;${i === 0 ? "color:var(--green)" : ""}">${i === 0 ? "BEST" : "+" + p.delta.toFixed(1) + "s"}</span></div>
        <div class="note" style="margin:-2px 0 6px 78px">${p.stops.map((s, k) => `stop ${k + 1}: L${s} (${gloss("pit window")} L${p.windows[k].open}–${p.windows[k].close})`).join(" · ") || "no stop"}</div>`).join("")}
      </div>
      <p class="note">${Object.entries(st.best_by_stops).map(([n, p]) => `best ${n}-stop: ${p.label} +${p.delta.toFixed(1)}s`).join(" · ")}</p>
    </section>
    <section class="panel"><header><h2>Cost of the first stop on each lap</h2><span class="note">vs the best plan</span></header>
      <div id="curve"></div>
      <p class="note">Green: within 1 s of the best (the ${gloss("pit window")}). Amber: within 5 s.</p>
    </section>
  </div>
  <div class="grid two" style="margin-top:10px">
    <section class="panel"><h2>Build a plan</h2>
      <form id="builder" class="grid" style="gap:8px">
        <div class="row" id="stints"></div>
        <div class="row"><button class="btn" type="button" id="add">+ stint</button><button class="btn" type="button" id="rm">− stint</button>
          <label class="row">Driver <select id="drv"><option value="">typical</option>${race.drivers.map((d) => `<option>${d.code}</option>`).join("")}</select></label>
          <button class="btn primary" type="submit">Score it</button></div>
      </form>
      <div id="result" aria-live="polite" style="margin-top:10px"></div>
    </section>
    <section class="panel"><h2>What each driver did</h2><div class="scroll-x"><table>
      <thead><tr><th>Car</th><th>Plan</th><th>Stops</th><th class="r">vs best (model)</th><th></th></tr></thead>
      <tbody>${realRows.map(([d, p]) => `<tr><td class="num">${d}</td><td>${p.compounds.map((c) => `<span class="tyre c-${c}">${LETTER[c] || "?"}</span>`).join(" ")}</td>
        <td class="num">${p.stops.join(", ") || "–"}</td><td class="r num">+${p.model_delta.toFixed(1)}s</td>
        <td><a href="${href("whatif", year, round, { driver: d })}">what if…</a></td></tr>`).join("")}</tbody></table></div>
      <p class="note">Priced on the race model with every stop at full ${gloss("pit loss")}: stops under the safety car look worse here than they were. Verdicts price them properly.</p>
    </section>
  </div>`;

  const $ = (s) => main.querySelector(s);
  const drawCurve = () => barChart($("#curve"), {
    height: 230, xLabel: "lap of first stop", yLabel: "s slower than best", yMax: 15,
    bars: Object.entries(st.first_stop_curve).map(([lap, d]) => ({ x: +lap, y: d,
      color: d <= 1 ? "#2fd68a" : d <= 5 ? "#ffb224" : "#3a4552", tip: `Stop on lap ${lap}: +${d.toFixed(1)}s` })),
  });
  drawCurve();

  let stints = [{ c: "MEDIUM", end: Math.round(T * 0.42) }, { c: "HARD", end: T }];
  function drawStints() {
    $("#stints").innerHTML = stints.map((s, i) => `
      <label class="row"><span class="sr">Stint ${i + 1} tyre</span><select data-i="${i}" class="c">${COMPS.map((c) => `<option value="${c}" ${c === s.c ? "selected" : ""}>${LETTER[c]} ${c.toLowerCase()}</option>`).join("")}</select></label>
      ${i < stints.length - 1 ? `<label class="row">pit L<input data-i="${i}" class="end" type="number" min="1" max="${T - 1}" value="${s.end}" style="width:64px" aria-label="Pit lap ${i + 1}"></label>` : ""}`).join("");
  }
  drawStints();
  $("#stints").addEventListener("change", (e) => {
    const i = +e.target.dataset.i;
    if (e.target.classList.contains("c")) stints[i].c = e.target.value;
    else stints[i].end = +e.target.value;
  });
  $("#add").addEventListener("click", () => {
    if (stints.length >= 4) return;
    const prev = stints.length > 1 ? stints[stints.length - 2].end : 0;
    stints.splice(stints.length - 1, 0, { c: "SOFT", end: Math.min(T - 5, prev + Math.round((T - prev) / 2)) });
    drawStints();
  });
  $("#rm").addEventListener("click", () => { if (stints.length > 2) { stints.splice(stints.length - 2, 1); drawStints(); } });
  $("#builder").addEventListener("submit", async (e) => {
    e.preventDefault();
    const plan = stints.map((s) => LETTER[s.c]).join("-") + ":" + stints.slice(0, -1).map((s) => s.end).join(",");
    const params = { year, round, plan };
    if ($("#drv").value) params.driver = $("#drv").value;
    try {
      const r = await get("/api/simulate", params, { fresh: true });
      $("#result").innerHTML = `${planBar(planStints(r.plan, T), T)}
        <p class="big num" style="margin:8px 0 2px">${r.delta < 0.05 ? "As good as the best plan" : "+" + r.delta.toFixed(1) + "s"} <span class="dim" style="font-size:14px">vs best (${esc(r.best.label)} L${r.best.stops.join(",")})</span></p>
        ${r.warnings.map((w) => `<p class="chip warn">${esc(w)}</p>`).join(" ")}`;
    } catch (err) { $("#result").innerHTML = errorBox(err.message); }
  });
  window.addEventListener("lapzero:resize", drawCurve);
  return () => window.removeEventListener("lapzero:resize", drawCurve);
}
