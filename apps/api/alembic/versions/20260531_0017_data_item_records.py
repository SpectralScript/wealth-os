"""通用数据项记录

Revision ID: 20260531_0017
Revises: 20260530_0016
Create Date: 2026-05-31
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260531_0017"
down_revision: str | None = "20260530_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_item_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("data_item_code", sa.String(length=120), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("record_key", sa.JSON(), nullable=False),
        sa.Column("key_hash", sa.String(length=160), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("lineage", sa.JSON(), nullable=False),
        sa.Column("source_hash", sa.String(length=160), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "data_item_code",
            "provider_code",
            "key_hash",
            name="uq_data_item_record_identity",
        ),
    )
    op.create_index(
        op.f("ix_data_item_records_created_at"),
        "data_item_records",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_item_records_data_item_code"),
        "data_item_records",
        ["data_item_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_item_records_key_hash"),
        "data_item_records",
        ["key_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_item_records_observed_at"),
        "data_item_records",
        ["observed_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_item_records_provider_code"),
        "data_item_records",
        ["provider_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_item_records_source_hash"),
        "data_item_records",
        ["source_hash"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_data_item_records_source_hash"), table_name="data_item_records")
    op.drop_index(op.f("ix_data_item_records_provider_code"), table_name="data_item_records")
    op.drop_index(op.f("ix_data_item_records_observed_at"), table_name="data_item_records")
    op.drop_index(op.f("ix_data_item_records_key_hash"), table_name="data_item_records")
    op.drop_index(op.f("ix_data_item_records_data_item_code"), table_name="data_item_records")
    op.drop_index(op.f("ix_data_item_records_created_at"), table_name="data_item_records")
    op.drop_table("data_item_records")
