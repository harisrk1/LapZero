// Model: the fitted tyre model, shown against the data it came from.

import { COMPOUND, LETTER, lineChart, scBands } from "../charts.js";
import { esc, gloss } from "../glossary.js";
import { go } from "../router.js";

const pm = (v, se, d = 3) => (v == null ? "–" : `${v.toFixed(d)}${se != null ? ` <span class="faint">±${se.toFixed(d)}</span>` : ' <span class="faint">(typical)</span>'}`);

export async function render(main, { year, round, params, race }) {
  const m = race.model;
  const T = race.meta.total_laps;
  const fuel = m.fuel_effect;
  let driver = race._info[(params.driver || "").toUpperCase()] ? params.driver.toUpperCase() : race.drivers[0].code;
  const neutral = new Set(Object.entries(race.track_status).filter(([, s]) => ["SC", "VSC", "RED"].includes(s)).map(([l]) => +l));
  const comps = Object.entries(m.compounds);
  const delta = (c, a) => c.offset + c.b * a + c.q * a * a;
  const predict = (d, comp, age, lap) => (m.driver_offset[d] ?? 0) + delta(m.compounds[comp], age) + fuel * (T - lap);

  // Clean laps (same rules as model.py) -> tyre-only time: lap minus fuel minus driver pace.
  const scatter = [];
  for (const [d, rows] of Object.entries(race._byDriver)) {
    const ok = rows.filter((r) => r.lap > 1 && !r.pitIn && !r.pitOut && !neutral.has(r.lap) && Number.isFinite(r.time) && m.compounds[r.compound]);
    const med = ok.map((r) => r.time).sort((a, b) => a - b)[Math.floor(ok.length / 2)];
    for (const r of ok) if (r.time <= 1.07 * med && m.driver_offset[d] != null)
      scatter.push([r.age, r.time - fuel * (T - r.lap) - m.driver_offset[d], { color: COMPOUND[r.compound], c: r.compound, d, lap: r.lap }]);
  }

  main.innerHTML = `
  <div class="grid two">
    <section class="panel"><header><h2>Tyre ${gloss("degradation")}</h2><span class="note">dots: real clean laps · lines: fitted model</span></header>
      <div id="deg"></div>
      <p class="note">Each dot is one lap with fuel and driver pace removed, so only the tyre is left. Reference compound: ${esc(m.reference)}.</p></section>
    <section class="panel"><header><h2>Lap time: actual vs model</h2>
      <label class="row"><span class="sr">Driver</span><select id="drv">${race.drivers.map((d) => `<option value="${d.code}" ${d.code === driver ? "selected" : ""}>${d.code} · ${esc(d.team)}</option>`).join("")}</select></label></header>
      <div id="lt"></div><p class="note">Shaded laps: safety car (not modelled as racing laps).</p></section>
  </div>
  <div class="grid two" style="margin-top:10px">
    <section class="panel"><h2>Fitted numbers</h2><div class="scroll-x"><table>
      <thead><tr><th>Compound</th><th class="r">Offset (s)</th><th class="r">b (s/lap)</th><th class="r">q (s/lap²)</th><th class="r">Laps</th><th class="r">Max stint</th></tr></thead>
      <tbody>${comps.map(([c, f]) => `<tr><td><span class="tyre c-${c}">${LETTER[c]}</span> ${c.toLowerCase()}</td>
        <td class="r num">${pm(f.offset, f.offset_fitted ? f.se_offset : null)}</td><td class="r num">${pm(f.b, f.se_b, 4)}</td>
        <td class="r num">${pm(f.q, f.se_q, 5)}</td><td class="r num">${f.laps}</td><td class="r num">${f.max_stint}</td></tr>`).join("")}</tbody></table></div>
      <div class="kv">
        <div><span class="label">${gloss("Pit loss")}</span><b>${m.pit_loss.toFixed(1)}s</b><span class="note">${m.pit_loss_stops} green stops</span></div>
        <div><span class="label">Fuel effect</span><b>${fuel}s/lap</b><span class="note">fixed</span></div>
        <div><span class="label">${gloss("RMSE")}</span><b>${m.rmse.toFixed(3)}s</b><span class="note">${m.laps_used} laps</span></div>
        <div><span class="label">Overtake needs</span><b>${race.overtake_delta.value.toFixed(2)}s</b><span class="note">${race.overtake_delta.passes_seen} passes</span></div>
      </div>
      ${m.notes.length ? `<ul class="note">${m.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
    </section>
    <section class="panel"><h2>Driver pace</h2><p class="note">Fuel-free pace on the reference tyre, relative to the fastest driver.</p>
      <div id="pace"></div></section>
  </div>`;

  const $ = (s) => main.querySelector(s);
  const maxAge = Math.max(...comps.map(([, f]) => f.max_stint));
  function drawDeg() {
    lineChart($("#deg"), {
      height: 260, xLabel: "tyre age (laps)", yLabel: "s added by the tyre",
      series: [
        { name: "laps", dots: true, color: "#888", points: scatter, opacity: 0.45 },
        ...comps.map(([c, f]) => ({ name: `${c.toLowerCase()} (${LETTER[c]})`, color: COMPOUND[c], width: 2.2, dash: f.fitted ? "" : "5 4",
          points: Array.from({ length: f.max_stint }, (_, i) => [i + 1, delta(f, i + 1)]) })),
      ],
      xDomain: [1, maxAge],
      tipFmt: (s, p) => `<span style="color:${s.color}">●</span> ${s.name}: <b class="num">${p[1] >= 0 ? "+" : ""}${p[1].toFixed(2)}s</b>`,
      tipX: (v) => `Tyre age ${Math.round(v)}`,
    });
  }
  function drawLapTimes() {
    const rows = race._byDriver[driver] || [];
    const actual = rows.filter((r) => r.lap > 1).map((r) => [r.lap, r.time]);
    const model = rows.filter((r) => r.lap > 1 && m.compounds[r.compound]).map((r) => [r.lap, predict(driver, r.compound, r.age, r.lap)]);
    const clean = actual.filter(([l, t]) => !neutral.has(l) && t < 1.1 * Math.min(...actual.map((a) => a[1])));
    const ys = clean.map((p) => p[1]).concat(model.map((p) => p[1]));
    lineChart($("#lt"), {
      height: 260, xLabel: "lap", yLabel: "lap time (s)", bands: scBands(race.track_status),
      yDomain: [Math.min(...ys) - 0.5, Math.max(...ys) + 1.5],
      series: [{ name: "actual", color: race._info[driver].color, points: actual, width: 1.4 },
               { name: "model", color: "#e8edf2", points: model, dash: "4 3", width: 1.6 }],
    });
  }
  function drawPace() {
    const entries = Object.entries(m.driver_offset).sort((a, b) => a[1] - b[1]);
    const best = entries[0]?.[1] ?? 0;
    $("#pace").innerHTML = `<table><tbody>${entries.map(([d, v]) => `<tr><td class="num">${d}</td><td style="width:70%"><div class="probbar"><i style="width:${Math.min(100, ((v - best) / 2) * 100)}%;background:${race._info[d]?.color || "#5aa9ff"}"></i></div></td><td class="r num">+${(v - best).toFixed(2)}s</td></tr>`).join("")}</tbody></table>`;
  }
  $("#drv").addEventListener("change", (e) => { driver = e.target.value; go("model", year, round, { driver }, true); drawLapTimes(); });
  const draw = () => { drawDeg(); drawLapTimes(); };
  draw(); drawPace();
  window.addEventListener("lapzero:resize", draw);
  return () => window.removeEventListener("lapzero:resize", draw);
}
