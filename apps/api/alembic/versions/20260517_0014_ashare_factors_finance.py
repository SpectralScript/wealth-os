"""A 股复权因子和基础财务表

Revision ID: 20260517_0014
Revises: 20260517_0013
Create Date: 2026-05-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260517_0014"
down_revision: str | None = "20260517_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "adjustment_factors",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("adj_factor", sa.Numeric(18, 8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "market",
            "symbol",
            "trade_date",
            name="uq_adjustment_factors_identity",
        ),
    )
    op.create_index(op.f("ix_adjustment_factors_market"), "adjustment_factors", ["market"])
    op.create_index(
        op.f("ix_adjustment_factors_provider_id"),
        "adjustment_factors",
        ["provider_id"],
    )
    op.create_index(op.f("ix_adjustment_factors_symbol"), "adjustment_factors", ["symbol"])
    op.create_index(
        op.f("ix_adjustment_factors_trade_date"),
        "adjustment_factors",
        ["trade_date"],
    )

    op.create_table(
        "finance_basic",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("announcement_date", sa.Date(), nullable=True),
        sa.Column("eps", sa.Numeric(18, 6), nullable=True),
        sa.Column("bps", sa.Numeric(18, 6), nullable=True),
        sa.Column("roe", sa.Numeric(18, 6), nullable=True),
        sa.Column("roa", sa.Numeric(18, 6), nullable=True),
        sa.Column("gross_profit_margin", sa.Numeric(18, 6), nullable=True),
        sa.Column("net_profit_margin", sa.Numeric(18, 6), nullable=True),
        sa.Column("debt_to_assets", sa.Numeric(18, 6), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "market",
            "symbol",
            "period_end",
            name="uq_finance_basic_identity",
        ),
    )
    op.create_index(
        op.f("ix_finance_basic_announcement_date"),
        "finance_basic",
        ["announcement_date"],
    )
    op.create_index(op.f("ix_finance_basic_market"), "finance_basic", ["market"])
    op.create_index(op.f("ix_finance_basic_period_end"), "finance_basic", ["period_end"])
    op.create_index(op.f("ix_finance_basic_provider_id"), "finance_basic", ["provider_id"])
    op.create_index(op.f("ix_finance_basic_symbol"), "finance_basic", ["symbol"])


def downgrade() -> None:
    op.drop_index(op.f("ix_finance_basic_symbol"), table_name="finance_basic")
    op.drop_index(op.f("ix_finance_basic_provider_id"), table_name="finance_basic")
    op.drop_index(op.f("ix_finance_basic_period_end"), table_name="finance_basic")
    op.drop_index(op.f("ix_finance_basic_market"), table_name="finance_basic")
    op.drop_index(op.f("ix_finance_basic_announcement_date"), table_name="finance_basic")
    op.drop_table("finance_basic")

    op.drop_index(op.f("ix_adjustment_factors_trade_date"), table_name="adjustment_factors")
    op.drop_index(op.f("ix_adjustment_factors_symbol"), table_name="adjustment_factors")
    op.drop_index(op.f("ix_adjustment_factors_provider_id"), table_name="adjustment_factors")
    op.drop_index(op.f("ix_adjustment_factors_market"), table_name="adjustment_factors")
    op.drop_table("adjustment_factors")
