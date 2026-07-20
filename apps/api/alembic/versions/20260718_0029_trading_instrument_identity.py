"""交易主链关联永久证券标识

Revision ID: 20260718_0029
Revises: 20260718_0028
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0029"
down_revision: str | None = "20260718_0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table_name in ("order_plans", "orders", "trades", "positions"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.add_column(
                sa.Column("instrument_id", sa.String(length=36), nullable=True)
            )
            batch_op.create_foreign_key(
                f"fk_{table_name}_instrument_id",
                "instruments",
                ["instrument_id"],
                ["id"],
                ondelete="RESTRICT",
            )
            batch_op.create_index(
                f"ix_{table_name}_instrument_id",
                ["instrument_id"],
            )

    backfill_by_identifier("order_plans", "DATE(order_plans.created_at)")
    op.execute(
        sa.text(
            "UPDATE orders SET instrument_id = ("
            "SELECT order_plans.instrument_id FROM order_plans "
            "WHERE order_plans.id = orders.order_plan_id"
            ") WHERE instrument_id IS NULL"
        )
    )
    backfill_by_identifier(
        "orders",
        "DATE(COALESCE(orders.submitted_at, orders.created_at))",
    )
    op.execute(
        sa.text(
            "UPDATE trades SET instrument_id = ("
            "SELECT orders.instrument_id FROM orders WHERE orders.id = trades.order_id"
            ") WHERE instrument_id IS NULL"
        )
    )
    backfill_by_identifier("trades", "DATE(trades.traded_at)")
    op.execute(
        sa.text(
            "UPDATE positions SET instrument_id = ("
            "SELECT trades.instrument_id FROM trades "
            "WHERE trades.account_id = positions.account_id "
            "AND UPPER(trades.market) = UPPER(positions.market) "
            "AND UPPER(trades.symbol) = UPPER(positions.symbol) "
            "AND trades.instrument_id IS NOT NULL "
            "ORDER BY trades.traded_at DESC LIMIT 1"
            ") WHERE instrument_id IS NULL"
        )
    )
    backfill_by_identifier("positions", "DATE(positions.updated_at)")

    with op.batch_alter_table("positions") as batch_op:
        batch_op.drop_constraint(
            "uq_positions_account_identity",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_positions_account_instrument",
            ["account_id", "instrument_id"],
        )


def backfill_by_identifier(table_name: str, effective_date_expression: str) -> None:
    op.execute(
        sa.text(
            f"UPDATE {table_name} SET instrument_id = ("
            "SELECT ii.instrument_id "
            "FROM instrument_identifiers AS ii "
            "JOIN instruments AS i ON i.id = ii.instrument_id "
            "JOIN markets AS m ON m.id = i.market_id "
            f"WHERE UPPER(ii.value) = UPPER({table_name}.symbol) "
            "AND ii.identifier_type = 'ticker' "
            f"AND ii.valid_from <= {effective_date_expression} "
            f"AND (ii.valid_to IS NULL OR ii.valid_to >= {effective_date_expression}) "
            f"AND (UPPER(m.code) = UPPER({table_name}.market) "
            f"OR (m.code = 'CN' AND UPPER({table_name}.market) = 'CN_A') "
            f"OR (m.code = 'CN_A' AND UPPER({table_name}.market) = 'CN')) "
            "ORDER BY ii.known_at DESC, ii.ingested_at DESC "
            "LIMIT 1"
            ") WHERE instrument_id IS NULL"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("positions") as batch_op:
        batch_op.drop_constraint(
            "uq_positions_account_instrument",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            "uq_positions_account_identity",
            ["account_id", "market", "symbol"],
        )

    for table_name in ("positions", "trades", "orders", "order_plans"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_index(f"ix_{table_name}_instrument_id")
            batch_op.drop_constraint(
                f"fk_{table_name}_instrument_id",
                type_="foreignkey",
            )
            batch_op.drop_column("instrument_id")
