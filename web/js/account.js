// Who is signed in, and whether they have Pro. The server decides (and enforces)
// Pro on every request; this file only shapes the page around the answer.

import { clearCache, get } from "./api.js";
import { esc } from "./glossary.js";

let me = { signed_in: false, pro: false, billing_ready: false, prices: { month: 4.99, year: 49 } };

export const account = () => me;

/** Ask the server who we are; updates the header link. */
export async function refreshMe() {
  try { me = await get("/api/me", {}, { fresh: true }); } catch { /* offline: keep the last answer */ }
  paintHeader();
  return me;
}

/** Call after sign-in, sign-out or an upgrade: cached Pro answers are now stale. */
export async function accountChanged() {
  clearCache();
  return refreshMe();
}

function paintHeader() {
  const a = document.getElementById("acct");
  if (!a) return;
  a.textContent = me.signed_in ? (me.pro ? "Pro" : "Account") : "Sign in";
  a.classList.toggle("is-pro", !!me.pro);
  a.setAttribute("aria-label", me.signed_in ? `Account: ${me.email}${me.pro ? ", Pro" : ""}` : "Sign in or create an account");
}

export const price = (interval) => `$${(me.prices?.[interval] ?? (interval === "year" ? 49 : 4.99)).toFixed(2)}`;

/** The card shown in place of a Pro feature. ``what`` names it, ``why`` says what you'd get. */
export function paywall(what, why) {
  const next = encodeURIComponent(location.hash || "#/");
  return `<section class="panel gate" aria-label="${esc(what)} is part of Pro">
    <span class="gate-tag">PRO</span>
    <h2 class="gate-title">${esc(what)}</h2>
    <p>${esc(why)}</p>
    <div class="row">
      <a class="btn primary" href="#/pro?next=${next}">Get Pro · ${price("month")}/month</a>
      ${me.signed_in ? "" : `<a href="#/account?next=${next}">Already Pro? Sign in</a>`}
    </div></section>`;
}

/** True if an API error means "this needs Pro". */
export const needsPro = (e) => e && (e.code === "pro_required" || e.status === 402);
