"""Owner commands for accounts, run on the server (Render: the service's Shell tab).

    python -m lapzero.admin stats                       # accounts, paying, complimentary
    python -m lapzero.admin grant-pro you@example.com   # free Pro (create the account first)
    python -m lapzero.admin revoke-pro you@example.com
    python -m lapzero.admin reset-password user@example.com
        -> prints a new random password to send the person; signs them out everywhere

These run against the same database the site uses (``LAPZERO_DB``). Only someone with
access to the server can run them, which is why free Pro lives here and not in a setting
anyone could claim by signing up with your email.
"""

from __future__ import annotations

import argparse
import secrets
import sys

from . import accounts
from .accounts import AccountError

RESET_PASSWORD_BYTES = 12          # 16 URL-safe characters


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m lapzero.admin", description="Lap Zero account admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats", help="count accounts")
    for name in ("grant-pro", "revoke-pro", "reset-password"):
        sub.add_parser(name).add_argument("email")
    a = p.parse_args(argv)
    try:
        if a.cmd == "stats":
            s = accounts.stats()
            print(f"{s['accounts']} accounts · {s['paying']} paying · {s['complimentary']} complimentary")
        elif a.cmd in ("grant-pro", "revoke-pro"):
            accounts.set_comp(a.email, a.cmd == "grant-pro")
            print(f"{'Gave' if a.cmd == 'grant-pro' else 'Removed'} complimentary Pro for {a.email}.")
        else:
            pw = secrets.token_urlsafe(RESET_PASSWORD_BYTES)
            accounts.set_password(a.email, pw)
            print(f"New password for {a.email}: {pw}\nSend it to them privately and ask them to change it "
                  "under Account → Change password.")
    except AccountError as e:
        print(e.message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
