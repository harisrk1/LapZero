// Lap Zero app shell: pickers, tabs, mode toggle, routing, glossary tooltips.

import { get } from "./api.js";
import { TERMS } from "./glossary.js";
import { hideTip, showTip } from "./charts.js";
import { go, NO_RACE, parse } from "./router.js";
import { refreshMe } from "./account.js";
import { mountNotes } from "./notes.js";
import { indexRace, onChange, setMode, state } from "./state.js";

const main = document.getElementById("main");
let cleanup = null;
let renderId = 0;

const loaders = {
  home: () => import("./views/home.js"), replay: () => import("./views/replay.js"),
  planner: () => import("./views/planner.js"), whatif: () => import("./views/whatif.js"),
  verdicts: () => import("./views/verdicts.js"), predictions: () => import("./views/predictions.js"),
  accuracy: () => import("./views/accuracy.js"), model: () => import("./views/model.js"),
  about: () => import("./views/about.js"), report: () => import("./views/report.js"),
  account: () => import("./views/account.js"), pro: () => import("./views/pro.js"),
  legal: () => import("./views/legal.js"), notes: () => import("./views/notes.js"),
};
const NEEDS_RACE = new Set(["replay", "planner", "whatif", "model"]);

export function errorBox(message) {
  return `<div class="error" role="alert">${String(message).replace(/[<>&]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" }[c]))}</div>`;
}

async function loadSchedule(year) {
  const s = await get("/api/schedule", { year });
  state.schedule = s.races;
  const sel = document.getElementById("round");
  sel.innerHTML = s.races.map((r) => `<option value="${r.round}">R${r.round} · ${r.event}${r.published ? "" : " (not published)"}</option>`).join("");
}

async function render() {
  const id = ++renderId;
  const route = parse();
  if (cleanup) { cleanup(); cleanup = null; }
  hideTip();
  if (route.year !== null && route.year !== state.year) {
    state.year = route.year;
    document.getElementById("year").value = String(state.year);
    await loadSchedule(state.year).catch(() => {});
  }
  if (route.round !== null) state.round = route.round;
  else if (!state.schedule.some((r) => r.round === state.round)) state.round = state.schedule[0]?.round ?? 1;
  document.getElementById("round").value = String(state.round);
  state.view = route.view;
  document.documentElement.classList.toggle("landing", route.view === "home");
  state.params = route.params;
  document.querySelectorAll(".tabs a").forEach((a) => {
    const tab = a.dataset.tab;
    a.href = tab === "about" ? "#/about" : `#/${tab}/${state.year}${["accuracy"].includes(tab) ? "" : "/" + state.round}`;
    if (tab === route.view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  // App tabs get placeholder panels while loading; the 3D front page draws its own first screen.
  main.innerHTML = route.view === "home" ? '<p class="sr" aria-live="polite">Loading…</p>'
    : '<div class="skel" aria-hidden="true"><i></i><i></i><i></i><i></i></div><p class="sr" aria-live="polite">Loading…</p>';
  try {
    if (NEEDS_RACE.has(route.view)) {
      const race = await get("/api/race", { year: state.year, round: state.round });
      state.race = indexRace(race);
    }
    const mod = await loaders[route.view]();
    if (id !== renderId) return;
    main.innerHTML = "";
    cleanup = (await mod.render(main, { year: state.year, round: state.round, params: route.params, race: state.race })) || null;
    const TITLES = { home: "race strategy, judged", pro: "Pro", legal: "Terms and privacy", report: "Strategy Report", notes: "Preview notes" };
    document.title = `Lap Zero · ${TITLES[route.view] || route.view[0].toUpperCase() + route.view.slice(1)}`;
    window.dispatchEvent(new Event("lapzero:rendered"));
  } catch (e) {
    if (id === renderId) main.innerHTML = errorBox(e.message || e);
  }
}

async function boot() {
  setMode(state.mode);
  document.querySelectorAll(".mode button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode));
    b.addEventListener("click", () => {
      setMode(b.dataset.mode);
      document.querySelectorAll(".mode button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    });
  });
  onChange((what) => { if (what === "mode") render(); });

  try { state.config = await get("/api/config"); } catch { state.config = { default_year: 0 }; }
  refreshMe();                       // fills the header's Sign in / Account / Pro link
  if (state.config.private) mountNotes();   // private preview: the owner's Note button
  const route = parse();
  state.year = route.year ?? state.config.default_year ?? 0;
  const yearSel = document.getElementById("year");
  const years = [0, ...Array.from({ length: new Date().getFullYear() - 2017 }, (_, i) => new Date().getFullYear() - i)];
  yearSel.innerHTML = years.map((y) => `<option value="${y}">${y === 0 ? "Demo season" : y}</option>`).join("");
  yearSel.value = String(state.year);
  try { await loadSchedule(state.year); } catch (e) { main.innerHTML = errorBox(e.message); }

  yearSel.addEventListener("change", async () => {
    state.year = +yearSel.value;
    try { await loadSchedule(state.year); } catch (e) { main.innerHTML = errorBox(e.message); return; }
    state.round = state.schedule[0]?.round ?? 1;
    go(NO_RACE.has(state.view) ? "replay" : state.view, state.year, state.round, {});
  });
  document.getElementById("round").addEventListener("change", (e) => {
    state.round = +e.target.value;
    go(NO_RACE.has(state.view) ? "replay" : state.view, state.year, state.round, {});
  });

  // Glossary tooltips (Beginner mode): hover or keyboard focus.
  const showTerm = (e) => {
    const a = e.target.closest?.("abbr.g");
    if (!a) return;
    const r = a.getBoundingClientRect();
    showTip(`<b>${a.dataset.term}</b><br>${TERMS[a.dataset.term] || ""}`, r.left, r.bottom);
  };
  document.addEventListener("pointerover", showTerm);
  document.addEventListener("focusin", showTerm);
  document.addEventListener("pointerout", (e) => { if (e.target.closest?.("abbr.g")) hideTip(); });
  document.addEventListener("focusout", (e) => { if (e.target.closest?.("abbr.g")) hideTip(); });

  window.addEventListener("hashchange", render);

  // Smooth page-to-page transitions (View Transitions API), skipped for reduced motion.
  document.addEventListener("click", (e) => {
    const a = e.target.closest?.('a[href^="#/"]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (!document.startViewTransition || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const target = a.getAttribute("href");
    if (target === location.hash) return;
    // Only the front page <-> app crossing gets a transition; tab switches stay instant.
    const isHome = (h) => !h || h === "#/" || h === "#";
    if (isHome(location.hash) === isHome(target.split("?")[0])) return;
    e.preventDefault();
    document.startViewTransition(() => new Promise((done) => {
      const finish = () => { clearTimeout(timer); done(); };
      const timer = setTimeout(finish, 1200);
      window.addEventListener("lapzero:rendered", finish, { once: true });
      location.hash = target;
    }));
  });
  let rt;
  window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => window.dispatchEvent(new Event("lapzero:resize")), 150); });
  render();
}

boot();
