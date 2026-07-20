"""核心市场数据关联永久证券标识

Revision ID: 20260718_0027
Revises: 20260718_0026
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0027"
down_revision: str | None = "20260718_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table_name in ("daily_bars", "adjustment_factors", "finance_basic"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.add_column(
                sa.Column("instrument_id", sa.String(length=36), nullable=True)
            )
            batch_op.create_foreign_key(
                f"fk_{table_name}_instrument_id",
                "instruments",
                ["instrument_id"],
                ["id"],
                ondelete="SET NULL",
            )
            batch_op.create_index(
                f"ix_{table_name}_instrument_id",
                ["instrument_id"],
            )

    backfill_instrument_links("daily_bars", "trade_date")
    backfill_instrument_links("adjustment_factors", "trade_date")
    backfill_instrument_links("finance_basic", "period_end")


def backfill_instrument_links(table_name: str, effective_date_column: str) -> None:
    op.execute(
        sa.text(
            f"UPDATE {table_name} SET instrument_id = ("
            "SELECT ii.instrument_id "
            "FROM instrument_identifiers AS ii "
            "JOIN instruments AS i ON i.id = ii.instrument_id "
            "JOIN markets AS m ON m.id = i.market_id "
            f"WHERE UPPER(ii.value) = UPPER({table_name}.symbol) "
            "AND ii.identifier_type = 'ticker' "
            f"AND ii.valid_from <= {table_name}.{effective_date_column} "
            f"AND (ii.valid_to IS NULL OR ii.valid_to >= {table_name}.{effective_date_column}) "
            f"AND (m.code = {table_name}.market "
            f"OR (m.code = 'CN' AND {table_name}.market = 'CN_A') "
            f"OR (m.code = 'CN_A' AND {table_name}.market = 'CN')) "
            "ORDER BY ii.known_at DESC, ii.ingested_at DESC "
            "LIMIT 1"
            ") WHERE instrument_id IS NULL"
        )
    )


def downgrade() -> None:
    for table_name in ("finance_basic", "adjustment_factors", "daily_bars"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_index(f"ix_{table_name}_instrument_id")
            batch_op.drop_constraint(
                f"fk_{table_name}_instrument_id",
                type_="foreignkey",
            )
            batch_op.drop_column("instrument_id")
