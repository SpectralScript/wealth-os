"""market master data

Revision ID: 20260514_0002
Revises: 20260513_0001
Create Date: 2026-05-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260514_0002"
down_revision: str | None = "20260513_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "markets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_markets_code"), "markets", ["code"], unique=True)

    op.create_table(
        "exchanges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "code", name="uq_exchanges_market_code"),
    )
    op.create_index(op.f("ix_exchanges_code"), "exchanges", ["code"], unique=False)
    op.create_index(op.f("ix_exchanges_market_id"), "exchanges", ["market_id"], unique=False)

    op.create_table(
        "instruments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("exchange_id", sa.String(length=36), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("instrument_type", sa.String(length=40), nullable=False),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("tick_size", sa.String(length=32), nullable=False),
        sa.Column("listing_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exchange_id"], ["exchanges.id"]),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "symbol", name="uq_instruments_market_symbol"),
    )
    op.create_index(
        op.f("ix_instruments_exchange_id"),
        "instruments",
        ["exchange_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruments_listing_status"),
        "instruments",
        ["listing_status"],
        unique=False,
    )
    op.create_index(op.f("ix_instruments_market_id"), "instruments", ["market_id"], unique=False)
    op.create_index(op.f("ix_instruments_symbol"), "instruments", ["symbol"], unique=False)

    op.create_table(
        "market_calendars",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "trade_date", name="uq_market_calendars_market_date"),
    )
    op.create_index(
        op.f("ix_market_calendars_market_id"),
        "market_calendars",
        ["market_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_market_calendars_trade_date"),
        "market_calendars",
        ["trade_date"],
        unique=False,
    )

    op.create_table(
        "market_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "name", name="uq_market_sessions_market_name"),
    )
    op.create_index(
        op.f("ix_market_sessions_market_id"),
        "market_sessions",
        ["market_id"],
        unique=False,
    )

    op.create_table(
        "market_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("exchange_id", sa.String(length=36), nullable=True),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["exchange_id"], ["exchanges.id"]),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "market_id",
            "exchange_id",
            "rule_code",
            "effective_from",
            name="uq_market_rules_version",
        ),
    )
    op.create_index(
        op.f("ix_market_rules_effective_from"),
        "market_rules",
        ["effective_from"],
        unique=False,
    )
    op.create_index(
        op.f("ix_market_rules_effective_to"),
        "market_rules",
        ["effective_to"],
        unique=False,
    )
    op.create_index(
        op.f("ix_market_rules_exchange_id"),
        "market_rules",
        ["exchange_id"],
        unique=False,
    )
    op.create_index(op.f("ix_market_rules_market_id"), "market_rules", ["market_id"], unique=False)
    op.create_index(op.f("ix_market_rules_rule_code"), "market_rules", ["rule_code"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_market_rules_rule_code"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_market_id"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_exchange_id"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_effective_to"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_effective_from"), table_name="market_rules")
    op.drop_table("market_rules")
    op.drop_index(op.f("ix_market_sessions_market_id"), table_name="market_sessions")
    op.drop_table("market_sessions")
    op.drop_index(op.f("ix_market_calendars_trade_date"), table_name="market_calendars")
    op.drop_index(op.f("ix_market_calendars_market_id"), table_name="market_calendars")
    op.drop_table("market_calendars")
    op.drop_index(op.f("ix_instruments_symbol"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_market_id"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_listing_status"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_exchange_id"), table_name="instruments")
    op.drop_table("instruments")
    op.drop_index(op.f("ix_exchanges_market_id"), table_name="exchanges")
    op.drop_index(op.f("ix_exchanges_code"), table_name="exchanges")
    op.drop_table("exchanges")
    op.drop_index(op.f("ix_markets_code"), table_name="markets")
    op.drop_table("markets")
