"""Add enterprise auth, approval templates, and operational fields.

Revision ID: 0004_enterprise_auth_workflows
Revises: 0003_approval_step_unique
Create Date: 2026-11-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0004_enterprise_auth_workflows"
down_revision = "0003_approval_step_unique"
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def _tables() -> set[str]:
    return set(_inspector().get_table_names())


def _columns(table: str) -> set[str]:
    inspector = _inspector()
    if table not in set(inspector.get_table_names()):
        return set()
    return {item["name"] for item in inspector.get_columns(table)}


def _indexes(table: str) -> set[str]:
    inspector = _inspector()
    if table not in set(inspector.get_table_names()):
        return set()
    return {
        item["name"]
        for item in inspector.get_indexes(table)
        if item.get("name")
    }


def _unique_constraints(table: str) -> set[str]:
    inspector = _inspector()
    if table not in set(inspector.get_table_names()):
        return set()
    return {
        item["name"]
        for item in inspector.get_unique_constraints(table)
        if item.get("name")
    }


def _create_index_if_missing(name: str, table: str, columns: list[str]) -> None:
    if name not in _indexes(table):
        op.create_index(name, table, columns)


def upgrade() -> None:
    tables = _tables()
    if "login_failures" not in tables:
        op.create_table(
            "login_failures",
            sa.Column("id", sa.String(40), primary_key=True),
            sa.Column("limiter_key", sa.String(260), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _create_index_if_missing(
        "ix_login_failures_limiter_key",
        "login_failures",
        ["limiter_key"],
    )
    _create_index_if_missing(
        "ix_login_failures_created_at",
        "login_failures",
        ["created_at"],
    )

    tables = _tables()
    if "auth_flows" not in tables:
        op.create_table(
            "auth_flows",
            sa.Column("id", sa.String(40), primary_key=True),
            sa.Column("provider", sa.String(32), nullable=False),
            sa.Column("state_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _create_index_if_missing("ix_auth_flows_provider", "auth_flows", ["provider"])
    _create_index_if_missing("ix_auth_flows_state_hash", "auth_flows", ["state_hash"])

    tables = _tables()
    if "password_reset_tokens" not in tables:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.String(40), primary_key=True),
            sa.Column("user_id", sa.String(40), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _create_index_if_missing(
        "ix_password_reset_tokens_user_id",
        "password_reset_tokens",
        ["user_id"],
    )
    _create_index_if_missing(
        "ix_password_reset_tokens_token_hash",
        "password_reset_tokens",
        ["token_hash"],
    )

    tables = _tables()
    if "approval_templates" not in tables:
        op.create_table(
            "approval_templates",
            sa.Column("id", sa.String(40), primary_key=True),
            sa.Column("name", sa.String(160), nullable=False),
            sa.Column("contract_type", sa.String(24), nullable=False),
            sa.Column("priority", sa.Integer(), nullable=False),
            sa.Column("active", sa.Boolean(), nullable=False),
            sa.Column("conditions", sa.JSON(), nullable=False),
            sa.Column("steps", sa.JSON(), nullable=False),
            sa.Column("created_by", sa.String(40), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    _create_index_if_missing(
        "ix_approval_templates_contract_type",
        "approval_templates",
        ["contract_type"],
    )
    _create_index_if_missing(
        "ix_approval_templates_active",
        "approval_templates",
        ["active"],
    )

    user_columns = _columns("users")
    if "sso_provider" not in user_columns or "sso_subject" not in user_columns:
        with op.batch_alter_table("users") as batch_op:
            if "sso_provider" not in user_columns:
                batch_op.add_column(sa.Column("sso_provider", sa.String(32), nullable=True))
            if "sso_subject" not in user_columns:
                batch_op.add_column(sa.Column("sso_subject", sa.String(255), nullable=True))
    _create_index_if_missing("ix_users_sso_provider", "users", ["sso_provider"])
    _create_index_if_missing("ix_users_sso_subject", "users", ["sso_subject"])
    if "uq_user_sso_identity" not in _unique_constraints("users"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.create_unique_constraint(
                "uq_user_sso_identity",
                ["sso_provider", "sso_subject"],
            )

    if "csrf_hash" not in _columns("auth_sessions"):
        with op.batch_alter_table("auth_sessions") as batch_op:
            batch_op.add_column(sa.Column("csrf_hash", sa.String(64), nullable=True))

    contract_columns = _columns("contracts")
    if "approval_template_id" not in contract_columns:
        with op.batch_alter_table("contracts") as batch_op:
            batch_op.add_column(
                sa.Column("approval_template_id", sa.String(40), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_contracts_approval_template",
                "approval_templates",
                ["approval_template_id"],
                ["id"],
            )

    step_columns = _columns("approval_steps")
    if "delegated_from_id" not in step_columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("delegated_from_id", sa.String(40), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_approval_steps_delegated_from",
                "users",
                ["delegated_from_id"],
                ["id"],
            )
    if "escalated_from_id" not in step_columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("escalated_from_id", sa.String(40), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_approval_steps_escalated_from",
                "users",
                ["escalated_from_id"],
                ["id"],
            )
    if "escalated_at" not in step_columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True)
            )
    if "escalation_user_id" not in step_columns:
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
    if "escalation_after_hours" not in step_columns:
        with op.batch_alter_table("approval_steps") as batch_op:
            batch_op.add_column(
                sa.Column("escalation_after_hours", sa.Float(), nullable=True)
            )


def downgrade() -> None:
    # This migration is intentionally data-preserving. Downgrades only remove
    # additive schema when it is safe to do so in a disposable environment.
    pass
