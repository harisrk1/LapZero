// Verdicts: per-race grade cards by team, or the season table.

import { get } from "../api.js";
import { account, needsPro, paywall, refreshMe } from "../account.js";
import { esc, gloss } from "../glossary.js";
import { href } from "../router.js";
import { say } from "../state.js";

const TAG = { "Masterstroke": "good", "Gamble paid off": "good", "Textbook": "good", "Costly": "bad", "Missed SC window": "bad" };

function verdictRow(v, year, round) {
  const alt = v.best_alternative;
  return `<li style="margin:8px 0;list-style:none">
    <div class="row"><span class="grade g-${v.grade}" style="font-size:20px;min-width:30px">${v.grade}</span>
      <b class="num">${v.driver}</b> <span>${esc(v.decision)}</span></div>
    <div class="row" style="margin:4px 0">${v.tags.map((t) => `<span class="chip ${TAG[t] || ""}">${t}</span>`).join("")}
      <span class="chip">${v.confidence} confidence${v.confidence_share != null ? ` (${Math.round(v.confidence_share * 100)}% of runs)` : ""}</span>
      <span class="chip">call then: ${esc(v.call_at_time.action || "–")}</span></div>
    <div>${gloss(say(v.radio))}</div>
    <div class="row" style="margin-top:4px">${alt && v.cost_s > 0 ? `<a href="${href("whatif", year, round, { driver: v.driver, change: alt.change })}">Try the alternative</a>` : ""}
      <button class="btn" type="button" data-share="${v.driver}|${v.lap}" style="padding:2px 8px;font-size:12px">Share card</button></div>
  </li>`;
}

export async function render(main, { year, round, params }) {
  const season = params.view === "season";
  main.innerHTML = `<div class="row" style="margin-bottom:10px">
      <span class="seg" role="group" aria-label="Verdicts view">
        <a href="${href("verdicts", year, round)}" ${season ? "" : 'aria-current="page"'}>This race</a>
        <a href="${href("verdicts", year, round, { view: "season" })}" ${season ? 'aria-current="page"' : ""}>Season table</a>
      </span>
      <span class="note">Every grade is a model estimate from public timing data, not a judgement of a team's competence.</span></div><div id="v"></div>`;
  const box = main.querySelector("#v");

  if (season) {
    let s;
    try {
      await refreshMe();
      if (!account().pro) throw Object.assign(new Error("Pro"), { code: "pro_required" });   // the server checks again
      s = await get("/api/verdicts/season", { year });
    } catch (e) {
      if (!needsPro(e)) throw e;
      box.innerHTML = paywall("Season verdict table", "Strategy time lost by every team across the season, with the best and worst calls of the year. Each race's own verdicts stay free.");
      return;
    }
    box.innerHTML = `<div class="grid two">
      <section class="panel"><h2>Strategy time lost, by team</h2><div class="scroll-x"><table>
        <thead><tr><th>Team</th><th class="r">Races</th><th class="r">Decisions</th><th class="r">Time lost</th><th class="r">Grade</th></tr></thead>
        <tbody>${s.table.map((t) => `<tr><td>${esc(t.team)}</td><td class="r num">${t.races}</td><td class="r num">${t.decisions}</td><td class="r num">${t.cost_s.toFixed(1)}s</td><td class="r"><span class="grade g-${t.grade}" style="font-size:16px">${t.grade}</span></td></tr>`).join("")}</tbody></table></div></section>
      <section class="panel"><h2>Worst calls of the season</h2><ul style="padding:0">${s.worst_calls.map((v) => `<li style="list-style:none;margin:8px 0"><span class="grade g-${v.grade}" style="font-size:18px">${v.grade}</span> <b>${v.driver}</b> · ${esc(v.event)} · ${gloss(say(v.radio))}</li>`).join("")}</ul>
        <h2 style="margin-top:14px">Best calls</h2><ul style="padding:0">${s.best_calls.map((v) => `<li style="list-style:none;margin:8px 0"><span class="grade g-${v.grade}" style="font-size:18px">${v.grade}</span> <b>${v.driver}</b> · ${esc(v.event)} · ${v.tags.join(", ")}</li>`).join("") || '<li class="note" style="list-style:none">No calls went against the model and still won out.</li>'}</ul></section></div>`;
    return;
  }

  const rv = await get("/api/verdicts", { year, round });
  const all = rv.verdicts;
  box.innerHTML = `
    <div class="grid two">
      <section class="panel wrong"><h2>Three costliest calls</h2><ul style="padding:0;margin:0">${rv.worst.map((v) => verdictRow(v, year, round)).join("")}</ul></section>
      <section class="panel"><h2>Best calls</h2><ul style="padding:0;margin:0">${rv.best.map((v) => verdictRow(v, year, round)).join("") || '<li class="note" style="list-style:none">None stood out.</li>'}</ul></section>
    </div>
    <h2 class="label" style="margin:16px 0 8px">Every team</h2>
    <div class="cards">${rv.teams.map((t) => `
      <section class="panel"><header><h2>${esc(t.team)}</h2><span class="grade g-${t.grade}">${t.grade}</span></header>
        <p class="dim">${t.cost_s.toFixed(1)}s lost over ${t.decisions} decision${t.decisions === 1 ? "" : "s"}</p>
        <ul style="padding:0;margin:0">${t.verdicts.map((v) => verdictRow(v, year, round)).join("")}</ul></section>`).join("")}</div>`;
  box.addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-share]");
    if (!b) return;
    const [d, lap] = b.dataset.share.split("|");
    const v = all.find((x) => x.driver === d && String(x.lap) === lap);
    const { shareCard } = await import("../cards.js");
    shareCard({ kind: "VERDICT", title: `${rv.event} · ${v.driver}`, grade: v.grade, headline: say(v.radio),
      stats: [["Cost", `${v.cost_s.toFixed(1)}s`], ["Confidence", v.confidence], ["Call then", v.call_at_time.action || "–"]],
      footer: "Model estimate, not a judgement of the team." });
  });
}
