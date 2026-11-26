"""Enforce one approval step number per contract round.

Revision ID: 0003_approval_step_unique
Revises: 0002_contract_version_unique
Create Date: 2026-11-26
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0003_approval_step_unique"
down_revision = "0002_contract_version_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("approval_steps")
    if any(item.get("name") == "uq_approval_step_round_no" for item in constraints):
        return
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.create_unique_constraint(
                "uq_approval_step_round_no",
                ["contract_id", "round_no", "step_no"],
            )
    else:
        op.create_unique_constraint(
            "uq_approval_step_round_no",
            "approval_steps",
            ["contract_id", "round_no", "step_no"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("approval_steps")
    if not any(item.get("name") == "uq_approval_step_round_no" for item in constraints):
        return
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.drop_constraint("uq_approval_step_round_no", type_="unique")
    else:
        op.drop_constraint(
            "uq_approval_step_round_no",
            "approval_steps",
            type_="unique",
        )
