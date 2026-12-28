"""Shared test setup: every test gets its own empty accounts database."""

import pytest


@pytest.fixture(autouse=True)
def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("LAPZERO_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("LAPZERO_SECRET", "test-secret")
    monkeypatch.delenv("LAPZERO_PRO_EMAILS", raising=False)
    from lapzero import accounts
    accounts.login_limiter.clear(*list(accounts.login_limiter._hits))
