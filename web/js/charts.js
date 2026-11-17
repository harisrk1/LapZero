// Hand-written SVG charts (no chart library).
// Rules: one y-axis per chart, hover tooltips everywhere, compounds shown by
// letter as well as colour, recessive grids, direct labels only where useful.

export const COMPOUND = { SOFT: "#ff4b4b", MEDIUM: "#ffd23f", HARD: "#e8e8e8", INTERMEDIATE: "#39b54a", WET: "#3d7cff", UNKNOWN: "#7d8996" };
export const LETTER = { SOFT: "S", MEDIUM: "M", HARD: "H", INTERMEDIATE: "I", WET: "W", UNKNOWN: "?" };

const NS = "http://www.w3.org/2000/svg";
const tip = () => document.getElementById("tooltip");

function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

export function showTip(html, x, y) {
  const t = tip();
  if (!t) return;
  t.innerHTML = html;
  t.hidden = false;
  const r = t.getBoundingClientRect();
  const left = Math.min(x + 14, window.innerWidth - r.width - 8);
  const top = y + 14 + r.height > window.innerHeight ? y - r.height - 10 : y + 14;
  t.style.left = `${Math.max(8, left)}px`;
  t.style.top = `${Math.max(8, top)}px`;
}
export function hideTip() { const t = tip(); if (t) t.hidden = true; }

function linear([d0, d1], [r0, r1]) {
  const k = d1 === d0 ? 0 : (r1 - r0) / (d1 - d0);
  const f = (v) => r0 + (v - d0) * k;
  f.invert = (p) => (k === 0 ? d0 : d0 + (p - r0) / k);
  return f;
}

function ticks(lo, hi, n = 5) {
  const span = hi - lo || 1;
  const step0 = span / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) || step0;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

function frame(container, height, margin) {
  container.innerHTML = "";
  container.classList.add("chart");
  const width = Math.max(300, Math.round(container.clientWidth || 600));
  const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" }, container);
  return { svg, width, height, inner: { x0: margin.l, x1: width - margin.r, y0: margin.t, y1: height - margin.b } };
}

function drawAxes(svg, inner, x, y, xd, yd, { xLabel, yLabel, yFmt = (v) => v, xFmt = (v) => v }) {
  const g = el("g", { class: "grid" }, svg);
  const ax = el("g", { class: "axis" }, svg);
  for (const v of ticks(yd[0], yd[1])) {
    el("line", { x1: inner.x0, x2: inner.x1, y1: y(v), y2: y(v) }, g);
    const t = el("text", { x: inner.x0 - 6, y: y(v) + 3, "text-anchor": "end" }, ax);
    t.textContent = yFmt(v);
  }
  for (const v of ticks(xd[0], xd[1], Math.max(3, Math.floor((inner.x1 - inner.x0) / 70)))) {
    const t = el("text", { x: x(v), y: inner.y1 + 14, "text-anchor": "middle" }, ax);
    t.textContent = xFmt(v);
  }
  el("path", { d: `M${inner.x0},${inner.y1}H${inner.x1}` }, ax);
  if (yLabel) { const t = el("text", { class: "ytitle", x: inner.x0, y: inner.y0 - 6 }, svg); t.textContent = yLabel; }
  if (xLabel) { const t = el("text", { class: "xtitle", x: inner.x1, y: inner.y1 + 26, "text-anchor": "end" }, svg); t.textContent = xLabel; }
}

function shadeBands(svg, inner, x, bands = []) {
  for (const [a, b, label] of bands) {
    const r = el("rect", { class: "sc", x: x(a - 0.5), y: inner.y0, width: Math.max(1, x(b + 0.5) - x(a - 0.5)), height: inner.y1 - inner.y0 }, svg);
    const t = el("title", {}, r); t.textContent = label || "Safety car";
  }
}

/** Contiguous runs of SC/VSC laps -> [[from, to, label]]. */
export function scBands(trackStatus) {
  const laps = Object.entries(trackStatus || {}).filter(([, s]) => ["SC", "VSC", "RED"].includes(s)).map(([l, s]) => [+l, s]).sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const [lap, s] of laps) {
    const last = out[out.length - 1];
    if (last && last[1] === lap - 1 && last[2] === s) last[1] = lap; else out.push([lap, lap, s]);
  }
  return out.map(([a, b, s]) => [a, b, s === "SC" ? "Safety car" : s === "VSC" ? "Virtual safety car" : "Red flag"]);
}

/**
 * Line/scatter chart.
 * series: [{name, color, points: [[x, y, extra?]], dash?, dots?, width?}]
 */
export function lineChart(container, { series, height = 220, xLabel, yLabel, yDomain, xDomain, cursor, bands, yFmt, xFmt, tipFmt, onPick, zeroLine }) {
  const margin = { l: 46, r: 12, t: 18, b: 32 };
  const { svg, inner } = frame(container, height, margin);
  const all = series.flatMap((s) => s.points).filter((p) => Number.isFinite(p[1]));
  if (!all.length) { container.innerHTML = '<p class="note">No data for this chart.</p>'; return; }
  const xd = xDomain || [Math.min(...all.map((p) => p[0])), Math.max(...all.map((p) => p[0]))];
  let yd = yDomain || [Math.min(...all.map((p) => p[1])), Math.max(...all.map((p) => p[1]))];
  if (!yDomain) { const pad = (yd[1] - yd[0]) * 0.08 || 0.5; yd = [yd[0] - pad, yd[1] + pad]; }
  const x = linear(xd, [inner.x0, inner.x1]);
  const y = linear(yd, [inner.y1, inner.y0]);
  shadeBands(svg, inner, x, bands);
  drawAxes(svg, inner, x, y, xd, yd, { xLabel, yLabel, yFmt, xFmt });
  if (zeroLine && yd[0] < 0 && yd[1] > 0) el("line", { x1: inner.x0, x2: inner.x1, y1: y(0), y2: y(0), stroke: "#3a4552", "stroke-dasharray": "3 3" }, svg);
  const clampY = (v) => Math.max(yd[0], Math.min(yd[1], v));
  for (const s of series) {
    const pts = s.points.filter((p) => Number.isFinite(p[1]));
    if (s.dots) {
      const g = el("g", {}, svg);
      for (const p of pts) el("circle", { cx: x(p[0]), cy: y(clampY(p[1])), r: s.r || 2.2, fill: p[2]?.color || s.color, "fill-opacity": s.opacity ?? 0.6 }, g);
    } else {
      const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(clampY(p[1])).toFixed(1)}`).join("");
      el("path", { d, fill: "none", stroke: s.color, "stroke-width": s.width || 1.6, "stroke-dasharray": s.dash || "", "stroke-linejoin": "round" }, svg);
    }
  }
  const cur = el("line", { class: "cursor", y1: inner.y0, y2: inner.y1, x1: -10, x2: -10 }, svg);
  if (cursor != null) { cur.setAttribute("x1", x(cursor)); cur.setAttribute("x2", x(cursor)); }
  const hover = el("line", { y1: inner.y0, y2: inner.y1, stroke: "#5b6775", "stroke-width": 1, visibility: "hidden" }, svg);
  const hit = el("rect", { x: inner.x0, y: inner.y0, width: inner.x1 - inner.x0, height: inner.y1 - inner.y0, fill: "transparent" }, svg);
  const lines = series.filter((s) => !s.dots);
  const toX = (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * svg.viewBox.baseVal.width;
    return x.invert(px);
  };
  hit.addEventListener("pointermove", (ev) => {
    const xv = toX(ev);
    const rows = [];
    for (const s of (lines.length ? lines : series)) {
      let best = null;
      for (const p of s.points) if (Number.isFinite(p[1]) && (!best || Math.abs(p[0] - xv) < Math.abs(best[0] - xv))) best = p;
      if (best) rows.push([s, best]);
    }
    if (!rows.length) return;
    const xv2 = rows[0][1][0];
    hover.setAttribute("x1", x(xv2)); hover.setAttribute("x2", x(xv2)); hover.setAttribute("visibility", "visible");
    const head = xFmt ? xFmt(xv2) : `Lap ${Math.round(xv2)}`;
    const body = rows.map(([s, p]) => tipFmt ? tipFmt(s, p) : `<span style="color:${s.color}">●</span> ${s.name}: <b class="num">${yFmt ? yFmt(p[1]) : (+p[1]).toFixed(2)}</b>`).join("<br>");
    showTip(`<div class="label">${head}</div>${body}`, ev.clientX, ev.clientY);
  });
  hit.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); hideTip(); });
  if (onPick) hit.addEventListener("click", (ev) => onPick(Math.round(toX(ev))));
}

/** Vertical bars (e.g. cost of stopping on each lap). bars: [{x, y, color, tip}] */
export function barChart(container, { bars, height = 200, xLabel, yLabel, yMax, cursor }) {
  const margin = { l: 40, r: 10, t: 18, b: 32 };
  const { svg, inner } = frame(container, height, margin);
  if (!bars.length) { container.innerHTML = '<p class="note">No data for this chart.</p>'; return; }
  const xs = bars.map((b) => b.x);
  const xd = [Math.min(...xs) - 0.5, Math.max(...xs) + 0.5];
  const yd = [0, yMax ?? Math.max(1, ...bars.map((b) => b.y))];
  const x = linear(xd, [inner.x0, inner.x1]);
  const y = linear(yd, [inner.y1, inner.y0]);
  drawAxes(svg, inner, x, y, [Math.min(...xs), Math.max(...xs)], yd, { xLabel, yLabel });
  const w = Math.max(1, (inner.x1 - inner.x0) / bars.length - 1);
  for (const b of bars) {
    const h = Math.max(1, inner.y1 - y(Math.min(b.y, yd[1])));
    const r = el("rect", { x: x(b.x) - w / 2, y: inner.y1 - h, width: w, height: h, fill: b.color || "#5aa9ff" }, svg);
    r.addEventListener("pointermove", (ev) => showTip(b.tip || `Lap ${b.x}: ${b.y.toFixed(2)}`, ev.clientX, ev.clientY));
    r.addEventListener("pointerleave", hideTip);
  }
  if (cursor != null) el("line", { class: "cursor", x1: x(cursor), x2: x(cursor), y1: inner.y0, y2: inner.y1 }, svg);
}

/**
 * Stint chart: one row per driver, a bar per stint coloured by compound with its
 * letter, SC/VSC shading and a lap cursor. Click a lap to jump there.
 * rows: [{label, color, stints: [{from, to, compound}], focus?}]
 */
export function stintChart(container, { rows, total, cursor, bands, onPick, onRow }) {
  const rowH = 15, margin = { l: 44, r: 10, t: 14, b: 28 };
  const height = margin.t + margin.b + rows.length * rowH;
  const { svg, inner } = frame(container, height, margin);
  const x = linear([0.5, total + 0.5], [inner.x0, inner.x1]);
  shadeBands(svg, inner, x, bands);
  const ax = el("g", { class: "axis" }, svg);
  for (const v of ticks(1, total, Math.max(3, Math.floor((inner.x1 - inner.x0) / 70)))) {
    const t = el("text", { x: x(v), y: inner.y1 + 14, "text-anchor": "middle" }, ax); t.textContent = v;
  }
  const xt = el("text", { class: "xtitle", x: inner.x1, y: inner.y1 + 26, "text-anchor": "end" }, svg); xt.textContent = "lap";
  rows.forEach((r, i) => {
    const yy = inner.y0 + i * rowH;
    const lab = el("text", { x: inner.x0 - 6, y: yy + rowH - 4, "text-anchor": "end", fill: r.focus ? "#fff" : "#9aa6b2", "font-size": 10.5, "font-family": "ui-monospace,monospace", "font-weight": r.focus ? 700 : 400, style: "cursor:pointer" }, svg);
    lab.textContent = r.label;
    if (onRow) lab.addEventListener("click", () => onRow(r.label));
    el("rect", { x: inner.x0 - 40, y: yy + 2, width: 3, height: rowH - 4, fill: r.color }, svg);
    for (const s of r.stints) {
      const x0 = x(s.from - 0.5), x1 = x(s.to + 0.5);
      const rect = el("rect", { x: x0, y: yy + 2, width: Math.max(1, x1 - x0 - 1), height: rowH - 4, rx: 2, fill: COMPOUND[s.compound] || COMPOUND.UNKNOWN, "fill-opacity": r.focus ? 1 : 0.78 }, svg);
      if (x1 - x0 > 14) {
        const t = el("text", { x: (x0 + x1) / 2, y: yy + rowH - 4.5, "text-anchor": "middle", "font-size": 9, "font-weight": 800, fill: "#111", "pointer-events": "none" }, svg);
        t.textContent = LETTER[s.compound] || "?";
      }
      rect.addEventListener("pointermove", (ev) => showTip(`<b>${r.label}</b> · ${s.compound.toLowerCase()} (${LETTER[s.compound] || "?"})<br>laps ${s.from}–${s.to} (${s.to - s.from + 1})`, ev.clientX, ev.clientY));
      rect.addEventListener("pointerleave", hideTip);
      if (onPick) rect.addEventListener("click", (ev) => {
        const r2 = svg.getBoundingClientRect();
        onPick(Math.max(1, Math.min(total, Math.round(x.invert(((ev.clientX - r2.left) / r2.width) * svg.viewBox.baseVal.width)))));
      });
    }
  });
  if (cursor != null) el("line", { class: "cursor", x1: x(cursor + 0.5), x2: x(cursor + 0.5), y1: inner.y0 - 4, y2: inner.y1 }, svg);
}

/** Horizontal stint bar for a plan (HTML, used in lists). */
export function planBar(stints, total) {
  return `<div class="stintbar" aria-label="${stints.map((s) => `${s.compound.toLowerCase()} laps ${s.from}-${s.to}`).join(", ")}">${stints.map((s) => {
    const left = ((s.from - 1) / total) * 100, w = ((s.to - s.from + 1) / total) * 100;
    return `<span class="s-${s.compound}" style="left:${left}%;width:${w}%">${w > 7 ? LETTER[s.compound] : ""}</span>`;
  }).join("")}</div>`;
}

/** Plan dict (compounds + stops) -> stints. */
export function planStints(plan, total) {
  const b = [0, ...plan.stops, total];
  return plan.compounds.map((c, i) => ({ compound: c, from: b[i] + 1, to: b[i + 1] }));
}

export function tyre(c, age) {
  return `<span class="tyre c-${c}" title="${(c || "unknown").toLowerCase()}">${LETTER[c] || "?"}</span>${age != null ? ` <span class="dim">${age}</span>` : ""}`;
}
