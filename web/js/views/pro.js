// Pro: what you get, what stays free, monthly or yearly, then Stripe Checkout.

import { post } from "../api.js";
import { price, refreshMe } from "../account.js";
import { errorBox } from "../app.js";

const FEATURES = [
  ["Monte Carlo what-ifs", "Re-run any change 200 times with random race noise and see the chance of every finishing position, not one answer."],
  ["Rival what-ifs", "Change a rival's strategy as well as your driver's: what if both had pitted under the safety car?"],
  ["Season verdict table", "Strategy time lost by every team across the season, with the best and worst calls of the year."],
  ["Strategy Report", "One printable page per race: the costliest calls, team grades, the biggest what-ifs and how accurate the model was."],
];
const FREE = ["Lap-by-lap Replay with the engineer's calls", "The Planner", "Single what-ifs", "Every race's verdicts",
  "Locked, fingerprinted predictions", "The full Accuracy Record, misses included"];

export async function render(main, { params }) {
  const me = await refreshMe();
  const save = Math.round((1 - (me.prices?.year ?? 49) / ((me.prices?.month ?? 4.99) * 12)) * 100);
  main.innerHTML = `
  <section class="pro-hero">
    <h1>Lap Zero <span>Pro</span></h1>
    <p>For when one answer isn't enough. Everything that judges a race stays free; Pro adds the tools that test those judgements harder.</p>
  </section>
  ${params.checkout === "cancelled" ? '<p class="note" role="status">Checkout cancelled. You haven\'t been charged.</p>' : ""}
  <div class="pro-grid">
    <section class="panel pro-plan">
      <span class="seg" role="radiogroup" aria-label="Billing period">
        <a href="#/pro" role="radio" data-i="month" aria-checked="true" aria-current="page">Monthly</a>
        <a href="#/pro" role="radio" data-i="year" aria-checked="false">Yearly · save ${save}%</a>
      </span>
      <p class="pro-price"><b id="amt" class="num">${price("month")}</b><span id="per">per month</span></p>
      <p class="note" id="bill">Billed monthly. Cancel any time from your account; Pro stays on until the period ends.</p>
      <div id="cta"></div>
      <div id="msg" aria-live="polite"></div>
      <p class="note">Payments are handled by Stripe. Lap Zero never sees your card number.
        <a href="#/legal">Terms, refunds and privacy</a>.</p>
    </section>
    <section class="panel">
      <h2>Pro adds</h2>
      <ul class="feat">${FEATURES.map(([t, d]) => `<li><b>${t}</b><span>${d}</span></li>`).join("")}</ul>
      <h2 style="margin-top:16px">Free, always</h2>
      <ul class="free">${FREE.map((f) => `<li>${f}</li>`).join("")}</ul>
    </section>
  </div>
  <p class="note" style="margin-top:12px">Pro currently runs on the demo season. Every grade and what-if is a model estimate, not a fact about any team.</p>`;

  const $ = (s) => main.querySelector(s);
  let interval = "month";
  function paint() {
    $("#amt").textContent = price(interval);
    $("#per").textContent = interval === "year" ? "per year" : "per month";
    $("#bill").textContent = interval === "year"
      ? "Billed once a year. Cancel any time; Pro stays on until the year ends."
      : "Billed monthly. Cancel any time from your account; Pro stays on until the period ends.";
    main.querySelectorAll("[data-i]").forEach((a) => {
      const on = a.dataset.i === interval;
      a.setAttribute("aria-checked", String(on));
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    const next = encodeURIComponent("#/pro");
    $("#cta").innerHTML = me.pro ? '<p class="chip good">You have Pro.</p> <a class="btn" href="#/account">Manage your plan</a>'
      : !me.billing_ready ? '<p class="note">Upgrades aren\'t switched on for this copy of Lap Zero yet.</p>'
      : !me.signed_in ? `<a class="btn primary" href="#/account?mode=signup&next=${next}">Create an account to continue</a>
                         <p class="note">Have one? <a href="#/account?next=${next}">Sign in</a>.</p>`
      : `<button class="btn primary" id="buy" type="button">Continue to payment</button>`;
    $("#buy")?.addEventListener("click", checkout);
  }
  async function checkout(e) {
    e.target.disabled = true;
    e.target.textContent = "Opening Stripe…";
    try { location.href = (await post("/api/billing/checkout", { interval })).url; }
    catch (err) { $("#msg").innerHTML = errorBox(err.message); e.target.disabled = false; e.target.textContent = "Continue to payment"; }
  }
  main.querySelectorAll("[data-i]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); interval = a.dataset.i; paint(); }));
  paint();
}
