// Plain-English definitions. In Beginner mode, known terms in any text get a
// dotted underline and a tooltip (hover, or focus with the keyboard).

import { state } from "./state.js";

export const TERMS = {
  "undercut": "Pitting before the car ahead so your fresh tyres gain enough time to come out in front of it.",
  "overcut": "Staying out longer than the car ahead and gaining time while it is on cold new tyres or in traffic.",
  "degradation": "How much slower tyres get as they wear. Measured in seconds lost per lap of tyre age.",
  "pit loss": "Total time lost by stopping: driving through the pit lane plus the stop itself, compared with staying on track.",
  "pit window": "The range of laps where stopping keeps a plan close to its best possible time.",
  "delta": "A time difference. Negative usually means faster.",
  "stint": "The laps driven on one set of tyres, between two pit stops.",
  "safety car": "A car that leads the field slowly after an incident. Everyone bunches up, so a pit stop costs about half the usual time.",
  "VSC": "Virtual safety car: everyone must drive slowly but keep their gaps. A stop is cheaper, though less so than under a full safety car.",
  "SC": "Safety car: the field follows it slowly and bunches up, so pitting costs about half the usual time.",
  "compound": "The tyre type: soft (fastest, wears quickly), medium, or hard (slowest, lasts longest).",
  "Monte Carlo": "Running the race hundreds of times with small random differences and counting how often each outcome happens.",
  "RMSE": "Root mean square error: a typical size of the model's mistakes, in seconds.",
};

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pattern = new RegExp(`\\b(${Object.keys(TERMS).sort((a, b) => b.length - a.length).map((t) => t.replace(/ /g, "\\s")).join("|")})\\b`, "gi");

/** Escape text and, in Beginner mode, wrap glossary terms (first use of each only). */
export function gloss(text) {
  const safe = esc(text);
  if (state.mode !== "beginner") return safe;
  const seen = new Set();
  return safe.replace(pattern, (m) => {
    const key = Object.keys(TERMS).find((k) => k.toLowerCase() === m.toLowerCase().replace(/\s+/g, " "));
    if (!key || seen.has(key)) return m;
    seen.add(key);
    return `<abbr class="g" tabindex="0" data-term="${esc(key)}">${m}</abbr>`;
  });
}

export { esc };
