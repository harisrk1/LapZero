"""Shared test setup: every test gets its own empty accounts database."""

import pytest


@pytest.fixture(autouse=True)
def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("LAPZERO_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("LAPZERO_SECRET", "test-secret")
    from lapzero import accounts
    monkeypatch.delenv("LAPZERO_SITE_PASSWORD", raising=False)
    for limiter in (accounts.login_limiter, accounts.signup_limiter):
        limiter.clear(*list(limiter._hits))
