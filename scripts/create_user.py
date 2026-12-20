#!/usr/bin/env python
"""Create a SkinWise user (optionally an admin) from the command line.

Example:
    python scripts/create_user.py --email admin@example.com --password strongpass --admin
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.security import hash_password
from backend.app.models import Base, User


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a SkinWise user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--admin", action="store_true")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--create-tables", action="store_true")
    args = parser.parse_args(argv)

    email = args.email.strip().lower()
    if "@" not in email:
        print("Invalid email address", file=sys.stderr)
        return 2
    if len(args.password) < 8:
        print("Password must be at least 8 characters", file=sys.stderr)
        return 2

    settings = Settings(database_url=args.database_url) if args.database_url else Settings()
    engine = make_engine(settings.database_url)
    try:
        if args.create_tables:
            Base.metadata.create_all(engine)
        session_factory = make_session_factory(engine)
        with session_factory() as db:
            existing = db.scalar(select(User).where(User.email == email))
            if existing is not None:
                print(f"User already exists: {email}", file=sys.stderr)
                return 1
            user = User(
                email=email,
                password_hash=hash_password(args.password),
                is_admin=bool(args.admin),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"Created user id={user.id} email={user.email} admin={user.is_admin}")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
