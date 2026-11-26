"""Enforce one version number per contract.

Revision ID: 0002_contract_version_unique
Revises: 0001_v2_baseline
Create Date: 2026-11-26
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0002_contract_version_unique"
down_revision = "0001_v2_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("contract_versions")
    if any(item.get("name") == "uq_contract_version_no" for item in constraints):
        return
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("contract_versions") as batch_op:
            batch_op.create_unique_constraint(
                "uq_contract_version_no",
                ["contract_id", "version_no"],
            )
    else:
        op.create_unique_constraint(
            "uq_contract_version_no",
            "contract_versions",
            ["contract_id", "version_no"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("contract_versions")
    if not any(item.get("name") == "uq_contract_version_no" for item in constraints):
        return
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("contract_versions") as batch_op:
            batch_op.drop_constraint("uq_contract_version_no", type_="unique")
    else:
        op.drop_constraint(
            "uq_contract_version_no",
            "contract_versions",
            type_="unique",
        )
