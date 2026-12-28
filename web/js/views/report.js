// Strategy Report (Pro): one race on one printable page. "Save as PDF" uses the
// browser's own print dialog, so no PDF library is needed.

import { get } from "../api.js";
import { account, needsPro, paywall, refreshMe } from "../account.js";
import { esc } from "../glossary.js";
import { say } from "../state.js";
import { errorBox } from "../app.js";

const pct = (x) => (x == null ? "–" : `${Math.round(x * 100)}%`);
const num = (x, d = 2, unit = "") => (x == null ? "–" : `${(+x).toFixed(d)}${unit}`);

const GATE = ["Strategy Report", "One printable page per race: the costliest calls, every team's grade, the biggest what-ifs and how accurate the model was on the day."];

export async function render(main, { year, round }) {
  await refreshMe();
  if (!account().pro) { main.innerHTML = paywall(...GATE); return; }   // the server checks again
  let r;
  try { r = await get("/api/report", { year, round }); }
  catch (e) {
    main.innerHTML = needsPro(e)
      ? paywall(...GATE)
      : errorBox(e.message);
    return;
  }
  const m = r.meta;
  main.innerHTML = `
  <article class="report">
    <header class="report-head">
      <div><p class="label">Lap Zero Strategy Report${r.demo ? " · demo season (simulated)" : ""}</p>
        <h1>${esc(m.event)}</h1>
        <p class="dim">Round ${m.round} · ${esc(m.location || "")} · ${m.total_laps} laps</p></div>
      <button class="btn" id="print" type="button">Save as PDF</button>
    </header>
    <p class="big">${esc(r.headline)}</p>
    <p class="note">${esc(r.note)} Strategy time lost across the field: <b class="num">${num(r.total_lost_s, 1, " s")}</b>.</p>

    <div class="grid two">
      <section class="panel"><h2>Team grades</h2><table>
        <thead><tr><th>Team</th><th class="r">Decisions</th><th class="r">Time lost</th><th class="r">Grade</th></tr></thead>
        <tbody>${r.teams.map((t) => `<tr><td>${esc(t.team)}</td><td class="r num">${t.decisions}</td><td class="r num">${num(t.cost_s, 1, "s")}</td>
          <td class="r"><span class="grade g-${t.grade}" style="font-size:16px">${t.grade}</span></td></tr>`).join("")}</tbody></table></section>
      <section class="panel"><h2>Optimal strategies from the start</h2><table>
        <thead><tr><th>Plan</th><th>Stops</th><th>Pit windows</th><th class="r">vs best</th></tr></thead>
        <tbody>${r.optimal_plans.map((p, i) => `<tr><td class="num">${esc(p.label)}</td><td class="num">${(p.stops || []).join(", ") || "–"}</td>
          <td class="num">${(p.windows || []).map((w) => `L${w.open}–${w.close}`).join(", ")}</td><td class="r num">${i === 0 ? "best" : "+" + num(p.delta, 1, "s")}</td></tr>`).join("")}</tbody></table></section>
    </div>

    <div class="grid two" style="margin-top:12px">
      <section class="panel"><h2>Costliest calls</h2>${calls(r.worst_calls)}</section>
      <section class="panel"><h2>Best calls</h2>${calls(r.best_calls) || '<p class="note">None stood out.</p>'}</section>
    </div>

    <section class="panel" style="margin-top:12px"><h2>Biggest what-ifs</h2>
      <ol class="report-list">${r.whatifs.map((w) => `<li>${esc(say(w.summary))} <span class="num faint">(${w.time_delta > 0 ? "+" : ""}${num(w.time_delta, 1, "s")})</span></li>`).join("")}</ol></section>

    <div class="grid two" style="margin-top:12px">
      <section class="panel"><h2>How accurate the model was</h2><div class="kv">
        <div><span class="label">Lap-time error</span><b>${num(r.accuracy.lap_rmse, 2, "s")}</b></div>
        <div><span class="label">First stops in window</span><b>${pct(r.accuracy.pit_window_hit_rate)}</b></div>
        <div><span class="label">Finishing order match</span><b>${num(r.accuracy.order_correlation, 2)}</b></div>
        <div><span class="label">Race time error</span><b>${num(r.accuracy.time_mae, 1, "s")}</b></div>
        <div><span class="label">Stop count right</span><b>${pct(r.accuracy.stop_count_accuracy)}</b></div>
        <div><span class="label">Pit lap error</span><b>${num(r.accuracy.mean_pit_lap_error, 1, " laps")}</b></div></div></section>
      <section class="panel"><h2>Where we got it wrong</h2>
        <ol class="report-list">${r.misses.map((w) => `<li><b>${esc(w.what)}</b><br><span class="dim">Likely reason: ${esc(w.why)}</span></li>`).join("") || '<li class="note">No big misses.</li>'}</ol></section>
    </div>
  </article>`;
  main.querySelector("#print").addEventListener("click", () => window.print());
}

function calls(list) {
  return list.map((v) => `<div class="report-call">
    <span class="grade g-${v.grade}" style="font-size:20px">${v.grade}</span>
    <div><b>${esc(v.driver)}</b> · ${esc(v.team)} · lap ${v.lap}<br>${esc(say(v.radio))}
      <span class="note">${(v.tags || []).map(esc).join(" · ")}${v.confidence ? ` · ${esc(v.confidence)} confidence` : ""}</span></div></div>`).join("");
}
