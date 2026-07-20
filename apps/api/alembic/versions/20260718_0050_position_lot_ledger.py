"""增加持仓批次与策略归属账本

Revision ID: 20260718_0050
Revises: 20260718_0049
Create Date: 2026-07-18
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0050"
down_revision: str | None = "20260718_0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.add_column(
            sa.Column(
                "ownership_allocation",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )

    op.create_table(
        "position_lots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("opened_by_trade_id", sa.String(length=36), nullable=True),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=True),
        sa.Column("strategy_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_run_id", sa.String(length=36), nullable=True),
        sa.Column("strategy_code", sa.String(length=80), nullable=True),
        sa.Column("strategy_version", sa.String(length=40), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("remaining_quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(24, 8), nullable=False),
        sa.Column("original_cost_basis", sa.Numeric(24, 4), nullable=False),
        sa.Column("remaining_cost_basis", sa.Numeric(24, 4), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("original_quantity > 0", name="ck_position_lots_original_quantity"),
        sa.CheckConstraint(
            "remaining_quantity >= 0 AND remaining_quantity <= original_quantity",
            name="ck_position_lots_remaining_quantity",
        ),
        sa.CheckConstraint(
            "original_cost_basis >= 0 AND remaining_cost_basis >= 0",
            name="ck_position_lots_cost_basis",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["opened_by_trade_id"],
            ["trades.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_id"],
            ["strategies.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_run_id"],
            ["strategy_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_position_lots_account_instrument_status",
        "position_lots",
        ["account_id", "instrument_id", "status"],
    )
    op.create_index("ix_position_lots_portfolio_id", "position_lots", ["portfolio_id"])
    op.create_index("ix_position_lots_opened_by_trade_id", "position_lots", ["opened_by_trade_id"])
    op.create_index(
        "ix_position_lots_strategy_version_id",
        "position_lots",
        ["strategy_version_id"],
    )

    op.create_table(
        "trade_lot_allocations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("trade_id", sa.String(length=36), nullable=False),
        sa.Column("position_lot_id", sa.String(length=36), nullable=False),
        sa.Column("allocation_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 4), nullable=False),
        sa.Column("cost_basis", sa.Numeric(24, 4), nullable=False),
        sa.Column("proceeds", sa.Numeric(24, 4), nullable=False),
        sa.Column("fee", sa.Numeric(24, 4), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(24, 4), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_trade_lot_allocations_quantity"),
        sa.ForeignKeyConstraint(
            ["position_lot_id"],
            ["position_lots.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trade_id"],
            ["trades.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "trade_id",
            "position_lot_id",
            "allocation_type",
            name="uq_trade_lot_allocation",
        ),
    )
    op.create_index(
        "ix_trade_lot_allocations_trade_id",
        "trade_lot_allocations",
        ["trade_id"],
    )
    op.create_index(
        "ix_trade_lot_allocations_position_lot_id",
        "trade_lot_allocations",
        ["position_lot_id"],
    )

    _backfill_existing_positions()


def _backfill_existing_positions() -> None:
    bind = op.get_bind()
    position_lots = sa.table(
        "position_lots",
        sa.column("id", sa.String()),
        sa.column("portfolio_id", sa.String()),
        sa.column("account_id", sa.String()),
        sa.column("instrument_id", sa.String()),
        sa.column("opened_by_trade_id", sa.String()),
        sa.column("source_type", sa.String()),
        sa.column("source_id", sa.String()),
        sa.column("strategy_id", sa.String()),
        sa.column("strategy_version_id", sa.String()),
        sa.column("strategy_run_id", sa.String()),
        sa.column("strategy_code", sa.String()),
        sa.column("strategy_version", sa.String()),
        sa.column("opened_at", sa.DateTime(timezone=True)),
        sa.column("original_quantity", sa.Numeric()),
        sa.column("remaining_quantity", sa.Numeric()),
        sa.column("unit_cost", sa.Numeric()),
        sa.column("original_cost_basis", sa.Numeric()),
        sa.column("remaining_cost_basis", sa.Numeric()),
        sa.column("currency", sa.String()),
        sa.column("status", sa.String()),
        sa.column("provenance", sa.JSON()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    rows = bind.execute(
        sa.text(
            """
            SELECT
                p.id,
                p.portfolio_id,
                p.account_id,
                p.instrument_id,
                p.quantity,
                p.average_cost,
                p.created_at,
                p.updated_at,
                a.currency
            FROM positions AS p
            JOIN accounts AS a ON a.id = p.account_id
            WHERE p.quantity > 0 AND p.instrument_id IS NOT NULL
            """
        )
    ).mappings()
    for row in rows:
        cost_basis = row["quantity"] * row["average_cost"]
        bind.execute(
            position_lots.insert().values(
                id=str(uuid4()),
                portfolio_id=row["portfolio_id"],
                account_id=row["account_id"],
                instrument_id=row["instrument_id"],
                opened_by_trade_id=None,
                source_type="unassigned_import",
                source_id=row["id"],
                strategy_id=None,
                strategy_version_id=None,
                strategy_run_id=None,
                strategy_code=None,
                strategy_version=None,
                opened_at=row["created_at"],
                original_quantity=row["quantity"],
                remaining_quantity=row["quantity"],
                unit_cost=row["average_cost"],
                original_cost_basis=cost_basis,
                remaining_cost_basis=cost_basis,
                currency=row["currency"],
                status="open",
                provenance={
                    "model_version": "position-lot-fifo-v1",
                    "backfill": "position_average_cost",
                    "position_id": row["id"],
                },
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
        )


def downgrade() -> None:
    op.drop_index(
        "ix_trade_lot_allocations_position_lot_id",
        table_name="trade_lot_allocations",
    )
    op.drop_index("ix_trade_lot_allocations_trade_id", table_name="trade_lot_allocations")
    op.drop_table("trade_lot_allocations")
    op.drop_index("ix_position_lots_strategy_version_id", table_name="position_lots")
    op.drop_index("ix_position_lots_opened_by_trade_id", table_name="position_lots")
    op.drop_index("ix_position_lots_portfolio_id", table_name="position_lots")
    op.drop_index("ix_position_lots_account_instrument_status", table_name="position_lots")
    op.drop_table("position_lots")
    with op.batch_alter_table("order_plans") as batch_op:
        batch_op.drop_column("ownership_allocation")
