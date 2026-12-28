// Home: the immersive front page. One real driver's race from the demo season,
// ridden in 3D as you scroll: the safety car, the engineer's call, the team's
// choice, the re-run race, the verdict, and how accurate the engine is.
// Every number on this page comes from the API (demo season, simulated data).

import { get, post } from "../api.js";
import { esc } from "../glossary.js";
import { href } from "../router.js";
import { say } from "../state.js";

const STORY = { year: 0, round: 1, driver: "KAI", lap: 31 };
const GITHUB = "https://github.com/harisrk1/LapZero";
const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const reduced = () => motionQuery.matches;   // one query object, read each frame without re-parsing
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const smooth = (x) => { const t = clamp(x); return t * t * (3 - 2 * t); };
const TYRE = { SOFT: "softs", MEDIUM: "mediums", HARD: "hards" };

/** Per-section story state from local progress t (0 = section top at viewport top). */
const SECTIONS = {
  hero:    (t) => ({ lap: 1 + t, shot: 0.5 * t, reveal: 0, sc: 0, preview: 1 - smooth((t - 0.2) / 0.6) }),
  race:    (t) => ({ lap: 2 + 28 * smooth(t), shot: 0.5 + 0.5 * smooth(t * 3), reveal: 0, sc: 0 }),
  sc:      (t) => ({ lap: 30 + 1.4 * smooth(t * 1.6), shot: 1 + smooth(t * 2), reveal: 0, sc: smooth(t * 3) }),
  rewrite: (t, n) => ({ lap: 31.4 + (n - 31.4) * smooth(t * 1.8), shot: 2 + smooth(t * 2.5), reveal: smooth(t * 1.9), sc: 1 - 0.6 * smooth(t * 2) }),
  verdict: (t, n) => ({ lap: n, shot: 3 + smooth(t), reveal: 1, sc: 0.4 }),
  proof:   (t, n) => ({ lap: n, shot: 4 + smooth(t), reveal: 1, sc: 0.4 - 0.15 * t }),
  enter:   (t, n) => ({ lap: n, shot: 5 + smooth(t), reveal: 1, sc: 0.25 }),
};

function fmt(x, d = 1) { return Number(x).toFixed(d); }

export async function render(main) {
  main.innerHTML = `
  <div class="lz" id="lz">
    <canvas class="lz-canvas" aria-hidden="true"></canvas>
    <svg class="lz-fallback" aria-hidden="true" preserveAspectRatio="none"></svg>
    <header class="lz-nav">
      <a class="lz-wm" href="#/" aria-label="LAP ZERO, home">LAP <span>ZERO</span></a>
      <nav aria-label="App sections">
        <a href="${href("replay", STORY.year, STORY.round)}">Replay</a>
        <a href="${href("whatif", STORY.year, STORY.round)}">What-If</a>
        <a href="${href("verdicts", STORY.year, STORY.round)}">Verdicts</a>
        <a href="#/accuracy/0">Accuracy</a>
        <a href="${GITHUB}" rel="noopener">GitHub</a>
      </nav>
    </header>

    <section class="lz-sec" data-sec="hero" style="--h:140">
      <div class="lz-stage"><div class="lz-copy lz-hero">
        <h1>Box, box.<br><em>Prove it.</em></h1>
        <p>Lap Zero replays a race lap by lap, makes every pit call like a race engineer, then re-runs the whole field to prove whether the call was right.</p>
        <div class="lz-cta">
          <a class="lz-btn" href="${href("replay", STORY.year, STORY.round, { driver: STORY.driver, lap: STORY.lap })}">Enter the pit wall</a>
          <a class="lz-link" href="${GITHUB}" rel="noopener">View the code</a>
        </div>
        <p class="lz-note">Demo season: simulated races and fictional drivers. A student portfolio project.</p>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="race" style="--h:240">
      <div class="lz-stage"><div class="lz-copy">
        <h2>One race. Every&nbsp;lap.</h2>
        <p id="lz-race">This line is one driver's race, built from the timing data, one point per lap. The higher it climbs, the slower the lap.</p>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="sc" style="--h:220">
      <div class="lz-stage"><div class="lz-copy">
        <h2>Lap 31. Safety&nbsp;car.</h2>
        <p id="lz-sc-setup">Everyone slows down and bunches up, so a pit stop suddenly costs about half the usual time.</p>
        <div class="lz-call" aria-live="polite">
          <strong id="lz-call-action">BOX</strong>
          <span id="lz-call-radio"></span>
          <small id="lz-call-meta">Called with only what was known at lap 31.</small>
        </div>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="rewrite" style="--h:240">
      <div class="lz-stage"><div class="lz-copy">
        <h2>The team stayed&nbsp;out.</h2>
        <p id="lz-rewrite">So Lap Zero re-ran the race from that lap, with every other car keeping its real decisions, and took the stop instead.</p>
        <p class="lz-result"><small>Finishing position</small><span id="lz-res-pos">P4 → P2</span><span id="lz-res-time"></span></p>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="verdict" style="--h:180">
      <div class="lz-stage"><div class="lz-copy lz-verdict">
        <div class="lz-grade" id="lz-grade" aria-label="Grade">F</div>
        <div>
          <h2 id="lz-v-title">Staying out cost two places.</h2>
          <p id="lz-v-body">Every pit decision in every race gets a grade like this one.</p>
          <p class="lz-tags" id="lz-v-tags"></p>
          <a class="lz-link" href="${href("verdicts", STORY.year, STORY.round)}">See every verdict</a>
        </div>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="proof" style="--h:180">
      <div class="lz-stage"><div class="lz-copy">
        <h2>Then it grades&nbsp;itself.</h2>
        <p id="lz-proof">Replaying every team's real strategy, the simulator reproduces the finishing order, and the misses are published first.</p>
        <p class="lz-eng">Built from scratch in Python and JavaScript, with the test suite run on every push.</p>
        <a class="lz-link" href="#/accuracy/0">Read the accuracy record</a>
      </div></div>
    </section>

    <section class="lz-sec" data-sec="enter" style="--h:120">
      <div class="lz-stage"><div class="lz-copy lz-enter">
        <h2>Your turn on the pit&nbsp;wall.</h2>
        <div class="lz-cta">
          <a class="lz-btn" href="${href("replay", STORY.year, STORY.round, { driver: STORY.driver, lap: STORY.lap })}">Enter the pit wall</a>
          <a class="lz-link" href="${GITHUB}" rel="noopener">View the code</a>
        </div>
        <p class="lz-more">Or jump to
          <a href="${href("planner", STORY.year, STORY.round)}">Planner</a>,
          <a href="${href("whatif", STORY.year, STORY.round)}">What-If</a>,
          <a href="${href("predictions", STORY.year, STORY.round)}">Predictions</a> or
          <a href="${href("model", STORY.year, STORY.round)}">the model</a>.</p>
      </div></div>
    </section>

    <aside class="lz-hud" aria-hidden="true">
      <div class="lz-hud-name" id="hud-name">KAI</div>
      <div class="lz-hud-row"><span>LAP</span><b id="hud-lap">1/57</b></div>
      <div class="lz-hud-row"><span>POS</span><b id="hud-pos">P3</b></div>
      <div class="lz-hud-row"><span>TYRE</span><b id="hud-tyre">M 1</b></div>
      <div class="lz-hud-row"><span>LAP TIME</span><b id="hud-time">–</b></div>
      <div class="lz-hud-flag" id="hud-flag">GREEN</div>
    </aside>
    <div class="lz-label lz-tag" id="lab-call"><small>Lap 31 · Safety car · KAI</small><b>BOX, BOX</b></div>
    <div class="lz-label" id="lab-l1">Lap 1</div>
    <div class="lz-label" id="lab-ln">Lap 57</div>
    <div class="lz-label" id="lab-pit">Pit stop</div>
    <div class="lz-label lz-amber" id="lab-sc">Safety car</div>
    <div class="lz-label" id="lab-real">Reality</div>
    <div class="lz-label lz-white" id="lab-alt">Rewrite</div>
  </div>`;

  const root = main.querySelector("#lz");
  const $ = (s) => root.querySelector(s);

  // ------------------------------------------------------------------ data (all real, demo season)
  let race, verdicts, accuracy, call, whatif;
  try {
    [race, verdicts, accuracy, call] = await Promise.all([
      get("/api/race", { year: STORY.year, round: STORY.round }),
      get("/api/verdicts", { year: STORY.year, round: STORY.round }),
      get("/api/accuracy", { year: STORY.year }),
      get("/api/call", { year: STORY.year, round: STORY.round, driver: STORY.driver, lap: STORY.lap }),
    ]);
  } catch (e) {
    root.classList.add("lz-offline");
    return () => {};
  }
  const L = race.laps;
  const rows = [];
  for (let i = 0; i < L.driver.length; i++) if (L.driver[i] === STORY.driver) {
    rows.push({ lap: L.lap[i], time: L.time_s[i], compound: L.compound[i], age: L.tyre_age[i], pos: L.position[i], pitIn: L.pit_in[i] });
  }
  rows.sort((a, b) => a.lap - b.lap);
  const n = rows.length;
  const info = race.drivers.find((d) => d.code === STORY.driver) || { name: STORY.driver, team: "", finish: null };
  const scLaps = Object.entries(race.track_status).filter(([, s]) => s === "SC").map(([l]) => +l).sort((a, b) => a - b);
  const sc = scLaps.length ? [scLaps[0], scLaps[scLaps.length - 1]] : null;
  const green = rows.filter((r) => !r.pitIn && !(sc && r.lap >= sc[0] && r.lap <= sc[1] + 1) && r.lap > 1).map((r) => r.time).sort((a, b) => a - b);
  const base = green[Math.floor(green.length / 2)];
  const pit = rows.find((r) => r.pitIn);
  const verdict = verdicts.verdicts.find((v) => v.driver === STORY.driver && v.kind === "sc_no_pit") || null;
  // Prove the call the page shows: re-run the race with exactly the stop the engineer called.
  const calledTyre = (call.next_compound || "MEDIUM")[0];
  const change = `add:${STORY.lap}:${calledTyre}`;
  try { whatif = await post("/api/whatif", { year: STORY.year, round: STORY.round, changes: [{ driver: STORY.driver, change }] }); } catch { whatif = null; }

  // Fill the copy with the real numbers.
  const last = info.name.split(" ").pop();
  const atSc = rows.find((r) => r.lap === STORY.lap) || rows[STORY.lap - 1];
  $("#lab-ln").textContent = `Lap ${n}`;
  $("#lab-call small").textContent = `Lap ${STORY.lap} · Safety car · ${STORY.driver} P${atSc.pos}`;
  $("#lab-call b").textContent = call.action === "BOX" ? "BOX, BOX" : call.action;
  $("#hud-name").textContent = `${STORY.driver} · ${info.team}`;
  $("#lz-race").innerHTML = `This line is ${esc(info.name)}'s race at the ${esc(race.meta.event)}, built from the timing data, one point per lap. The higher it climbs, the slower the lap${pit ? `. The spike at lap ${pit.lap} is his pit stop` : ""}.`;
  $("#lz-sc-setup").innerHTML = `${esc(last)} is P${atSc.pos} on ${TYRE[atSc.compound] || "tyres"} that are ${atSc.age} laps old. Under a safety car everyone slows down, so a stop costs about ${fmt(call.pit_loss)}&nbsp;s instead of ${fmt(race.model.pit_loss, 0)}. The engineer calls:`;
  $("#lz-call-action").textContent = call.action === "BOX" ? "BOX, BOX" : call.action;
  $("#lz-call-radio").textContent = say(call.radio);
  if (verdict) $("#lz-call-meta").textContent = `Engineer to ${STORY.driver}, lap ${STORY.lap}. ${verdict.call_at_time.confidence === "high" ? "High confidence. " : ""}Called with only what was known at the time.`;
  if (whatif) {
    const p = whatif.position;
    $("#lz-res-pos").textContent = `P${p.baseline} → P${p.whatif}`;
    $("#lz-res-time").textContent = whatif.time_delta != null ? `${fmt(Math.abs(whatif.time_delta))} s faster` : "";
    $("#lab-real").textContent = `Reality · P${p.baseline}`;
    $("#lab-alt").textContent = `Rewrite · P${p.whatif}`;
    $("#lz-rewrite").textContent = `So Lap Zero re-ran the race from lap ${whatif.start_lap}, with every other car keeping its real decisions, and took the stop for ${TYRE[whatif.plan_whatif.compounds[whatif.plan_whatif.stops.indexOf(STORY.lap) + 1]] || "fresh tyres"} instead.`;
  }
  if (verdict) {
    $("#lz-grade").textContent = verdict.grade;
    $("#lz-grade").className = `lz-grade g-${verdict.grade}`;
    const words = ["no", "one place", "two places", "three places", "four places"];
    $("#lz-v-title").textContent = verdict.cost_positions ? `Staying out cost ${words[verdict.cost_positions] || verdict.cost_positions + " places"}.` : `Staying out cost ${fmt(verdict.cost_s)} s.`;
    const alt = verdict.best_alternative || {};
    const calledGain = whatif && whatif.time_delta != null ? Math.abs(whatif.time_delta) : null;
    $("#lz-v-body").textContent = `By the model's estimate, staying out cost about ${fmt(verdict.cost_s, 0)} s against the best alternative it found, ${alt.description || "an earlier stop"}.`
      + (calledGain != null ? ` The engineer's call alone would have won back ${fmt(calledGain)} s.` : "")
      + " Every pit decision in every race gets a grade like this.";
    $("#lz-v-tags").textContent = [...verdict.tags, `${verdict.confidence} confidence${verdict.confidence_share != null ? `, ${Math.round(verdict.confidence_share * 100)}% of simulated races agree` : ""}`, "a model estimate, not a judgement of the team"].join(" · ");
  }
  if (accuracy) {
    $("#lz-proof").innerHTML = `Replaying every team's real strategy, the simulator reproduces the finishing order with a rank correlation of <b class="num">${fmt(accuracy.order_correlation, 2)}</b>, and predicts lap times it never saw to within <b class="num">${fmt(accuracy.lap_rmse, 2)}&nbsp;s</b>. It isn't always right: only <b class="num">${Math.round(accuracy.pit_window_hit_rate * 100)}%</b> of real first stops landed inside its pit window, and the accuracy record lists the misses first.`;
  }

  // ------------------------------------------------------------------ 3D (lazy), with a 2D fallback
  const canvas = $(".lz-canvas");
  let scene = null;
  const gains = {};
  if (whatif) whatif.gap_chart.laps.forEach((lap, i) => { gains[lap] = -whatif.gap_chart.delta[i]; });
  const yieldToBrowser = () => new Promise((r) => setTimeout(r, 0));   // split long work into short tasks
  try {
    const { createScene } = await import("../landing/scene.js");
    await yieldToBrowser();
    scene = createScene(canvas, {
      laps: rows.map((r) => ({ lap: r.lap, time: r.time })), sc, base,
      split: whatif ? { fromLap: STORY.lap, gains } : null,
    }, { reducedMotion: reduced() });
    await yieldToBrowser();
    await scene.warm();
    root.classList.add("lz-3d");
  } catch (e) {
    drawFallback($(".lz-fallback"), rows, base, sc);
    root.classList.add("lz-2d");
  }

  // ------------------------------------------------------------------ scroll -> story
  const secs = [...root.querySelectorAll(".lz-sec")].map((el) => ({ el, key: el.dataset.sec, copy: el.querySelector(".lz-copy") }));
  const hud = $(".lz-hud");
  let copyRects = [], hudRect = null;        // visible chapter text boxes, measured once per scroll (not per frame)
  let labelSize = new WeakMap();             // label element -> [width, height], reset on resize
  const labels = { l1: $("#lab-l1"), ln: $("#lab-ln"), call: $("#lab-call"), pit: $("#lab-pit"), sc: $("#lab-sc"), real: $("#lab-real"), alt: $("#lab-alt") };
  let story = { lap: 1, shot: 0, reveal: 0, sc: 0, preview: 1 };
  let active = "hero";
  let raf = 0, lastT = performance.now(), settling = true, visible = !document.hidden;

  function measure() {
    const vh = window.innerHeight;
    for (const s of secs) {
      const r = s.el.getBoundingClientRect();
      const span = Math.max(r.height - vh, 1);
      const t = clamp(-r.top / span);          // copy: while the sticky stage is pinned
      s.t = clamp(-r.top / r.height);          // story: across the whole section, so it never freezes
      s.onScreen = r.top < vh && r.bottom > 0;
      // Copy: fades in as its chapter rises into view, then simply scrolls away with
      // the page, so one chapter hands over to the next with no dead stretch.
      // The hero starts visible and fades as the camera starts to move.
      let o = s.key === "hero" ? (r.top > 0 ? 1 : 1 - smooth((t - 0.55) / 0.35)) : smooth((vh - r.top) / (vh * 0.55));
      s.copy.style.setProperty("--o", o.toFixed(3));
    }
    // Read pass after all writes: one layout per scroll event, reused by every frame.
    hudRect = window.innerWidth < 768 ? hud.getBoundingClientRect() : null;   // fixed panel: one read per scroll
    copyRects = secs.filter((s) => s.onScreen && +s.copy.style.getPropertyValue("--o") >= 0.2).map((s) => s.copy.getBoundingClientRect());
    // The section that owns the viewport drives the story.
    const owner = secs.find((s) => { const r = s.el.getBoundingClientRect(); return r.top <= 1 && r.bottom > 1; }) || secs[0];
    active = owner.key;
    story = SECTIONS[owner.key](owner.t, n);
    // Reduced motion: one fixed camera per chapter instead of flying with the scroll.
    if (reduced()) {
      const still = { hero: [1, 0, 0, 0, 1], race: [30, 1, 0, 0], sc: [31.4, 2, 0, 1], rewrite: [n, 3, 1, 0.4], verdict: [n, 4, 1, 0.4], proof: [n, 5, 1, 0.3], enter: [n, 6, 1, 0.25] }[owner.key];
      story = { lap: still[0], shot: still[1], reveal: still[2], sc: still[3], preview: still[4] || 0 };
    }
  }

  function updateHud() {
    const lapI = clamp(Math.floor(story.lap), 1, n);
    const r = rows[lapI - 1];
    const neutral = race.track_status[String(lapI)];
    $("#hud-lap").textContent = `${lapI}/${race.meta.total_laps}`;
    $("#hud-pos").textContent = `P${r.pos}`;
    $("#hud-tyre").textContent = `${(r.compound || "?")[0]} ${r.age}`;
    $("#hud-time").textContent = r.time ? `${Math.floor(r.time / 60)}:${(r.time % 60).toFixed(3).padStart(6, "0")}` : "–";
    const flag = $("#hud-flag");
    flag.textContent = neutral === "SC" ? "SAFETY CAR" : neutral === "VSC" ? "VSC" : "GREEN";
    flag.dataset.s = neutral === "SC" || neutral === "VSC" ? "sc" : "green";
    // On phones the readout sits above the text; step it aside while a chapter's text passes under it.
    const hb = hudRect;
    const under = hb && copyRects.some((r) => r.top < hb.bottom + 8 && r.bottom > hb.top);
    hud.classList.toggle("on", active !== "hero" && active !== "enter" && !under);
  }

  function place(el, v, show, strict = false) {
    if (!scene || !v || !show) { el.style.opacity = "0"; return; }
    const p = scene.project(v);
    // strict labels (lap ends) hide rather than clamp when their point is off screen
    if (!p || (strict && (p.x < 0 || p.x > window.innerWidth || p.y < 0 || p.y > window.innerHeight))) { el.style.opacity = "0"; return; }
    el.style.opacity = "1";
    // Keep the label on screen: clamp its centre so it never runs off an edge.
    // Label sizes are cached: reading offsetWidth right after writing another label's
    // transform would force the browser to re-run layout every frame.
    let size = labelSize.get(el);
    if (!size) { size = [el.offsetWidth || 0, el.offsetHeight || 0]; if (size[0]) labelSize.set(el, size); }
    const half = size[0] / 2, vw = window.innerWidth;
    const x = Math.min(Math.max(p.x, half + 12), vw - half - 12);
    // Never print a label over the chapter text: hide it while it would overlap.
    const box = { l: x - half, r: x + half, t: p.y - size[1], b: p.y };
    const hit = copyRects.some((r) => box.l < r.right && box.r > r.left && box.t < r.bottom && box.b > r.top);
    if (hit) { el.style.opacity = "0"; return; }
    el.style.transform = `translate3d(${x.toFixed(1)}px, ${p.y.toFixed(1)}px, 0) translate(-50%, -100%)`;
  }

  function tick(now) {
    raf = 0;
    if (!visible) return;
    const dt = Math.min((now - lastT) / 1000, 0.1);
    lastT = now;
    if (scene) {
      scene.setState(story);
      settling = scene.frame(dt);
      const order = ["hero", "race", "sc", "rewrite", "verdict", "proof", "enter"];
      const idx = order.indexOf(active);
      place(labels.l1, scene.lapPoint(1).clone().setY(scene.lapPoint(1).y - 0.6), idx === 0 && story.preview > 0.5, true);
      place(labels.ln, scene.lapPoint(n).clone().setY(scene.lapPoint(n).y + 0.8), idx === 0 && story.preview > 0.5, true);
      place(labels.call, sc && scene.lapPoint(sc[0] + 0.5).clone().setY(scene.lapPoint(sc[0] + 0.5).y + 1.6), idx === 0 && story.shot < 0.3);
      place(labels.pit, pit && scene.lapPoint(pit.lap + 0.5).clone().setY(scene.lapPoint(pit.lap + 0.5).y + 1.2), idx === 1 && story.lap > pit.lap - 2);
      place(labels.sc, sc && scene.lapPoint(sc[0] + 0.5).clone().setY(scene.lapPoint(sc[0] + 0.5).y + 1.4), idx >= 2 && idx <= 3);
      place(labels.real, scene.lapPoint(n).clone().setY(scene.lapPoint(n).y + 1), idx === 3 && story.reveal > 0.85);
      place(labels.alt, scene.altEnd() && scene.altEnd().clone().setY(scene.altEnd().y + 1), idx === 3 && story.reveal > 0.85);
    }
    updateHud();
    // Keep drawing while the camera settles, and gently while the car's halo breathes.
    if (settling || !reduced()) raf = requestAnimationFrame(tick);
  }
  function kick() { measure(); if (!raf) { lastT = performance.now(); raf = requestAnimationFrame(tick); } }

  const onScroll = () => kick();
  const onResize = () => { labelSize = new WeakMap(); scene?.resize(); kick(); };
  const onVis = () => { visible = !document.hidden; if (visible) kick(); };
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onResize);
  document.addEventListener("visibilitychange", onVis);
  window.scrollTo(0, 0);
  kick();

  return () => {
    cancelAnimationFrame(raf);
    window.removeEventListener("scroll", onScroll);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("visibilitychange", onVis);
    scene?.dispose();
  };
}

/** Without WebGL: the same trace, drawn flat. */
function drawFallback(svg, rows, base, sc) {
  const w = 1000, h = 600;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  const x = (lap) => 380 + ((lap - 1) / (rows.length - 1)) * 580;
  const y = (t) => 470 - Math.sign(t - base) * Math.log1p(Math.abs(t - base)) * 55;
  const d = rows.map((r, i) => `${i ? "L" : "M"}${x(r.lap).toFixed(1)},${y(r.time).toFixed(1)}`).join("");
  svg.innerHTML = `${sc ? `<rect x="${x(sc[0] - 0.5)}" y="60" width="${x(sc[1] + 0.5) - x(sc[0] - 0.5)}" height="460" fill="#ffb224" fill-opacity=".08"/>` : ""}
    <path d="${d}" fill="none" stroke="#ff3355" stroke-width="3" stroke-linejoin="round"/>`;
}
