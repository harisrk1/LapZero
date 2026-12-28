// Terms, refunds and privacy. Plain English, kept short. The operator's name and a
// contact email come from the server's settings (LAPZERO_OPERATOR, LAPZERO_CONTACT_EMAIL).

import { esc } from "../glossary.js";
import { state } from "../state.js";

export async function render(main) {
  const cfg = state.config || {};
  const who = cfg.operator ? esc(cfg.operator) : "the person who runs this copy of Lap Zero";
  const mail = cfg.contact_email
    ? `<a href="mailto:${esc(cfg.contact_email)}">${esc(cfg.contact_email)}</a>`
    : "the contact address published with this site";
  main.innerHTML = `
  <article class="legal">
    <h1>Terms, refunds and privacy</h1>
    <p class="dim">Lap Zero is run by ${who}. Questions, refunds, password resets and deletion requests: ${mail}.</p>

    <h2>What Lap Zero is</h2>
    <p>A strategy analysis tool. Every call, verdict, grade, what-if and prediction is a <b>model estimate</b> built from public timing data. None of it is a fact about any team, driver or person, and none of it is advice to bet on anything. The demo season's drivers, teams and races are simulated.</p>
    <p>Lap Zero is unofficial and not associated in any way with the Formula 1 companies. F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP, GRAND PRIX and related marks are trade marks of Formula One Licensing B.V.</p>

    <h2>Lap Zero Pro</h2>
    <ul>
      <li>Pro is a subscription, billed monthly or yearly in US dollars through Stripe, and renews automatically until you cancel.</li>
      <li>Cancel any time from <a href="#/account">your account</a> → Manage billing. Pro stays on until the end of the period you've paid for, and you won't be charged again.</li>
      <li><b>Refunds:</b> if you were charged by mistake, or Pro didn't work for you, email us within 14 days of the charge for a full refund.</li>
      <li>We may change Pro's features or price. A price change applies from your next renewal, and we'll tell you before it does.</li>
    </ul>

    <h2>Using Lap Zero</h2>
    <ul>
      <li>One account per person. Keep your password to yourself; you're responsible for what happens on your account.</li>
      <li>Don't try to break, overload or get around the site's limits, or resell its output as your own service.</li>
      <li>The site is provided as it is. We work to keep it accurate and running, but can't promise it will always be either.</li>
    </ul>

    <h2>Privacy</h2>
    <ul>
      <li><b>What we keep:</b> your email address, a scrambled (hashed) form of your password that can't be turned back into it, and, if you subscribe, your Stripe customer number and subscription status.</li>
      <li><b>What we don't:</b> your card details (only Stripe sees them), your name, your location, or any tracking. There are no ads and no analytics.</li>
      <li><b>Cookies:</b> one sign-in cookie, only after you sign in, needed for your account to work. Your Beginner/Expert choice is kept in your own browser.</li>
      <li><b>Who else sees it:</b> Stripe, to take payments (<a href="https://stripe.com/privacy" rel="noopener">Stripe's privacy policy</a>), and our hosting provider, which stores the database.</li>
      <li><b>Your control:</b> delete your account any time from <a href="#/account">your account</a>. That removes your data straight away and cancels any subscription. Stripe keeps payment records it's legally required to keep.</li>
    </ul>
    <p class="note">Last updated ${esc(cfg.legal_updated || "2026-12-28")}.</p>
  </article>`;
}
