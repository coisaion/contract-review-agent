from __future__ import annotations

import json
import sys

from app.config import Settings
from app.database import Base, build_session_factory, create_database_engine
from app.models import User
from app.services.evaluation import run_evaluation
from app.services.seed import seed_reference_data


def main() -> int:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as db:
            seed_reference_data(db)
            admin = db.get(User, "user-admin")
            if admin is None:
                raise RuntimeError("admin user was not seeded")
            result = run_evaluation(db, actor=admin, dataset="pilot-redacted-200.json")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "PASS" else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
