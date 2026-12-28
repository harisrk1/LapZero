"""Accounts, the Pro paywall and Stripe billing (with a fake Stripe, fully offline)."""

import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient

from lapzero import accounts, admin, billing
from lapzero.api import app
from lapzero.config import SESSION_COOKIE

PW = "correct horse battery"
WHSEC = "whsec_test"


@pytest.fixture
def client():
    return TestClient(app)


def signup(client, email="fan@example.com", pw=PW):
    r = client.post("/api/account/signup", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- passwords + users
def test_password_hash_is_salted_and_verifies():
    a, b = accounts.hash_password(PW), accounts.hash_password(PW)
    assert a != b and PW not in a
    assert accounts.verify_password(PW, a) and not accounts.verify_password("wrong", a)
    assert not accounts.verify_password(PW, "garbage")


@pytest.mark.parametrize("email,pw,status", [
    ("not-an-email", PW, 400), ("a@b.co", "short", 400), ("a@b.co", "x" * 300, 400)])
def test_signup_validation(client, email, pw, status):
    r = client.post("/api/account/signup", json={"email": email, "password": pw})
    assert r.status_code == status and r.json()["error"]


def test_signup_signin_signout(client):
    me = signup(client, "Fan@Example.com")
    assert me["signed_in"] and me["email"] == "fan@example.com" and not me["pro"]
    assert client.get("/api/me").json()["signed_in"]
    r = client.post("/api/account/signup", json={"email": "fan@example.com", "password": PW})
    assert r.status_code == 409
    client.post("/api/account/logout")
    assert not client.get("/api/me").json()["signed_in"]
    assert client.post("/api/account/login", json={"email": "FAN@example.com", "password": PW}).status_code == 200
    assert client.get("/api/me").json()["signed_in"]


def test_cookie_is_httponly_and_lax(client):
    r = client.post("/api/account/signup", json={"email": "c@example.com", "password": PW})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert r.headers["cache-control"] == "no-store"


def test_wrong_password_and_unknown_email_look_the_same(client):
    signup(client)
    a = client.post("/api/account/login", json={"email": "fan@example.com", "password": "wrong password"})
    b = client.post("/api/account/login", json={"email": "nobody@example.com", "password": "wrong password"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_sign_in_is_rate_limited(client):
    signup(client)
    for _ in range(8):
        client.post("/api/account/login", json={"email": "fan@example.com", "password": "nope nope nope"})
    r = client.post("/api/account/login", json={"email": "fan@example.com", "password": PW})
    assert r.status_code == 429


def test_forged_or_expired_tokens_are_rejected():
    user = accounts.create_user("t@example.com", PW)
    token = accounts.make_token(user)
    assert accounts.user_from_token(token)["id"] == user["id"]
    uid, epoch, exp, sig = token.split(".")
    assert accounts.user_from_token(f"{int(uid) + 1}.{epoch}.{exp}.{sig}") is None     # edited id
    assert accounts.user_from_token(f"{uid}.{epoch}.{int(exp) + 9}.{sig}") is None     # edited expiry
    assert accounts.user_from_token(token, now=int(exp) + 1) is None                   # expired
    assert accounts.user_from_token("junk") is None and accounts.user_from_token(None) is None
    accounts.sign_out_everywhere(user["id"])
    assert accounts.user_from_token(token) is None                                      # signed out everywhere


def test_logout_all_and_delete_account(client):
    signup(client)
    assert client.post("/api/account/logout-all").json()["signed_in"] is False
    assert client.post("/api/account/logout-all").status_code == 401
    client.post("/api/account/login", json={"email": "fan@example.com", "password": PW})
    assert client.post("/api/account/delete", json={"password": "wrong password"}).status_code == 401
    assert client.post("/api/account/delete", json={"password": PW}).status_code == 200
    assert accounts.get_by_email("fan@example.com") is None


def test_cross_site_posts_are_blocked(client):
    r = client.post("/api/account/signup", json={"email": "x@example.com", "password": PW},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


# --------------------------------------------------------------------------- the paywall
MC = {"year": 0, "round": 1, "changes": [{"driver": "KAI", "change": "add:31:M"}], "mc": True}
RIVAL = {"year": 0, "round": 1, "changes": [{"driver": "KAI", "change": "add:31:M"},
                                             {"driver": "OKO", "change": "move:31>29"}]}


@pytest.mark.parametrize("call", [
    lambda c: c.post("/api/whatif", json=MC),
    lambda c: c.post("/api/whatif", json=RIVAL),
    lambda c: c.get("/api/verdicts/season", params={"year": 0}),
    lambda c: c.get("/api/report", params={"year": 0, "round": 1}),
])
def test_pro_features_need_pro(client, call):
    r = call(client)                         # signed out
    assert r.status_code == 402 and r.json()["code"] == "pro_required"
    signup(client)
    assert call(client).status_code == 402   # signed in but free


def test_free_features_stay_free(client):
    r = client.post("/api/whatif", json={**MC, "mc": False})
    assert r.status_code == 200
    assert client.get("/api/accuracy", params={"year": 0}).status_code == 200
    assert client.get("/api/prediction", params={"year": 0, "round": 1}).status_code == 200


def test_complimentary_pro_unlocks_everything(client):
    assert not signup(client, "owner@example.com")["pro"]
    assert admin.main(["grant-pro", "owner@example.com"]) == 0
    me = client.get("/api/me").json()
    assert me["pro"] and me["complimentary"]
    assert client.post("/api/whatif", json=MC).json()["monte_carlo"]
    assert client.post("/api/whatif", json=RIVAL).status_code == 200
    assert client.get("/api/verdicts/season", params={"year": 0}).json()["table"]
    rep = client.get("/api/report", params={"year": 0, "round": 1}).json()
    assert rep["meta"]["event"] == "Port Aurora Grand Prix" and rep["demo"]
    assert rep["teams"] and rep["worst_calls"] and len(rep["whatifs"]) == 3
    assert "model estimate" in rep["note"] and rep["headline"].startswith("The costliest call")


# --------------------------------------------------------------------------- Stripe
class FakeStripe:
    """Stands in for Stripe's API: records calls, returns canned objects."""

    def __init__(self):
        self.calls = []
        self.subs = {}

    def __call__(self, method, path, params=None):
        self.calls.append((method, path, params or {}))
        if path == "/customers":
            return {"id": "cus_new"}
        if path == "/checkout/sessions":
            return {"url": "https://checkout.stripe.test/c/1"}
        if path == "/billing_portal/sessions":
            return {"url": "https://billing.stripe.test/p/1"}
        if path == "/subscriptions" and method == "GET":
            return {"data": list(self.subs.values())[:1]}
        if path.startswith("/subscriptions/"):
            sid = path.rsplit("/", 1)[1]
            if method == "DELETE":
                self.subs[sid]["status"] = "canceled"
            return self.subs[sid]
        raise AssertionError(path)

    def sub(self, sid, customer, status, uid, interval="month", newer_api=False):
        item = {"price": {"recurring": {"interval": interval}}}
        s = {"id": sid, "customer": customer, "status": status, "cancel_at_period_end": False,
             "metadata": {"user_id": str(uid)}, "items": {"data": [item]}}
        if newer_api:
            item["current_period_end"] = 1_900_000_000
        else:
            s["current_period_end"] = 1_900_000_000
        self.subs[sid] = s
        return s


@pytest.fixture
def stripe(monkeypatch):
    for k, v in {"STRIPE_SECRET_KEY": "sk_test_x", "STRIPE_WEBHOOK_SECRET": WHSEC,
                 "STRIPE_PRICE_MONTHLY": "price_m", "STRIPE_PRICE_YEARLY": "price_y"}.items():
        monkeypatch.setenv(k, v)
    fake = FakeStripe()
    monkeypatch.setattr(billing, "stripe_request", fake)
    return fake


def send(client, event, secret=WHSEC, t=None):
    body = json.dumps(event).encode()
    t = int(t or time.time())
    sig = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return client.post("/api/billing/webhook", content=body, headers={"Stripe-Signature": f"t={t},v1={sig}"})


def test_billing_off_without_keys(client):
    signup(client)
    assert client.get("/api/me").json()["billing_ready"] is False
    r = client.post("/api/billing/checkout", json={"interval": "month"})
    assert r.status_code == 503 and "switched on" in r.json()["error"]


def test_checkout_needs_sign_in_and_valid_interval(client, stripe):
    assert client.post("/api/billing/checkout", json={"interval": "month"}).status_code == 401
    signup(client)
    assert client.post("/api/billing/checkout", json={"interval": "weekly"}).status_code == 400
    r = client.post("/api/billing/checkout", json={"interval": "year"})
    assert r.json()["url"].startswith("https://checkout.stripe.test")
    _, path, params = stripe.calls[-1]
    assert params["line_items"][0]["price"] == "price_y" and params["customer"] == "cus_new"
    assert ("POST", "/customers", {"email": "fan@example.com", "metadata": {"user_id": params["client_reference_id"]}}) in stripe.calls
    assert accounts.get_by_email("fan@example.com")["stripe_customer"] == "cus_new"
    client.post("/api/billing/checkout", json={"interval": "month"})     # second try reuses the customer
    assert sum(1 for c in stripe.calls if c[1] == "/customers") == 1
    assert params["subscription_data"]["metadata"]["user_id"] == params["client_reference_id"]


def test_full_subscription_lifecycle(client, stripe):
    uid = signup(client) and accounts.get_by_email("fan@example.com")["id"]
    stripe.sub("sub_1", "cus_1", "active", uid)
    r = send(client, {"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {
        "mode": "subscription", "client_reference_id": str(uid), "customer": "cus_1", "subscription": "sub_1"}}})
    assert r.status_code == 200
    me = client.get("/api/me").json()
    assert me["pro"] and me["subscription"]["interval"] == "month" and me["subscription"]["has_billing"]
    assert client.post("/api/whatif", json=MC).status_code == 200
    # Already Pro: a second checkout is refused; the billing portal works.
    assert client.post("/api/billing/checkout", json={"interval": "month"}).status_code == 409
    assert client.post("/api/billing/portal").json()["url"].startswith("https://billing.stripe.test")
    # Cancelled at Stripe: the next event turns Pro off, whatever the event body says.
    stripe.subs["sub_1"]["status"] = "canceled"
    send(client, {"id": "evt_2", "type": "customer.subscription.updated",
                  "data": {"object": {"id": "sub_1", "status": "active"}}})
    assert not client.get("/api/me").json()["pro"]
    assert client.post("/api/whatif", json=MC).status_code == 402


def test_subscription_before_checkout_event_and_newer_api_shape(client, stripe):
    signup(client)
    uid = accounts.get_by_email("fan@example.com")["id"]
    stripe.sub("sub_2", "cus_2", "trialing", uid, interval="year", newer_api=True)
    send(client, {"id": "evt_a", "type": "customer.subscription.created", "data": {"object": {"id": "sub_2"}}})
    me = client.get("/api/me").json()
    assert me["pro"] and me["subscription"]["interval"] == "year" and me["subscription"]["period_end"]


def test_payment_failure_invoice_shapes(client, stripe):
    signup(client)
    uid = accounts.get_by_email("fan@example.com")["id"]
    stripe.sub("sub_3", "cus_3", "active", uid)
    billing.refresh_subscription("sub_3")
    stripe.subs["sub_3"]["status"] = "unpaid"
    send(client, {"id": "evt_i", "type": "invoice.payment_failed", "data": {"object": {
        "parent": {"subscription_details": {"subscription": "sub_3"}}}}})
    assert not client.get("/api/me").json()["pro"]


def test_webhook_signature_checks(client, stripe):
    ev = {"id": "evt_x", "type": "ping", "data": {"object": {}}}
    assert send(client, ev, secret="whsec_wrong").status_code == 400
    assert send(client, ev, t=time.time() - 3600).status_code == 400
    assert client.post("/api/billing/webhook", content=b"{}").status_code == 400
    assert send(client, ev).status_code == 200
    assert send(client, ev).json()["duplicate"]          # the same event twice is applied once


def test_webhook_failure_lets_stripe_retry(client, stripe):
    def boom(*a, **k):
        raise billing.BillingError(502, "down")
    ev = {"id": "evt_r", "type": "customer.subscription.updated", "data": {"object": {"id": "sub_9"}}}
    original = billing.stripe_request
    billing.stripe_request = boom
    try:
        assert send(client, ev).status_code == 502
    finally:
        billing.stripe_request = original
    assert accounts.record_event("evt_r", "x")           # it was forgotten, so a retry is processed


def test_sync_after_checkout_and_delete_cancels(client, stripe):
    signup(client)
    user = accounts.get_by_email("fan@example.com")
    accounts.set_customer(user["id"], "cus_4")
    stripe.sub("sub_4", "cus_4", "active", user["id"])
    assert client.post("/api/billing/sync").json()["pro"]
    assert client.post("/api/account/delete", json={"password": PW}).status_code == 200
    assert ("DELETE", "/subscriptions/sub_4", {}) in stripe.calls


def test_form_encoding_matches_stripe():
    flat = billing._flatten({"a": 1, "b": {"c": True}, "d": [{"e": "x"}, "y"], "z": None})
    assert flat == [("a", "1"), ("b[c]", "true"), ("d[0][e]", "x"), ("d[1]", "y")]


def test_stripe_request_success_and_errors(monkeypatch):
    """The real HTTP call: auth header, GET query string, and friendly errors."""
    import io
    import urllib.error
    for k in billing.REQUIRED_ENV:
        monkeypatch.setenv(k, "x")
    seen = {}

    class Res(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def ok(req, timeout):
        seen.update(url=req.full_url, auth=req.headers["Authorization"], method=req.get_method())
        return Res(b'{"id": "cs_1"}')
    monkeypatch.setattr(billing.urllib.request, "urlopen", ok)
    assert billing.stripe_request("GET", "/subscriptions", {"customer": "cus_1"}) == {"id": "cs_1"}
    assert seen["url"].endswith("/subscriptions?customer=cus_1") and seen["auth"] == "Bearer x"

    def http_err(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b'{"error": {"message": "No such price"}}'))
    monkeypatch.setattr(billing.urllib.request, "urlopen", http_err)
    with pytest.raises(billing.BillingError, match="No such price"):
        billing.stripe_request("POST", "/checkout/sessions", {"a": 1})

    def down(req, timeout):
        raise urllib.error.URLError("dns")
    monkeypatch.setattr(billing.urllib.request, "urlopen", down)
    with pytest.raises(billing.BillingError, match="Couldn't reach"):
        billing.stripe_request("POST", "/checkout/sessions")


def test_portal_needs_billing_account_and_unknown_customer_is_ignored(client, stripe):
    signup(client)
    assert client.post("/api/billing/portal").status_code == 400
    assert billing.apply_subscription({"id": "sub_z", "customer": "cus_nobody", "metadata": {}}) is False
    assert billing.apply_subscription({"id": "sub_z"}) is False


def test_security_headers(client):
    h = client.get("/api/config").headers
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"


# --------------------------------------------------------------------------- hardening
def test_change_password_signs_out_other_devices(client):
    signup(client)
    other = TestClient(app)
    other.post("/api/account/login", json={"email": "fan@example.com", "password": PW})
    assert other.get("/api/me").json()["signed_in"]
    bad = client.post("/api/account/password", json={"current": "wrong one", "new": "a brand new password"})
    assert bad.status_code == 401
    assert client.post("/api/account/password", json={"current": PW, "new": "short"}).status_code == 400
    ok = client.post("/api/account/password", json={"current": PW, "new": "a brand new password"})
    assert ok.status_code == 200 and client.get("/api/me").json()["signed_in"]     # this device stays in
    assert not other.get("/api/me").json()["signed_in"]                             # the other is out
    client.post("/api/account/logout")
    assert client.post("/api/account/login", json={"email": "fan@example.com", "password": "a brand new password"}).status_code == 200


def test_signup_is_rate_limited_per_ip(client):
    for i in range(5):
        signup(client, f"fan{i}@example.com")
    r = client.post("/api/account/signup", json={"email": "fan9@example.com", "password": PW})
    assert r.status_code == 429


def test_limiter_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(accounts, "LIMITER_MAX_KEYS", 50)
    lim = accounts.RateLimiter(limit=3, window=0.001)
    for i in range(200):
        lim.fail(f"ip:{i}")
        time.sleep(0.00002)
    assert len(lim._hits) < 120


def test_admin_commands(capsys):
    accounts.create_user("cust@example.com", PW)
    assert admin.main(["reset-password", "cust@example.com"]) == 0
    new_pw = capsys.readouterr().out.split(": ", 1)[1].split()[0]
    assert accounts.authenticate("cust@example.com", new_pw)["email"] == "cust@example.com"
    assert admin.main(["grant-pro", "cust@example.com"]) == 0 and accounts.is_pro(accounts.get_by_email("cust@example.com"))
    assert admin.main(["stats"]) == 0 and "1 accounts" in capsys.readouterr().out
    assert admin.main(["revoke-pro", "cust@example.com"]) == 0 and not accounts.is_pro(accounts.get_by_email("cust@example.com"))
    assert admin.main(["grant-pro", "nobody@example.com"]) == 1


def test_old_database_is_migrated(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, "
                "pw_hash TEXT NOT NULL, created_at INTEGER NOT NULL, session_epoch INTEGER NOT NULL DEFAULT 0, "
                "stripe_customer TEXT UNIQUE, sub_id TEXT, sub_status TEXT, sub_interval TEXT, "
                "current_period_end INTEGER, cancel_at_period_end INTEGER NOT NULL DEFAULT 0)")
    old.execute("INSERT INTO users (email, pw_hash, created_at) VALUES ('early@example.com', 'x', 0)")
    old.commit()
    old.close()
    monkeypatch.setenv("LAPZERO_DB", str(path))
    assert accounts.get_by_email("early@example.com")["comp"] == 0


def test_whatif_change_count_is_capped(client):
    many = [{"driver": "KAI", "change": "add:31:M"}] * 5
    assert client.post("/api/whatif", json={"year": 0, "round": 1, "changes": many}).status_code == 422
    assert client.post("/api/whatif", json={"year": 0, "round": 1, "changes": []}).status_code == 422


def test_unexpected_errors_are_friendly(monkeypatch):
    import lapzero.api as api
    monkeypatch.setattr(api, "_me", lambda user: 1 / 0)
    r = TestClient(app, raise_server_exceptions=False).get("/api/me")
    assert r.status_code == 500 and "on our side" in r.json()["error"] and "Traceback" not in r.text


# --------------------------------------------------------------------------- private mode
def test_private_mode_locks_everything_but_stripe_and_health(monkeypatch):
    monkeypatch.setenv("LAPZERO_SITE_PASSWORD", "let me in please")
    c = TestClient(app)
    home = c.get("/")
    assert home.status_code == 200 and "Private preview" in home.text and home.headers["x-robots-tag"].startswith("noindex") and "Formula One Licensing" in home.text
    assert c.get("/api/race", params={"year": 0, "round": 1}).json()["code"] == "private"
    assert "Private preview" in c.get("/js/app.js").text          # the code itself is locked too
    assert c.get("/api/config").status_code == 200                       # Render's health check
    assert c.post("/api/billing/webhook", content=b"{}").status_code != 401   # Stripe still gets through
    bad = c.post("/private/unlock", content=b"password=nope", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert bad.status_code == 401 and "password isn" in bad.text and 'role="alert"' in bad.text
    ok = c.post("/private/unlock", content=b"password=let+me+in+please&next=%23%2Fwhatif%2F0%2F1",
                headers={"Content-Type": "application/x-www-form-urlencoded"}, follow_redirects=False)
    assert ok.status_code == 303 and "httponly" in ok.headers["set-cookie"].lower()
    assert ok.headers["location"] == "/#/whatif/0/1"
    from lapzero import private
    assert private.next_url("https://evil.example") == "/" and private.next_url("//evil") == "/"
    r = c.get("/api/race", params={"year": 0, "round": 1})
    assert r.status_code == 200 and r.headers["x-robots-tag"] == "noindex, nofollow"
    assert "Private preview" not in c.get("/").text
    monkeypatch.setenv("LAPZERO_SITE_PASSWORD", "a new password")          # changing it locks old browsers out
    assert "Private preview" in c.get("/").text


def test_private_mode_is_rate_limited(monkeypatch):
    monkeypatch.setenv("LAPZERO_SITE_PASSWORD", "let me in please")
    c = TestClient(app)
    for _ in range(8):
        c.post("/private/unlock", content=b"password=x", headers={"Content-Type": "application/x-www-form-urlencoded"})
    r = c.post("/private/unlock", content=b"password=let+me+in+please", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 429


def test_site_is_open_without_the_setting():
    assert TestClient(app).get("/").status_code == 200


def test_preview_notes_only_in_private_mode(monkeypatch):
    c = TestClient(app)
    assert c.get("/api/notes").status_code == 404 and c.get("/api/config").json()["private"] is False
    monkeypatch.setenv("LAPZERO_SITE_PASSWORD", "let me in please")
    assert c.get("/api/notes").status_code == 401                          # still behind the gate
    c.post("/private/unlock", content=b"password=let+me+in+please", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert c.get("/api/config").json()["private"] is True
    assert c.post("/api/notes", json={"page": "#/replay/0/1", "viewport": "390×844", "text": "  "}).status_code == 400
    assert c.post("/api/notes", json={"text": "x" * 2001}).status_code == 400
    n = c.post("/api/notes", json={"page": "#/replay/0/1", "viewport": "390×844", "text": "Bigger BOX call"}).json()
    c.post("/api/notes", json={"page": "#/pro", "text": "Show yearly first"})
    assert [x["text"] for x in c.get("/api/notes").json()["notes"]] == ["Bigger BOX call", "Show yearly first"]
    assert len(c.post("/api/notes/delete", json={"id": n["id"]}).json()["notes"]) == 1
    assert c.post("/api/notes/delete", json={}).json()["notes"] == []
