"""Administrative commands.

    python -m app.cli grant-admin EMAIL [EMAIL ...]

Grants the admin role. An email with no account yet is created with the
password in the ADMIN_INITIAL_PASSWORD environment variable, and that account
must set a new password at first sign-in. Passwords are never accepted on the
command line (they would end up in shell history and CI logs).

Normally run from GitHub → Actions → "Grant admin" (uses repository secrets).
"""

from __future__ import annotations

import argparse
import os
import sys

from app.core.errors import AppError
from app.db.session import _session_factory
from app.schemas.auth import normalise_email
from app.services.auth import ensure_admin


def grant_admin(emails: list[str]) -> int:
    password = os.environ.get("ADMIN_INITIAL_PASSWORD") or None
    failures = 0
    with _session_factory()() as db:
        for raw in emails:
            try:
                email = normalise_email(raw)
            except ValueError:
                print(f"  {raw}: not a valid email address")
                failures += 1
                continue
            try:
                outcome = ensure_admin(db, email, password)
            except AppError as exc:
                db.rollback()
                print(f"  {email}: {exc.message}")
                failures += 1
                continue
            note = " (must change password at first sign-in)" if outcome == "created" else ""
            print(f"  {email}: {outcome}{note}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    grant = sub.add_parser("grant-admin", help="grant the admin role, creating accounts if needed")
    grant.add_argument("emails", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "grant-admin":
        print("Granting admin role:")
        return grant_admin(args.emails)
    return 2


if __name__ == "__main__":
    sys.exit(main())
