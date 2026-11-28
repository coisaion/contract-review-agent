"""Add configurable escalation fields to approval steps.

Revision ID: 0006_approval_escalation_config
Revises: 0005_contract_search
Create Date: 2026-11-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0006_approval_escalation_config"
down_revision = "0005_contract_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {
        item["name"] for item in inspector.get_columns("approval_steps")
    }
    if "escalation_user_id" not in columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("escalation_user_id", sa.String(40), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_approval_steps_escalation_user",
                "users",
                ["escalation_user_id"],
                ["id"],
            )
    if "escalation_after_hours" not in columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("escalation_after_hours", sa.Float(), nullable=True)
            )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {
        item["name"] for item in inspector.get_columns("approval_steps")
    }
    if "escalation_after_hours" in columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.drop_column("escalation_after_hours")
    if "escalation_user_id" in columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.drop_constraint(
                "fk_approval_steps_escalation_user",
                type_="foreignkey",
            )
            batch_op.drop_column("escalation_user_id")
