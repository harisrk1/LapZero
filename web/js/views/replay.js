// Replay: timing tower, engineer panel, radio feed, stint chart, lap scrubber.
// Keyboard: ←/→ change lap, space plays/pauses.

import { get } from "../api.js";
import { esc, gloss } from "../glossary.js";
import { scBands, stintChart, tyre } from "../charts.js";
import { go } from "../router.js";
import { leaderboard, say } from "../state.js";

const SPEEDS = { "1": 1200, "2": 600, "5": 240 };

const fmtLap = (t) => {
  if (t == null || !Number.isFinite(t)) return "–";
  const m = Math.floor(t / 60);
  return `${m}:${(t - m * 60).toFixed(3).padStart(6, "0")}`;
};

export async function render(main, { year, round, params, race }) {
  const total = race.meta.total_laps;
  const last = race._lastLap;
  let lap = Math.min(Math.max(1, +params.lap || Math.round(last * 0.35)), last);
  let focus = race._info[(params.driver || "").toUpperCase()] ? params.driver.toUpperCase() : race.drivers[0].code;
  let timer = null, speed = params.speed && SPEEDS[params.speed] ? params.speed : "1";
  const feed = [];
  let lastAction = null;

  main.innerHTML = `
  <div class="grid replay">
    <section class="panel tower" aria-label="Timing tower"><h2>Timing tower</h2>
      <div class="scroll-x"><table id="tower"><thead><tr><th>P</th><th></th><th>Car</th><th class="r">Gap</th><th class="r">Int</th><th>Tyre</th><th class="r">Last</th></tr></thead><tbody></tbody></table></div>
    </section>
    <section class="panel callp" aria-label="Engineer"><header><h2>Engineer · <span id="focus"></span></h2><span id="conf" class="chip"></span></header>
      <div id="call" class="call" aria-live="polite"><div class="action">–</div><div class="msg"></div></div>
      <div id="kv" class="kv">${["Tyre", "Laps left", "Best plan", "Pit loss", "Undercut ahead", "Threat behind"].map((k) => `<div><span class="label">${k}</span><b>–</b></div>`).join("")}</div>
      <div id="options" class="scroll-x" style="margin-top:10px;min-height:300px"></div>
    </section>
    <section class="panel feed" aria-label="Radio feed"><h2>Radio</h2><div id="feed" class="feedlist" aria-live="polite"></div>
      <p class="note">Calls use only what was known at each lap. Template text, no AI.</p></section>
    <section class="panel stints" aria-label="Stint chart"><header><h2>Stints</h2><span class="note">Click a bar to jump to that lap · shaded = safety car</span></header><div id="stints" style="min-height:${race.drivers.length * 17 + 44}px"></div></section>
    <section class="panel scrub" aria-label="Lap control">
      <div class="scrubber">
        <button class="btn" id="play" type="button" aria-label="Play">▶</button>
        <label class="sr" for="speed">Speed</label>
        <select id="speed">${Object.keys(SPEEDS).map((s) => `<option value="${s}" ${s === speed ? "selected" : ""}>${s}×</option>`).join("")}</select>
        <label class="sr" for="lap">Lap</label>
        <input id="lap" type="range" min="1" max="${last}" value="${lap}">
        <span class="lapno num">L<span id="lapno"></span>/${total}</span>
        <span id="flag" class="flag GREEN">GREEN</span>
      </div>
      <p class="note">Keyboard: ← → change lap · space play/pause</p>
    </section>
  </div>`;

  const $ = (s) => main.querySelector(s);

  function drawTower() {
    const rows = leaderboard(race, lap);
    const best = Math.min(...rows.map((r) => r.time ?? Infinity));
    $("#tower tbody").innerHTML = rows.map((r, i) => `
      <tr data-d="${r.driver}" class="${r.driver === focus ? "focus" : ""}" tabindex="0" aria-label="P${r.pos} ${r.driver}">
        <td class="dim">${r.pos}</td><td class="bar"><i style="background:${r.color}"></i></td>
        <td>${r.driver}${r.pitIn ? '<span class="pit">PIT</span>' : ""}</td>
        <td class="r">${i ? "+" + r.gap.toFixed(3) : "LEADER"}</td>
        <td class="r dim">${i ? "+" + r.interval.toFixed(1) : ""}</td>
        <td>${tyre(r.compound, r.age)}</td>
        <td class="r" style="${r.time === best ? "color:var(--purple)" : ""}">${fmtLap(r.time)}</td></tr>`).join("");
  }

  function drawStints() {
    const order = [...race.drivers].sort((a, b) => (a.finish || 99) - (b.finish || 99));
    stintChart($("#stints"), {
      total, cursor: lap, bands: scBands(race.track_status),
      rows: order.map((d) => ({ label: d.code, color: d.color, focus: d.code === focus,
        stints: (race.stints[d.code] || []).map((s) => ({ ...s, to: Math.min(s.to, lap) })).filter((s) => s.from <= lap) })),
      onPick: (l) => { stop(); setLap(l); },
      onRow: (code) => { focus = code; refresh(); },
    });
  }

  async function drawCall(fromPlay) {
    const status = race.track_status[String(lap)] || "GREEN";
    const f = $("#flag");
    f.className = `flag ${["SC", "VSC", "RED"].includes(status) ? status : "GREEN"}`;
    f.textContent = status === "SC" ? "SAFETY CAR" : status === "VSC" ? "VSC" : status === "RED" ? "RED FLAG" : "GREEN";
    $("#focus").textContent = `${focus} · ${race._info[focus]?.name || ""}`;
    let c;
    try { c = await get("/api/call", { year, round, driver: focus, lap }); } catch (e) { $("#call .msg").textContent = e.message; return; }
    if (c.lap !== Math.min(lap, total - 1)) return;
    const a = c.action;
    const call = $("#call");
    call.className = "call " + (a === "BOX" ? "box" : a.startsWith("BOX IN") ? "soon" : "");
    call.querySelector(".action").textContent = a === "BOX" ? "BOX, BOX" : a;
    call.querySelector(".msg").innerHTML = gloss(say(c.radio));
    const conf = $("#conf");
    conf.textContent = c.confidence ? `${c.confidence} confidence` : "";
    conf.className = "chip " + (c.confidence === "high" ? "good" : c.confidence === "low" ? "warn" : "");
    const uc = c.undercut || {};
    const t = c.tyre || {};
    $("#kv").innerHTML = `
      <div><span class="label">Tyre</span><b>${t.compound ? tyre(t.compound, t.age) : "–"}</b></div>
      <div><span class="label">Laps left</span><b>${c.laps_left ?? "–"}</b></div>
      <div><span class="label">Best plan</span><b>${c.best_plan ? esc(c.best_plan.label) + (c.best_plan.stops.length ? " L" + c.best_plan.stops.join(",") : "") : "–"}</b></div>
      <div><span class="label">${gloss("Pit loss")}</span><b>${c.pit_loss != null ? c.pit_loss.toFixed(1) + "s" : "–"}</b></div>
      <div><span class="label">${gloss("Undercut")} ahead</span><b>${uc.ahead ? `${uc.ahead.driver} ${uc.ahead.on ? "ON" : "off"}` : "–"}</b></div>
      <div><span class="label">Threat behind</span><b>${uc.behind ? `${uc.behind.driver} ${uc.behind.threat ? "YES" : "no"}` : "–"}</b></div>`;
    const d = c.deltas || {};
    const rows = [["Box this lap", d.box_now], ...[1, 2, 3, 5, 8, 10].map((k) => [`Box in ${k}`, d[`box_in_${k}`]]), ["Box later", d.box_later], ["No more stops", d.no_more_stops]].filter(([, v]) => v != null);
    $("#options").innerHTML = rows.length ? `<table><thead><tr><th>Option</th><th class="r">${gloss("Delta")} vs best</th></tr></thead><tbody>${rows.map(([k, v]) => `<tr><td>${k}</td><td class="r num" style="${v === 0 ? "color:var(--green)" : ""}">${v === 0 ? "best" : "+" + v.toFixed(1) + "s"}</td></tr>`).join("")}</tbody></table>` : "";
    if (fromPlay && (a !== lastAction || a === "BOX")) {
      feed.push({ lap, text: say(c.radio), box: a.startsWith("BOX") });
      $("#feed").innerHTML = feed.slice(-40).map((m) => `<div class="${m.box ? "box" : ""}"><span class="num faint">L${m.lap}</span> ${gloss(m.text)}</div>`).join("");
    }
    lastAction = a;
  }

  function refresh(fromPlay = false) {
    $("#lap").value = lap;
    $("#lapno").textContent = lap;
    drawTower();
    drawStints();
    drawCall(fromPlay);
    go("replay", year, round, { driver: focus, lap }, true);
  }
  function setLap(l, fromPlay = false) { lap = Math.max(1, Math.min(last, l)); refresh(fromPlay); }
  function stop() { clearInterval(timer); timer = null; $("#play").textContent = "▶"; $("#play").setAttribute("aria-label", "Play"); }
  function play() {
    if (timer) return stop();
    if (lap >= last) lap = 1;
    $("#play").textContent = "❚❚"; $("#play").setAttribute("aria-label", "Pause");
    timer = setInterval(() => { if (lap >= last) stop(); else setLap(lap + 1, true); }, SPEEDS[speed]);
  }

  $("#play").addEventListener("click", play);
  $("#speed").addEventListener("change", (e) => { speed = e.target.value; if (timer) { stop(); play(); } });
  $("#lap").addEventListener("input", (e) => { stop(); setLap(+e.target.value); });
  $("#tower").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-d]"); if (tr) { focus = tr.dataset.d; feed.length = 0; $("#feed").innerHTML = ""; refresh(); } });
  $("#tower").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.closest("tr[data-d]")?.click(); });
  const onKey = (e) => {
    if (e.target.matches("input[type=text], input[type=number], select, textarea")) return;
    if (e.key === "ArrowRight") { e.preventDefault(); stop(); setLap(lap + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); stop(); setLap(lap - 1); }
    else if (e.key === " " && !e.target.matches("button")) { e.preventDefault(); play(); }
  };
  document.addEventListener("keydown", onKey);
  const onResize = () => drawStints();
  window.addEventListener("lapzero:resize", onResize);
  refresh();
  prefillFeed();

  // Open with the engineer's recent calls already in the radio feed, not an empty panel.
  async function prefillFeed() {
    const from = Math.max(2, lap - 6), laps = [];
    for (let l = from; l < Math.min(lap, total - 1); l++) laps.push(l);
    const who = focus;
    const calls = await Promise.all(laps.map((l) => get("/api/call", { year, round, driver: who, lap: l }).catch(() => null)));
    if (who !== focus || feed.length) return;          // the user moved on, or play already started
    let prev = null;
    calls.forEach((c, i) => {
      if (!c) return;
      if (c.action !== prev || c.action === "BOX") feed.push({ lap: laps[i], text: say(c.radio), box: c.action.startsWith("BOX") });
      prev = c.action;
    });
    $("#feed").innerHTML = feed.slice(-40).map((m) => `<div class="${m.box ? "box" : ""}"><span class="num faint">L${m.lap}</span> ${gloss(m.text)}</div>`).join("");
  }
  return () => { stop(); document.removeEventListener("keydown", onKey); window.removeEventListener("lapzero:resize", onResize); };
}
