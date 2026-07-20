"""通用数据项时间点语义与不可变版本

Revision ID: 20260718_0025
Revises: 20260718_0024
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0025"
down_revision: str | None = "20260718_0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_item_records",
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "data_item_records",
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "data_item_records",
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE data_item_records "
            "SET effective_at = observed_at, "
            "known_at = observed_at, "
            "ingested_at = created_at"
        )
    )
    with op.batch_alter_table("data_item_records") as batch_op:
        batch_op.alter_column("effective_at", nullable=False)
        batch_op.alter_column("known_at", nullable=False)
        batch_op.alter_column("ingested_at", nullable=False)
        batch_op.drop_constraint(
            "uq_data_item_record_identity",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_data_item_record_version",
            [
                "data_item_code",
                "provider_code",
                "key_hash",
                "source_hash",
            ],
        )
        batch_op.create_index(
            "ix_data_item_records_effective_at",
            ["effective_at"],
        )
        batch_op.create_index(
            "ix_data_item_records_known_at",
            ["known_at"],
        )
        batch_op.create_index(
            "ix_data_item_records_ingested_at",
            ["ingested_at"],
        )


def downgrade() -> None:
    # 回退到单版本模型前，每个逻辑 key 只保留最新已知版本。
    op.execute(
        sa.text(
            "DELETE FROM data_item_records WHERE id IN ("
            "SELECT id FROM ("
            "SELECT id, ROW_NUMBER() OVER ("
            "PARTITION BY data_item_code, provider_code, key_hash "
            "ORDER BY known_at DESC, ingested_at DESC, created_at DESC"
            ") AS version_rank FROM data_item_records"
            ") AS ranked WHERE version_rank > 1)"
        )
    )
    with op.batch_alter_table("data_item_records") as batch_op:
        batch_op.drop_index("ix_data_item_records_ingested_at")
        batch_op.drop_index("ix_data_item_records_known_at")
        batch_op.drop_index("ix_data_item_records_effective_at")
        batch_op.drop_constraint(
            "uq_data_item_record_version",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_data_item_record_identity",
            ["data_item_code", "provider_code", "key_hash"],
        )
        batch_op.drop_column("ingested_at")
        batch_op.drop_column("known_at")
        batch_op.drop_column("effective_at")
