// Account: sign in / create an account, then your plan, billing, sign-out and deletion.
// #/account?next=<hash> returns to the page you came from after signing in.

import { post } from "../api.js";
import { accountChanged, price, refreshMe } from "../account.js";
import { esc } from "../glossary.js";
import { errorBox } from "../app.js";

const MIN_PW = 10;

function safeNext(next) {
  // Only ever return to one of our own pages.
  return next && next.startsWith("#/") ? next : null;
}

/** Go to ``hash``, redrawing even when we're already there (sign-out on this page). */
function show(hash) {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = hash;
}

function date(unix) {
  return unix ? new Date(unix * 1000).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
}

export async function render(main, { params }) {
  let me = await refreshMe();
  const next = safeNext(params.next);

  // Back from Stripe Checkout: the webhook usually lands within seconds; ask Stripe
  // directly as a backup so the page never says "Free" right after paying.
  if (params.checkout === "success" && me.signed_in && !me.pro) {
    main.innerHTML = '<section class="panel"><h2>Finishing your upgrade</h2><p class="loading">Confirming the payment with Stripe…</p></section>';
    for (let i = 0; i < 6 && !me.pro; i++) {
      try { await post("/api/billing/sync", {}); } catch { /* keep trying */ }
      me = await accountChanged();
      if (!me.pro) await new Promise((r) => setTimeout(r, 1500));
    }
  }

  if (!me.signed_in) return signInForm(main, params.mode === "signup", next);
  draw(main, me, params);
}

function signInForm(main, signup, next) {
  main.innerHTML = `
  <div class="auth">
    <section class="panel auth-card">
      <span class="seg" role="group" aria-label="Sign in or create an account">
        <a href="#/account?mode=signin${next ? "&next=" + encodeURIComponent(next) : ""}" ${signup ? "" : 'aria-current="page"'}>Sign in</a>
        <a href="#/account?mode=signup${next ? "&next=" + encodeURIComponent(next) : ""}" ${signup ? 'aria-current="page"' : ""}>Create account</a>
      </span>
      <h1 class="auth-title">${signup ? "Create your Lap Zero account" : "Sign in to Lap Zero"}</h1>
      <form id="auth" class="grid" novalidate>
        <label class="field"><span class="label">Email</span>
          <input id="email" type="email" autocomplete="email" required maxlength="254"></label>
        <label class="field"><span class="label">Password</span>
          <input id="pw" type="password" autocomplete="${signup ? "new-password" : "current-password"}" required minlength="${signup ? MIN_PW : 1}" maxlength="256">
          ${signup ? `<span class="note">At least ${MIN_PW} characters. A short sentence works well.</span>` : ""}</label>
        <div id="msg" aria-live="polite"></div>
        <button class="btn primary" type="submit">${signup ? "Create account" : "Sign in"}</button>
        ${signup ? '<p class="note">By creating an account you agree to the <a href="#/legal">terms and privacy notice</a>.</p>'
                 : '<p class="note">Forgot your password? Email the address on the <a href="#/legal">terms page</a> from your account\'s email and we\'ll reset it.</p>'}
      </form>
    </section>
    <section class="auth-side">
      <h2 class="label">Free, always</h2>
      <p>Replay, the Planner, single what-ifs, race verdicts, the locked predictions and the full Accuracy Record. No account needed.</p>
      <h2 class="label">Pro · ${price("month")}/month</h2>
      <p>Monte Carlo what-ifs, rival what-ifs, the season verdict table and the printable Strategy Report. <a href="#/pro">See Pro</a></p>
    </section>
  </div>`;
  const $ = (s) => main.querySelector(s);
  $("#email").focus();
  $("#auth").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = $("#email").value.trim(), password = $("#pw").value;
    if (!email || !password) { $("#msg").innerHTML = errorBox("Enter your email and a password."); return; }
    if (signup && password.length < MIN_PW) { $("#msg").innerHTML = errorBox(`Use a password of at least ${MIN_PW} characters.`); return; }
    const btn = $("#auth button[type=submit]");
    btn.disabled = true;
    try {
      await post(signup ? "/api/account/signup" : "/api/account/login", { email, password });
      await accountChanged();
      show(next || "#/account");
    } catch (err) {
      $("#msg").innerHTML = errorBox(err.message);
      btn.disabled = false;
    }
  });
}

function draw(main, me, params) {
  const sub = me.subscription || {};
  const plan = me.pro
    ? (me.complimentary ? "Pro (complimentary)" : `Pro · ${sub.interval === "year" ? "yearly" : "monthly"}`)
    : "Free";
  const status = !me.pro ? "" : me.complimentary ? "Given by the Lap Zero team."
    : sub.status === "past_due" ? "Your last payment failed. Update your card in billing to keep Pro."
    : sub.cancel_at_period_end ? `Cancelled. Pro stays on until ${date(sub.period_end)}.`
    : sub.period_end ? `Renews on ${date(sub.period_end)}.` : "";
  main.innerHTML = `
  <div class="grid two">
    <section class="panel">
      <h2>Your account</h2>
      ${params.checkout === "success" && me.pro ? '<p class="chip good">Payment confirmed. Welcome to Pro.</p>' : ""}
      ${params.checkout === "success" && !me.pro ? errorBox("Stripe hasn't confirmed the payment yet. Refresh in a minute; if it still says Free, contact us and we'll sort it out.") : ""}
      <div class="kv">
        <div><span class="label">Email</span><b>${esc(me.email)}</b></div>
        <div><span class="label">Plan</span><b>${plan}</b></div>
      </div>
      ${status ? `<p class="note">${esc(status)}</p>` : ""}
      <div class="row" style="margin-top:12px">
        ${me.pro ? "" : `<a class="btn primary" href="#/pro">Upgrade to Pro · ${price("month")}/month</a>`}
        ${sub.has_billing ? '<button class="btn" id="portal" type="button">Manage billing</button>' : ""}
      </div>
      <div id="msg" aria-live="polite"></div>
    </section>
    <section class="panel">
      <h2>Sign-in and privacy</h2>
      <div class="row">
        <button class="btn" id="out" type="button">Sign out</button>
        <button class="btn" id="outall" type="button">Sign out on every device</button>
      </div>
      <details style="margin-top:14px"><summary>Change password</summary>
        <form id="pwf" class="grid" style="margin-top:10px">
          <label class="field"><span class="label">Current password</span>
            <input id="pwcur" type="password" autocomplete="current-password" required></label>
          <label class="field"><span class="label">New password</span>
            <input id="pwnew" type="password" autocomplete="new-password" required minlength="${MIN_PW}" maxlength="256">
            <span class="note">At least ${MIN_PW} characters. Other devices will be signed out.</span></label>
          <button class="btn" type="submit">Change password</button>
        </form></details>
      <details style="margin-top:10px"><summary>Delete my account</summary>
        <form id="del" class="grid" style="margin-top:10px">
          <p class="note">This deletes your account and cancels any subscription straight away. It can't be undone.</p>
          <label class="field"><span class="label">Confirm with your password</span>
            <input id="delpw" type="password" autocomplete="current-password" required></label>
          <button class="btn" type="submit">Delete my account</button>
        </form></details>
    </section>
  </div>`;
  const $ = (s) => main.querySelector(s);
  const fail = (err) => { $("#msg").innerHTML = errorBox(err.message); };
  $("#portal")?.addEventListener("click", async (e) => {
    e.target.disabled = true;
    try { location.href = (await post("/api/billing/portal", {})).url; } catch (err) { fail(err); e.target.disabled = false; }
  });
  const signOut = async (path) => {
    try { await post(path, {}); await accountChanged(); show("#/account"); } catch (err) { fail(err); }
  };
  $("#out").addEventListener("click", () => signOut("/api/account/logout"));
  $("#outall").addEventListener("click", () => signOut("/api/account/logout-all"));
  $("#pwf").addEventListener("submit", async (e) => {
    e.preventDefault();
    if ($("#pwnew").value.length < MIN_PW) { fail({ message: `Use a password of at least ${MIN_PW} characters.` }); return; }
    try {
      await post("/api/account/password", { current: $("#pwcur").value, new: $("#pwnew").value });
      $("#pwf").reset();
      $("#msg").innerHTML = '<p class="chip good" role="status">Password changed. Other devices are signed out.</p>';
    } catch (err) { fail(err); }
  });
  $("#del").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await post("/api/account/delete", { password: $("#delpw").value });
      await accountChanged();
      show("#/");
    } catch (err) { fail(err); }
  });

}
