"""Add contract search text and PostgreSQL full-text index.

Revision ID: 0005_contract_search
Revises: 0004_enterprise_auth_workflows
Create Date: 2026-11-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0005_contract_search"
down_revision = "0004_enterprise_auth_workflows"
branch_labels = None
depends_on = None


def _index_names(table_name: str, bind) -> set[str]:
    return {
        item["name"]
        for item in sa.inspect(bind).get_indexes(table_name)
        if item.get("name")
    }


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns("contracts")}
    if "search_text" not in columns:
        op.add_column(
            "contracts",
            sa.Column(
                "search_text",
                sa.Text(),
                nullable=False,
                server_default="",
            ),
        )

    op.execute(
        """
        UPDATE contracts
        SET search_text =
            COALESCE(contracts.title, '') || ' ' ||
            COALESCE(contracts.counterparty, '') || ' ' ||
            COALESCE(contracts.contract_type, '') || ' ' ||
            COALESCE((
                SELECT contract_versions.full_text
                FROM contract_versions
                WHERE contract_versions.contract_id = contracts.id
                ORDER BY contract_versions.version_no DESC
                LIMIT 1
            ), '')
        """
    )

    index_names = _index_names("contracts", bind)
    regular_indexes = {
        "ix_contracts_amount": ["amount"],
        "ix_contracts_created_at": ["created_at"],
        "ix_contracts_updated_at": ["updated_at"],
    }
    for name, columns_ in regular_indexes.items():
        if name not in index_names:
            op.create_index(name, "contracts", columns_)

    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_contracts_search_fts
            ON contracts
            USING gin (to_tsvector('simple', COALESCE(search_text, '')))
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    index_names = _index_names("contracts", bind)
    for name in (
        "ix_contracts_search_fts",
        "ix_contracts_amount",
        "ix_contracts_created_at",
        "ix_contracts_updated_at",
    ):
        if name in index_names:
            op.drop_index(name, table_name="contracts")
    columns = {item["name"] for item in sa.inspect(bind).get_columns("contracts")}
    if "search_text" in columns:
        with op.batch_alter_table("contracts") as batch_op:
            batch_op.drop_column("search_text")
