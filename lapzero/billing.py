"""Payments with Stripe, using only Python's standard library.

How a Pro subscription works, end to end:

1. A signed-in visitor clicks *Upgrade*. We ask Stripe for a **Checkout Session**
   and send the browser to Stripe's own payment page. Card numbers never touch
   Lap Zero's server, which keeps us out of most card-security (PCI) rules.
2. Stripe then calls our **webhook** (``POST /api/billing/webhook``): a message
   from Stripe's servers to ours saying "this customer now has an active
   subscription" (or later: renewed, payment failed, cancelled).
3. Anyone could POST to that URL, so every webhook carries a **signature**: an
   HMAC-SHA256 of the message made with a secret only Stripe and we know. We
   recompute it and ignore anything that doesn't match or is more than five
   minutes old (so an old message can't be replayed).
4. We never trust what a message *says* about a subscription. We use its id to
   fetch the current state from Stripe's API, so messages arriving twice or out
   of order can't leave someone with the wrong access.

Configuration comes from environment variables (set them in Render, never in code):
``STRIPE_SECRET_KEY``, ``STRIPE_WEBHOOK_SECRET``, ``STRIPE_PRICE_MONTHLY``,
``STRIPE_PRICE_YEARLY`` and ``LAPZERO_PUBLIC_URL``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import accounts
from .accounts import AccountError
from .config import PRO_STATUSES, STRIPE_API_BASE, STRIPE_SIGNATURE_TOLERANCE_S, STRIPE_TIMEOUT_S

REQUIRED_ENV = ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_MONTHLY", "STRIPE_PRICE_YEARLY")
SUBSCRIPTION_EVENTS = ("customer.subscription.created", "customer.subscription.updated",
                       "customer.subscription.deleted", "customer.subscription.paused",
                       "customer.subscription.resumed")


class BillingError(AccountError):
    """Payments are unavailable or Stripe said no; the message is safe to show."""


def ready() -> bool:
    """True when every Stripe setting is present, so the Upgrade button can work."""
    return all(os.environ.get(k) for k in REQUIRED_ENV)


def _require_ready() -> None:
    if not ready():
        raise BillingError(503, "Payments aren't switched on for this copy of Lap Zero yet.")


# --------------------------------------------------------------------------- Stripe API
def _flatten(params: dict, prefix: str = "") -> list[tuple[str, str]]:
    """Stripe takes form fields with nested names: line_items[0][price]=..."""
    out: list[tuple[str, str]] = []
    for k, v in params.items():
        key = f"{prefix}[{k}]" if prefix else str(k)
        if isinstance(v, dict):
            out += _flatten(v, key)
        elif isinstance(v, list):
            for i, item in enumerate(v):
                out += _flatten(item, f"{key}[{i}]") if isinstance(item, dict) else [(f"{key}[{i}]", str(item))]
        elif isinstance(v, bool):
            out.append((key, "true" if v else "false"))
        elif v is not None:
            out.append((key, str(v)))
    return out


def stripe_request(method: str, path: str, params: dict | None = None) -> dict:
    """Call Stripe's REST API. Tests replace this one function with a fake."""
    _require_ready()
    data = urllib.parse.urlencode(_flatten(params or {})).encode()
    url = f"{STRIPE_API_BASE}{path}"
    if method == "GET" and params:
        url, data = f"{url}?{data.decode()}", None
    req = urllib.request.Request(url, data=data if method != "GET" else None, method=method, headers={
        "Authorization": f"Bearer {os.environ['STRIPE_SECRET_KEY']}",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(req, timeout=STRIPE_TIMEOUT_S) as res:
            return json.loads(res.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read())["error"]["message"]
        except (ValueError, KeyError, TypeError):
            msg = f"HTTP {e.code}"
        raise BillingError(502, f"The payment provider refused the request: {msg}") from None
    except (urllib.error.URLError, TimeoutError):
        raise BillingError(502, "Couldn't reach the payment provider. Please try again in a minute.") from None


# --------------------------------------------------------------------------- checkout + portal
def checkout_url(user: dict, interval: str, base_url: str) -> str:
    """A Stripe-hosted payment page for Pro, monthly or yearly."""
    _require_ready()
    if interval not in ("month", "year"):
        raise BillingError(400, "Choose monthly or yearly.")
    if user.get("sub_status") in PRO_STATUSES:
        raise BillingError(409, "You already have Pro. Use Manage billing to change your plan.")
    price = os.environ["STRIPE_PRICE_MONTHLY" if interval == "month" else "STRIPE_PRICE_YEARLY"]
    uid = str(user["id"])
    # Create the Stripe customer first and always check out *as* that customer. Stripe can then
    # stop a second subscription (Settings → Checkout: "Limit customers to one subscription"),
    # so two tabs or a double click can't charge someone twice.
    customer = user.get("stripe_customer")
    if not customer:
        customer = stripe_request("POST", "/customers", {"email": user["email"],
                                                        "metadata": {"user_id": uid}})["id"]
        accounts.set_customer(user["id"], customer)
    params = {
        "mode": "subscription",
        "line_items": [{"price": price, "quantity": 1}],
        "success_url": f"{base_url}/#/account?checkout=success",
        "cancel_url": f"{base_url}/#/pro?checkout=cancelled",
        "client_reference_id": uid,
        "metadata": {"user_id": uid},
        "subscription_data": {"metadata": {"user_id": uid}},   # links the subscription even if events race
        "allow_promotion_codes": True,
        "customer": customer,
    }
    return stripe_request("POST", "/checkout/sessions", params)["url"]


def portal_url(user: dict, base_url: str) -> str:
    """Stripe's billing page: change card, switch plan, cancel, download invoices."""
    _require_ready()
    if not user.get("stripe_customer"):
        raise BillingError(400, "There's no billing account yet. Upgrade to Pro first.")
    return stripe_request("POST", "/billing_portal/sessions", {
        "customer": user["stripe_customer"], "return_url": f"{base_url}/#/account"})["url"]


def cancel_now(user: dict) -> None:
    """Cancel immediately (used when someone deletes their account)."""
    if user.get("sub_id") and user.get("sub_status") in PRO_STATUSES:
        stripe_request("DELETE", f"/subscriptions/{user['sub_id']}")


# --------------------------------------------------------------------------- applying Stripe's state
def _period_end(sub: dict) -> int | None:
    # Newer Stripe API versions moved current_period_end onto each subscription item.
    if sub.get("current_period_end"):
        return int(sub["current_period_end"])
    items = (sub.get("items") or {}).get("data") or []
    ends = [i.get("current_period_end") for i in items if i.get("current_period_end")]
    return int(max(ends)) if ends else None


def _interval(sub: dict) -> str | None:
    items = (sub.get("items") or {}).get("data") or []
    for i in items:
        rec = (i.get("price") or {}).get("recurring") or {}
        if rec.get("interval"):
            return rec["interval"]
    return (sub.get("plan") or {}).get("interval")


def apply_subscription(sub: dict) -> bool:
    """Store a subscription's current state on its user. False if no user matches."""
    customer = sub.get("customer")
    if not customer:
        return False
    if not accounts.get_by_customer(customer):
        # The subscription can arrive before checkout.session.completed: link by our own id.
        uid = (sub.get("metadata") or {}).get("user_id")
        user = accounts.get_user(int(uid)) if uid and str(uid).isdigit() else None
        if not user or (user.get("stripe_customer") and user["stripe_customer"] != customer):
            return False
        accounts.set_customer(user["id"], customer)
    return accounts.set_subscription(customer, sub.get("id"), sub.get("status"), _interval(sub),
                                     _period_end(sub), bool(sub.get("cancel_at_period_end")))


def refresh_subscription(sub_id: str) -> bool:
    return apply_subscription(stripe_request("GET", f"/subscriptions/{sub_id}"))


def sync_user(user: dict) -> dict:
    """Ask Stripe directly for this user's latest subscription (backup for a late webhook)."""
    if not ready() or not user.get("stripe_customer"):
        return user
    subs = stripe_request("GET", "/subscriptions", {"customer": user["stripe_customer"],
                                                     "status": "all", "limit": 1}).get("data") or []
    if subs:
        apply_subscription(subs[0])
    return accounts.get_user(user["id"]) or user


# --------------------------------------------------------------------------- webhooks
def verify_signature(payload: bytes, header: str, secret: str, now: float | None = None,
                     tolerance: int = STRIPE_SIGNATURE_TOLERANCE_S) -> None:
    """Raise unless ``header`` is Stripe's valid, recent signature of ``payload``."""
    parts = [p.split("=", 1) for p in (header or "").split(",") if "=" in p]
    stamps = [v for k, v in parts if k == "t"]
    sigs = [v for k, v in parts if k == "v1"]
    if not stamps or not sigs or not stamps[0].isdigit():
        raise BillingError(400, "Missing or malformed Stripe signature.")
    t = int(stamps[0])
    if abs((now or time.time()) - t) > tolerance:
        raise BillingError(400, "Stripe signature is too old.")
    expected = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in sigs):
        raise BillingError(400, "Stripe signature doesn't match.")


def handle_webhook(payload: bytes, header: str) -> dict:
    """Verify, de-duplicate and apply one Stripe event."""
    _require_ready()
    verify_signature(payload, header, os.environ["STRIPE_WEBHOOK_SECRET"])
    try:
        event = json.loads(payload)
        eid, kind, obj = event["id"], event["type"], event["data"]["object"]
    except (ValueError, KeyError, TypeError):
        raise BillingError(400, "Malformed Stripe event.") from None
    if not accounts.record_event(eid, kind):
        return {"received": True, "duplicate": True}
    try:
        if kind == "checkout.session.completed" and obj.get("mode") == "subscription":
            uid = obj.get("client_reference_id")
            user = accounts.get_user(int(uid)) if uid and str(uid).isdigit() else None
            if user and obj.get("customer") and not user.get("stripe_customer"):
                accounts.set_customer(user["id"], obj["customer"])
            if obj.get("subscription"):
                refresh_subscription(obj["subscription"])
        elif kind in SUBSCRIPTION_EVENTS:
            refresh_subscription(obj["id"])
        elif kind in ("invoice.paid", "invoice.payment_failed"):
            sub = obj.get("subscription") or (((obj.get("parent") or {})
                                                 .get("subscription_details") or {}).get("subscription"))
            if sub:
                refresh_subscription(sub)
    except Exception:
        accounts.forget_event(eid)   # let Stripe's automatic retry try again
        raise
    return {"received": True}
