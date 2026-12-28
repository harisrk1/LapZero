// What-If Machine: driver -> decision -> change -> re-run the race.
// Presets are the pipeline's 3 most interesting what-ifs. Deep link:
// #/whatif/0/1?driver=KAI&change=add:31:M&mc=1

import { get, post } from "../api.js";
import { lineChart, LETTER, planBar, planStints, scBands } from "../charts.js";
import { esc, gloss } from "../glossary.js";
import { go } from "../router.js";
import { say } from "../state.js";
import { errorBox } from "../app.js";
import { account, needsPro, paywall, refreshMe } from "../account.js";

const COMPS = ["SOFT", "MEDIUM", "HARD"];
const WORD = { SOFT: "softs", MEDIUM: "mediums", HARD: "hards" };

function decisionsFor(race, d) {
  const plan = race.strategies.real[d];
  if (!plan) return [];
  const out = plan.stops.map((lap, k) => ({ id: `stop:${lap}`, label: `Pit on lap ${lap} (→ ${WORD[plan.compounds[k + 1]] || "?"})`, kind: "stop", lap, stint: k + 2 }));
  out.push({ id: "tyre:1", label: `Starting tyre (${WORD[plan.compounds[0]] || "?"})`, kind: "tyre", stint: 1 });
  const lastLap = race._byDriver[d]?.at(-1)?.lap ?? 0;
  const starts = Object.entries(race.track_status).filter(([l, s]) => ["SC", "VSC"].includes(s) && race.track_status[String(+l - 1)] !== s).map(([l, s]) => [+l, s]);
  for (const [lap, s] of starts) {
    if (lap < lastLap && !plan.stops.some((x) => x >= lap && x <= lap + 3)) out.push({ id: `sc:${lap}`, label: `Stayed out under the ${s === "SC" ? "safety car" : "VSC"} (lap ${lap})`, kind: "sc", lap });
  }
  return out;
}

export async function render(main, { year, round, params, race }) {
  const T = race.meta.total_laps;
  let driver = race._info[(params.driver || "").toUpperCase()] ? params.driver.toUpperCase() : race.drivers[0].code;
  let presets = [];
  const [p] = await Promise.all([get("/api/whatif/presets", { year, round }).catch(() => []), refreshMe()]);
  presets = p;

  main.innerHTML = `
  <section class="panel"><h2>Try one of these</h2><div class="row" id="presets">${presets.map((p, i) => `<button class="btn" data-i="${i}" type="button" aria-pressed="false">${esc(say(p.summary))}</button>`).join("") || '<span class="note">No presets for this race.</span>'}</div></section>
  <div class="grid two" style="margin-top:10px">
    <section class="panel"><h2>Change a decision</h2>
      <form id="form" class="grid" style="gap:10px">
        <label class="row"><span class="label" style="min-width:96px;white-space:nowrap">1 · Driver</span><select id="drv">${race.drivers.map((d) => `<option value="${d.code}" ${d.code === driver ? "selected" : ""}>${d.code} · ${esc(d.name)}</option>`).join("")}</select></label>
        <div id="realplan"></div>
        <label class="row"><span class="label" style="min-width:96px;white-space:nowrap">2 · Decision</span><select id="dec"></select></label>
        <div class="row"><span class="label" style="min-width:96px;white-space:nowrap">3 · Change</span><span id="change" class="row"></span></div>
        <details id="rival" class="rival"><summary>Also change a rival <span class="pro-mark">PRO</span></summary>
          <div class="grid" style="gap:8px;margin-top:8px">
            <label class="row"><span class="label" style="min-width:96px">Rival</span><select id="rdrv"></select></label>
            <label class="row"><span class="label" style="min-width:96px">Decision</span><select id="rdec"></select></label>
            <div class="row"><span class="label" style="min-width:96px">Change</span><span id="rchange" class="row"></span></div>
          </div></details>
        <div class="row"><label class="row"><input type="checkbox" id="mc"> ${gloss("Monte Carlo")} (200 runs) <span class="pro-mark">PRO</span></label>
          <button class="btn primary" type="submit">Re-run the race</button></div>
      </form>
    </section>
    <section class="panel" id="out" aria-live="polite"><h2>Result</h2><p class="note">Pick a change and re-run. Everyone else keeps their real decisions; the result is compared with a simulation of what really happened, so the model's own errors cancel out.</p></section>
  </div>
  <div class="grid two" style="margin-top:10px" id="more" hidden>
    <section class="panel"><header><h2>Time vs the real decision</h2><span class="note">below 0 = ahead of reality</span></header><div id="gap"></div><div id="rivalgap"></div></section>
    <section class="panel"><h2>Finishing order</h2><div id="order" class="scroll-x"></div><div id="mcout"></div></section>
  </div>`;

  const $ = (s) => main.querySelector(s);

  function fillDecisions(selected) {
    const plan = race.strategies.real[driver];
    $("#realplan").innerHTML = plan ? `<span class="note">Real plan: <b>${plan.label}</b>, stops ${plan.stops.join(", ") || "none"}</span>${planBar(planStints(plan, T), T)}` : "";
    const decs = decisionsFor(race, driver);
    $("#dec").innerHTML = decs.map((d) => `<option value="${d.id}" ${d.id === selected ? "selected" : ""}>${esc(d.label)}</option>`).join("");
    fillChange();
  }
  function fillChange(preset) {
    const id = $("#dec").value || "";
    const [kind, v] = id.split(":");
    const lap = +v;
    if (kind === "stop") {
      $("#change").innerHTML = `<select id="act" aria-label="What to change"><option value="move">pit on lap</option><option value="remove">don't stop</option><option value="tyre">use other tyre</option></select>
        <input id="lapIn" type="number" min="2" max="${T - 1}" value="${preset?.to ?? Math.max(2, lap - 3)}" style="width:70px" aria-label="New pit lap">
        <select id="tyreIn" aria-label="Tyre">${COMPS.map((c) => `<option value="${c}">${LETTER[c]} ${c.toLowerCase()}</option>`).join("")}</select>`;
      const act = $("#act");
      const sync = () => { $("#lapIn").hidden = act.value !== "move"; $("#tyreIn").hidden = act.value !== "tyre"; };
      act.addEventListener("change", sync); sync();
    } else if (kind === "tyre") {
      $("#change").innerHTML = `start on <select id="tyreIn">${COMPS.map((c) => `<option value="${c}">${LETTER[c]} ${c.toLowerCase()}</option>`).join("")}</select>`;
    } else if (kind === "sc") {
      $("#change").innerHTML = `pit on lap ${lap} for <select id="tyreIn">${COMPS.map((c) => `<option value="${c}" ${c === "MEDIUM" ? "selected" : ""}>${LETTER[c]} ${c.toLowerCase()}</option>`).join("")}</select>`;
    } else $("#change").innerHTML = '<span class="note">No decisions to change for this driver.</span>';
  }
  function changeString() {
    const [kind, v] = ($("#dec").value || "").split(":");
    if (kind === "stop") {
      const a = $("#act").value;
      if (a === "move") return `move:${v}>${$("#lapIn").value}`;
      if (a === "remove") return `remove:${v}`;
      const stint = decisionsFor(race, driver).find((d) => d.id === $("#dec").value).stint;
      return `tyre:${stint}:${LETTER[$("#tyreIn").value]}`;
    }
    if (kind === "tyre") return `tyre:1:${LETTER[$("#tyreIn").value]}`;
    if (kind === "sc") return `add:${v}:${LETTER[$("#tyreIn").value]}`;
    return null;
  }

  // ---- rival (Pro): a second driver's change in the same re-run
  function fillRival() {
    const opts = race.drivers.filter((d) => d.code !== driver);
    const keep = $("#rdrv").value;
    $("#rdrv").innerHTML = opts.map((d) => `<option value="${d.code}" ${d.code === keep ? "selected" : ""}>${d.code} · ${esc(d.name)}</option>`).join("");
    fillRivalDecisions();
  }
  function fillRivalDecisions() {
    const decs = decisionsFor(race, $("#rdrv").value).filter((d) => d.kind !== "tyre");
    $("#rdec").innerHTML = decs.map((d) => `<option value="${d.id}">${esc(d.label)}</option>`).join("");
    fillRivalChange();
  }
  function fillRivalChange() {
    const [kind, v] = ($("#rdec").value || "").split(":");
    $("#rchange").innerHTML = kind === "stop"
      ? `<select id="ract" aria-label="Rival change"><option value="move">pit on lap</option><option value="remove">don't stop</option></select>
         <input id="rlap" type="number" min="2" max="${T - 1}" value="${Math.max(2, +v - 2)}" style="width:70px" aria-label="Rival's new pit lap">`
      : kind === "sc" ? `pit on lap ${v} for <select id="rtyre" aria-label="Rival tyre">${COMPS.map((c) => `<option value="${c}" ${c === "MEDIUM" ? "selected" : ""}>${LETTER[c]} ${c.toLowerCase()}</option>`).join("")}</select>`
      : '<span class="note">No decisions to change for this driver.</span>';
    $("#ract")?.addEventListener("change", () => { $("#rlap").hidden = $("#ract").value !== "move"; });
  }
  function rivalChange() {
    if (!$("#rival").open) return null;
    const [kind, v] = ($("#rdec").value || "").split(":");
    if (kind === "stop") return $("#ract").value === "move" ? `move:${v}>${$("#rlap").value}` : `remove:${v}`;
    if (kind === "sc") return `add:${v}:${LETTER[$("#rtyre").value]}`;
    return null;
  }
  $("#rdrv").addEventListener("change", fillRivalDecisions);
  $("#rdec").addEventListener("change", fillRivalChange);

  async function runIt(change, mc, rival = null) {
    const out = $("#out");
    const changes = [{ driver, change }, ...(rival ? [rival] : [])];
    if ((mc || rival) && !account().pro) {
      out.innerHTML = paywall(mc ? "Monte Carlo what-ifs" : "Rival what-ifs", mc
        ? "Re-run this change 200 times with random race noise and see the chance of every finishing position."
        : "Change a rival's strategy in the same re-run: what if both cars had pitted under the safety car?");
      $("#more").hidden = true;
      return;
    }
    out.innerHTML = '<h2>Result</h2><p class="loading">Re-running the race…</p>';
    go("whatif", year, round, { driver, change, mc: mc ? 1 : undefined }, true);
    let r;
    try { r = await post("/api/whatif", { year, round, changes, mc }); }
    catch (e) {
      out.innerHTML = needsPro(e) ? paywall("This what-if", "Monte Carlo and rival what-ifs are part of Pro.") : `<h2>Result</h2>${errorBox(e.message)}`;
      $("#more").hidden = true; return;
    }
    const p = r.position;
    const cls = p.gained > 0 ? "good" : p.gained < 0 ? "bad" : "";
    out.innerHTML = `<header><h2>Result</h2><button class="btn" id="share" type="button">Share card</button></header>
      <p class="big">${gloss(say(r.summary))}</p>
      ${(r.also || []).map((a) => `<p class="note">Also changed: <b>${esc(a.driver)}</b> ${esc(a.description)}.</p>`).join("")}
      <div class="kv">
        <div><span class="label">Real result</span><b>P${p.real ?? "–"}</b></div>
        <div><span class="label">Simulated real</span><b>P${p.baseline}</b></div>
        <div><span class="label">What-if</span><b>P${p.whatif}</b></div>
        <div><span class="label">Places</span><b class="chip ${cls}">${p.gained > 0 ? "+" : ""}${p.gained}</b></div>
        <div><span class="label">Time</span><b>${r.time_delta == null ? "–" : (r.time_delta > 0 ? "+" : "") + r.time_delta.toFixed(1) + "s"}</b></div>
      </div>
      <p class="note">Plan: ${r.plan_real.label} (${r.plan_real.stops.join(", ") || "no stop"}) → <b>${r.plan_whatif.label}</b> (${r.plan_whatif.stops.join(", ") || "no stop"}) · simulated from lap ${r.start_lap}</p>
      ${r.warnings.map((w) => `<p class="chip warn">${esc(w)}</p>`).join(" ")}`;
    $("#more").hidden = false;
    const bands = scBands(race.track_status);
    lineChart($("#gap"), { height: 200, xLabel: "lap", yLabel: "s vs real decision", bands, zeroLine: true,
      series: [{ name: `${driver} what-if`, color: race._info[driver].color, points: r.gap_chart.laps.map((l, i) => [l, r.gap_chart.delta[i]]), width: 2 }] });
    if (r.rival) {
      lineChart($("#rivalgap"), { height: 170, xLabel: "lap", yLabel: `gap to ${r.rival.driver} (s, + = ahead)`, bands, zeroLine: true,
        series: [{ name: `${driver} vs ${r.rival.driver}`, color: race._info[r.rival.driver]?.color || "#9aa6b2", points: r.gap_chart.laps.map((l, i) => [l, r.rival.gap_chart[i]]) }] });
    } else $("#rivalgap").innerHTML = "";
    $("#order").innerHTML = `<table><thead><tr><th>Car</th><th class="r">Real (sim)</th><th class="r">What-if</th><th class="r">±</th></tr></thead><tbody>${r.order.map((o) => `
      <tr style="${o.driver === driver ? "background:rgba(255,51,85,.1)" : ""}"><td class="num">${o.driver}</td><td class="r num">P${o.baseline}</td><td class="r num">P${o.whatif}</td>
      <td class="r num" style="color:${o.change > 0 ? "var(--green)" : o.change < 0 ? "var(--accent)" : "var(--faint)"}">${o.change > 0 ? "▲" + o.change : o.change < 0 ? "▼" + -o.change : "="}</td></tr>`).join("")}</tbody></table>`;
    const m = r.monte_carlo;
    $("#mcout").innerHTML = m ? `<h2 style="margin-top:12px" class="label">${gloss("Monte Carlo")}: ${m.runs} runs</h2>
      <p>Better in <b>${Math.round(m.p_better * 100)}%</b> of runs · expected gain ${m.expected_gain > 0 ? "+" : ""}${m.expected_gain} places</p>
      <table><thead><tr><th>Pos</th><th>Real decision</th><th>What-if</th></tr></thead><tbody>${m.whatif.map((w, i) => [i, m.baseline[i], w]).filter(([, b, w]) => b > 0.005 || w > 0.005).map(([i, b, w]) => `
        <tr><td class="num">P${i + 1}</td><td><div class="probbar"><i style="width:${b * 100}%;background:#5b6775"></i></div><span class="num faint">${Math.round(b * 100)}%</span></td>
        <td><div class="probbar"><i style="width:${w * 100}%"></i></div><span class="num faint">${Math.round(w * 100)}%</span></td></tr>`).join("")}</tbody></table>` : "";
    $("#share")?.addEventListener("click", async () => {
      const { shareCard } = await import("../cards.js");
      shareCard({ kind: "WHAT-IF", title: race.meta.event, headline: say(r.summary),
        stats: [["What-if", `P${p.whatif}`], ["Real", `P${p.baseline}`], ["Time", r.time_delta == null ? "–" : `${r.time_delta > 0 ? "+" : ""}${r.time_delta.toFixed(1)}s`]],
        footer: "Simulated: everyone else kept their real decisions." });
    });
  }

  $("#drv").addEventListener("change", (e) => { driver = e.target.value; fillDecisions(); fillRival(); });
  $("#dec").addEventListener("change", () => fillChange());
  $("#form").addEventListener("submit", (e) => {
    e.preventDefault();
    const c = changeString(), rc = rivalChange();
    if (c) runIt(c, $("#mc").checked, rc ? { driver: $("#rdrv").value, change: rc } : null);
  });
  function runPreset(i) {
    const p = presets[i];
    $("#presets").querySelectorAll("button[data-i]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.i === i)));
    driver = p.driver; $("#drv").value = driver; fillDecisions();
    runIt(p.change, false);
  }
  $("#presets").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (b) runPreset(+b.dataset.i);
  });

  // Deep link: preselect and run.
  fillDecisions();
  fillRival();
  if (params.change) {
    const [kind, rest] = params.change.split(":");
    const lap = kind === "move" ? rest.split(">")[0] : rest?.split(":")[0];
    const id = kind === "add" ? `sc:${lap}` : kind === "tyre" ? (rest.startsWith("1") ? "tyre:1" : `stop:${race.strategies.real[driver]?.stops[+rest.split(":")[0] - 2]}`) : `stop:${lap}`;
    if ([...$("#dec").options].some((o) => o.value === id)) { $("#dec").value = id; fillChange(kind === "move" ? { to: +rest.split(">")[1] } : null); }
    $("#mc").checked = params.mc === "1";
    runIt(params.change, params.mc === "1");
  } else if (presets.length) {
    runPreset(0);          // open on a real example, never an empty result
  }
}
