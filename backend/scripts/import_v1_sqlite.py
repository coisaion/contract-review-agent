from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, inspect, select

from app.auth.passwords import hash_password
from app.config import Settings
from app.database import Base, build_session_factory, create_database_engine
from app.models import (
    Approval,
    AuditEvent,
    Contract,
    ContractVersion,
    RiskFinding,
    Rule,
    User,
)
from app.services.rule_sets import seed_rule_sets


DEMO_PASSWORDS = {
    "user-submitter": ("submitter@example.local", "Demo123!"),
    "user-legal": ("legal@example.local", "Demo123!"),
    "user-admin": ("admin@example.local", "Demo123!"),
}


def _rows(connection, table: Table) -> list[dict]:
    return [dict(row._mapping) for row in connection.execute(select(table))]


def import_v1(source_sqlite: Path, settings: Settings) -> None:
    if not source_sqlite.exists():
        raise FileNotFoundError(source_sqlite)
    source_engine = create_engine(f"sqlite:///{source_sqlite.as_posix()}")
    source_inspector = inspect(source_engine)
    required = {"users", "rules", "contracts", "contract_versions", "risk_findings", "approvals", "audit_events"}
    missing = required - set(source_inspector.get_table_names())
    if missing:
        raise RuntimeError(f"源数据库不是完整 V1 数据库，缺少：{sorted(missing)}")

    target_engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(target_engine)
    target_factory = build_session_factory(target_engine)

    metadata = MetaData()
    with source_engine.connect() as source_connection, target_factory() as target:
        if target.scalar(select(User.id).limit(1)):
            raise RuntimeError("目标数据库已有数据；为防止覆盖，导入已停止")
        tables = {
            name: Table(name, metadata, autoload_with=source_engine)
            for name in required
        }
        for row in _rows(source_connection, tables["users"]):
            email, password = DEMO_PASSWORDS.get(
                row["id"],
                (f"{row['id']}@example.local", "ChangeMe123!"),
            )
            target.add(
                User(
                    **{
                        key: row[key]
                        for key in ("id", "name", "role", "title", "initials", "color", "created_at")
                        if key in row
                    },
                    email=email,
                    password_hash=hash_password(password),
                    is_active=True,
                )
            )
        target.flush()
        for row in _rows(source_connection, tables["rules"]):
            target.add(Rule(**row))
        target.flush()
        for row in _rows(source_connection, tables["contracts"]):
            row["processing_status"] = "COMPLETED"
            target.add(Contract(**row))
        target.flush()
        for row in _rows(source_connection, tables["contract_versions"]):
            row["parse_warnings"] = []
            row["ocr_page_count"] = 0
            target.add(ContractVersion(**row))
        target.flush()
        for row in _rows(source_connection, tables["risk_findings"]):
            target.add(RiskFinding(**row))
        for row in _rows(source_connection, tables["approvals"]):
            row["round_no"] = 1
            target.add(Approval(**row))
        for row in _rows(source_connection, tables["audit_events"]):
            target.add(AuditEvent(**row))
        target.commit()
        seed_rule_sets(target)
        target.commit()

    target_engine.dispose()
    source_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import V1 SQLite data into a V2 database")
    parser.add_argument("source", type=Path, help="Path to V1 SQLite database")
    args = parser.parse_args()
    import_v1(args.source.resolve(), Settings())
    print("V1 data imported successfully. Run alembic stamp 0001_v2_baseline next.")


if __name__ == "__main__":
    main()
