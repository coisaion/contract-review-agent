from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import inspect

from app.config import Settings
from app.database import build_session_factory, create_database_engine
from app.services.bootstrap import bootstrap_production


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create the first production administrator and rule baselines."
    )
    parser.add_argument("--email", default=os.getenv("BOOTSTRAP_ADMIN_EMAIL", ""))
    parser.add_argument("--name", default=os.getenv("BOOTSTRAP_ADMIN_NAME", "系统管理员"))
    parser.add_argument("--password", default=os.getenv("BOOTSTRAP_ADMIN_PASSWORD", ""))
    args = parser.parse_args()

    if not args.email:
        parser.error("--email or BOOTSTRAP_ADMIN_EMAIL is required")
    password = args.password
    if not password:
        if not sys.stdin.isatty():
            parser.error("--password or BOOTSTRAP_ADMIN_PASSWORD is required")
        password = getpass.getpass("Admin password: ")

    settings = Settings()
    engine = create_database_engine(settings.database_url)
    try:
        if not inspect(engine).has_table("users"):
            print(
                "Database schema is missing. Run `alembic upgrade head` first.",
                file=sys.stderr,
            )
            return 2
        session_factory = build_session_factory(engine)
        with session_factory() as db:
            admin, created = bootstrap_production(
                db,
                email=args.email,
                name=args.name,
                password=password,
            )
        action = "created" if created else "reused"
        print(
            f"Production bootstrap complete: {action} administrator "
            f"{admin.email} ({admin.id}); rule sets and approval templates are ready."
        )
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
