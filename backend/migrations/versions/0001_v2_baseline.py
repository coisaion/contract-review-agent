"""Frozen V2 baseline schema snapshot.

Revision ID: 0001_v2_baseline
Revises:
Create Date: 2026-11-26
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import inspect

from migrations.baseline_schema import BASELINE_METADATA


revision = "0001_v2_baseline"
down_revision = None
branch_labels = None
depends_on = None


LEGACY_MARKERS = {
    "users": {"password_hash", "email", "is_active"},
    "contracts": {"assigned_legal_id", "due_at", "processing_status"},
    "contract_versions": {"rule_set_version_id", "ocr_confidence"},
    "risk_findings": {"evidence_hash", "inherited_from_risk_id"},
}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    for table, required_columns in LEGACY_MARKERS.items():
        if table not in existing_tables:
            continue
        columns = {item["name"] for item in inspector.get_columns(table)}
        missing = required_columns - columns
        if missing:
            raise RuntimeError(
                f"检测到 V1 表结构 {table}，缺少 {sorted(missing)}。"
                "请先运行 scripts/import_v1_sqlite.py 导入到新的 V2 数据库，"
                "或备份 V1 数据后使用空数据库执行 alembic upgrade head。"
            )
    BASELINE_METADATA.create_all(bind=bind)


def downgrade() -> None:
    BASELINE_METADATA.drop_all(bind=op.get_bind())
