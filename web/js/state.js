// Tiny shared state: the current race, view and Beginner/Expert mode.
// Views read it; anything that changes it notifies subscribers.

const listeners = new Set();
let mode = "beginner";
try { mode = localStorage.getItem("lapzero.mode") || "beginner"; } catch { /* private mode */ }

export const state = {
  year: 0, round: 1, view: "home", params: {}, mode,
  schedule: [], race: null, config: null,
};

export function setMode(m) {
  state.mode = m;
  try { localStorage.setItem("lapzero.mode", m); } catch { /* ignore */ }
  document.body.classList.toggle("expert", m === "expert");
  listeners.forEach((fn) => fn("mode"));
}

export function onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }

/** Pick the Beginner or Expert variant of a {beginner, expert} message. */
export const say = (msg) => (msg ? msg[state.mode] ?? msg.expert ?? "" : "");

// ------------------------------------------------------------------ race helpers
/** Index the columnar laps once: byLap[lap] = [{driver, ...}] sorted by road order. */
export function indexRace(race) {
  if (race._byLap) return race;
  const L = race.laps, n = L.driver.length, byLap = {}, byDriver = {};
  for (let i = 0; i < n; i++) {
    const row = { driver: L.driver[i], lap: L.lap[i], time: L.time_s[i], end: L.end_time_s[i], compound: L.compound[i],
      age: L.tyre_age[i], stint: L.stint[i], pitIn: L.pit_in[i], pitOut: L.pit_out[i], position: L.position[i] };
    (byLap[row.lap] ||= []).push(row);
    (byDriver[row.driver] ||= []).push(row);
  }
  for (const k in byLap) byLap[k].sort((a, b) => a.end - b.end);
  for (const k in byDriver) byDriver[k].sort((a, b) => a.lap - b.lap);
  race._byLap = byLap;
  race._byDriver = byDriver;
  race._info = Object.fromEntries(race.drivers.map((d) => [d.code, d]));
  race._lastLap = Math.max(...Object.keys(byLap).map(Number));
  return race;
}

export function leaderboard(race, lap) {
  const rows = race._byLap[lap] || [];
  const lead = rows[0]?.end ?? 0;
  return rows.map((r, i) => ({ ...r, pos: i + 1, gap: r.end - lead, interval: i ? r.end - rows[i - 1].end : 0,
    team: race._info[r.driver]?.team, color: race._info[r.driver]?.color }));
}
