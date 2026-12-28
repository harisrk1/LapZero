# What's left for you

Decisions made (Nov 29, Dec 28): **Lap Zero Pro via Stripe** ($4.99/mo, $49/yr), **paid Render hosting**, **stay on the demo season**, **no name credit for now**,
**portfolio-style launch post** (`docs/LAUNCH_POST.md`). The scheduled real-data workflows
are switched off (manual-only) since there's no F1TV login.

## 1. Save the code to GitHub: DONE
Pushed to https://github.com/harisrk1/LapZero and the tests pass on GitHub Actions.

## 2. Go live with Lap Zero Pro (about 45 min, do it in this order)

**Before you start (please read):**
- **Stripe accounts are for adults:** you need to be 18 or over and have a bank account. If you aren't, a parent or guardian has to own the Stripe account.
- **Real race data probably can't be sold.** As far as we know, F1's terms only allow personal, non-commercial use of its timing data. Pro runs on the demo season until you've checked the licence.
- **Paste keys only into Stripe and Render**, never into chat, email or code.

**A. Stripe, in test mode first (no real money)**
1. Sign up at stripe.com. Keep the **Test mode** switch (top right) ON for now.
2. **Product catalogue → Add product**: name it "Lap Zero Pro". Add two recurring prices:
   $4.99 USD monthly and $49 USD yearly. Copy each **price ID** (`price_...`).
3. **Developers → API keys**: copy the **Secret key** (`sk_test_...`).
4. **Settings → Billing → Customer portal**: turn it on, and allow cancelling and switching between the two prices.
5. **Settings → Checkout and Payment Links**: turn on **"Limit customers to one subscription"**. With this on, a double click or a second tab can't charge someone twice.

**Your private link:** after step B, Render shows your address at the top of the service page
(like `https://lapzero.onrender.com`). That's your link. With `LAPZERO_SITE_PASSWORD` set, only
you can get past the lock screen.

**Reviewing it:** in private mode every page has an amber **Note** button (bottom right). Tap it on
anything you'd change and write what and how ("make the BOX call bigger on my phone"). Each note
remembers the page and your screen size. When you're done, open **All notes → Copy all for Claude**
and paste the list into this chat. Claude makes the changes and you clear the list.

**B. Render (paid, about $7/month plus $0.25 for the disk)**
1. render.com → sign in with GitHub → **New → Blueprint** → pick `LapZero` → **Apply**.
   It creates the `lapzero` service on the Starter plan with a 1 GB disk, and generates `LAPZERO_SECRET` for you.
2. When it asks for the blank settings (or later, under **Environment**), fill in:
   - `LAPZERO_SITE_PASSWORD`: **makes the site private to you.** Pick a long password only you know.
     Every page then shows a lock screen first; search engines won't list it. Delete this value
     when you're ready for the public.
   - `LAPZERO_PUBLIC_URL`: your site's address, e.g. `https://lapzero.onrender.com`
   - `LAPZERO_CONTACT_EMAIL`: an address you check, for refunds and password resets
   - `LAPZERO_OPERATOR`: your name (it appears on the terms page)
   - `STRIPE_SECRET_KEY`, `STRIPE_PRICE_MONTHLY`, `STRIPE_PRICE_YEARLY`: from step A
3. Leave `STRIPE_WEBHOOK_SECRET` until step C.

**C. Connect Stripe to the site**
1. Stripe → **Developers → Webhooks → Add endpoint**:
   URL `https://<your-site>/api/billing/webhook`. Select these events:
   `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`.
2. Copy the endpoint's **Signing secret** (`whsec_...`) into Render as `STRIPE_WEBHOOK_SECRET`, then save. Render redeploys on its own.

**Give yourself free Pro:** open the site, create your own account, then in Render open the
service's **Shell** tab and run `python -m lapzero.admin grant-pro your@email.com`.
(`stats` counts accounts; `reset-password someone@email.com` prints a new password when a customer asks you for one.)

**D. Test it end to end (still test mode)**
1. Open the site → **Pro** → create an account with a different email from yours → **Continue to payment**.
2. Pay with Stripe's test card `4242 4242 4242 4242`, any future date, any CVC.
3. You should land on Account showing **Pro · monthly**. Check that Monte Carlo works.
4. Click **Manage billing** → cancel. The account should say "Cancelled. Pro stays on until …".
5. Tell Claude what happened at each step.

**E. Switch to real money**
1. In Stripe, finish **Activate payments** (business details, bank account, ID).
2. Turn Test mode OFF and redo A2–A4 and C in live mode. Live mode has its own keys, prices and webhook.
3. Put the live values into Render. Do one real purchase yourself, then refund it from Stripe.

**Taxes:** selling digital subscriptions can mean charging sales tax or VAT, and in the EU and UK that can apply from the very first sale. The simple route is to turn on **Stripe Tax**, or to use a "merchant of record" service that handles tax for you. Ask Claude to switch over if you'd prefer that.

**Backups:** Render takes a daily snapshot of the disk with your accounts (service → Disks → Snapshots), so you can restore it if something goes wrong.

**F. Before you take real money, read `#/legal`** on your site and change anything that isn't true for you. It's a plain-English starting point, not legal advice.

## 3. Phase 16 check
Show a share card to a friend who doesn't follow racing. Do they understand it?

## 4. Post it
Post `docs/LAUNCH_POST.md` (the repo link is already filled in) (LinkedIn or a
"show your project" subreddit).

## 5. Learn it
Read `LEARNING.md` and ask Claude, phase by phase: "Quiz me on this like an interviewer would."

## Later, if you want real races
Add an F1TV login (as GitHub secrets) or ask Claude to add a free second data source,
then turn the workflow schedules back on.
