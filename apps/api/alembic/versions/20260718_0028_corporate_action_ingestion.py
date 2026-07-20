"""公司行动接入与复权因子不可变版本

Revision ID: 20260718_0028
Revises: 20260718_0027
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0028"
down_revision: str | None = "20260718_0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("adjustment_factors") as batch_op:
        batch_op.add_column(
            sa.Column("source_hash", sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column("known_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.execute(
        sa.text(
            "UPDATE adjustment_factors "
            "SET source_hash = 'legacy-' || id, "
            "known_at = created_at, "
            "ingested_at = created_at "
            "WHERE source_hash IS NULL"
        )
    )

    with op.batch_alter_table("adjustment_factors") as batch_op:
        batch_op.alter_column(
            "source_hash",
            existing_type=sa.String(length=64),
            nullable=False,
        )
        batch_op.alter_column(
            "known_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        batch_op.alter_column(
            "ingested_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        batch_op.drop_constraint(
            "uq_adjustment_factors_identity",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_adjustment_factor_version",
            [
                "provider_id",
                "market",
                "symbol",
                "trade_date",
                "source_hash",
            ],
        )
        batch_op.create_index(
            "ix_adjustment_factors_source_hash",
            ["source_hash"],
        )
        batch_op.create_index(
            "ix_adjustment_factors_known_at",
            ["known_at"],
        )
        batch_op.create_index(
            "ix_adjustment_factors_ingested_at",
            ["ingested_at"],
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM adjustment_factors WHERE id IN ("
            "SELECT id FROM ("
            "SELECT id, ROW_NUMBER() OVER ("
            "PARTITION BY market, symbol, trade_date "
            "ORDER BY known_at DESC, ingested_at DESC, created_at DESC"
            ") AS version_rank FROM adjustment_factors"
            ") AS ranked WHERE version_rank > 1)"
        )
    )
    with op.batch_alter_table("adjustment_factors") as batch_op:
        batch_op.drop_index("ix_adjustment_factors_ingested_at")
        batch_op.drop_index("ix_adjustment_factors_known_at")
        batch_op.drop_index("ix_adjustment_factors_source_hash")
        batch_op.drop_constraint(
            "uq_adjustment_factor_version",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_adjustment_factors_identity",
            ["market", "symbol", "trade_date"],
        )
        batch_op.drop_column("ingested_at")
        batch_op.drop_column("known_at")
        batch_op.drop_column("source_hash")
