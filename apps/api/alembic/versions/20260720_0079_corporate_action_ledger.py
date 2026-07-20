"""增加公司行动权益与账本事件

Revision ID: 20260720_0079
Revises: 20260720_0078
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0079"
down_revision: str | None = "20260720_0078"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "corporate_action_entitlements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("portfolio_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("corporate_action_id", sa.String(length=36), nullable=False),
        sa.Column("instrument_id", sa.String(length=36), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("source_event_id", sa.String(length=160), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("action_type", sa.String(length=40), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("payable_date", sa.Date()),
        sa.Column("share_delivery_date", sa.Date()),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("quantity_basis", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("gross_cash_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("estimated_tax_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("net_cash_amount", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("share_quantity", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("price_adjustment_policy", sa.String(length=80), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("terms", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("accrued_at", sa.DateTime(timezone=True)),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "quantity_basis >= 0 AND gross_cash_amount >= 0 "
            "AND estimated_tax_amount >= 0 AND net_cash_amount >= 0 "
            "AND share_quantity > -quantity_basis",
            name="ck_corporate_action_entitlements_valid_values",
        ),
        sa.CheckConstraint(
            "estimated_tax_amount <= gross_cash_amount",
            name="ck_corporate_action_entitlements_tax_not_above_gross",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["corporate_action_id"],
            ["corporate_actions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["instrument_id"], ["instruments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "corporate_action_id",
            "account_id",
            name="uq_corporate_action_entitlements_action_account",
        ),
    )
    for column in (
        "user_id",
        "portfolio_id",
        "account_id",
        "corporate_action_id",
        "instrument_id",
        "provider_code",
        "source_event_id",
        "source_hash",
        "action_type",
        "record_date",
        "ex_date",
        "payable_date",
        "share_delivery_date",
        "execution_mode",
        "status",
        "input_hash",
    ):
        op.create_index(
            op.f(f"ix_corporate_action_entitlements_{column}"),
            "corporate_action_entitlements",
            [column],
        )
    op.create_index(
        "ix_corporate_action_entitlements_portfolio_status",
        "corporate_action_entitlements",
        ["portfolio_id", "status", "ex_date"],
    )

    op.create_table(
        "corporate_action_ledger_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("entitlement_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("cash_delta", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "cash_delta >= 0",
            name="ck_corporate_action_ledger_events_nonnegative_cash",
        ),
        sa.ForeignKeyConstraint(
            ["entitlement_id"],
            ["corporate_action_entitlements.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "entitlement_id",
            "event_type",
            name="uq_corporate_action_ledger_events_entitlement_type",
        ),
    )
    for column in (
        "entitlement_id",
        "event_type",
        "effective_date",
        "input_hash",
    ):
        op.create_index(
            op.f(f"ix_corporate_action_ledger_events_{column}"),
            "corporate_action_ledger_events",
            [column],
        )

    op.create_table(
        "corporate_action_lot_allocations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("position_lot_id", sa.String(length=36), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column(
            "before_original_quantity",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "after_original_quantity",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "before_remaining_quantity",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "after_remaining_quantity",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "before_unit_cost",
            sa.Numeric(precision=24, scale=8),
            nullable=False,
        ),
        sa.Column(
            "after_unit_cost",
            sa.Numeric(precision=24, scale=8),
            nullable=False,
        ),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "quantity_delta <> 0",
            name="ck_corporate_action_lot_allocations_nonzero_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["corporate_action_ledger_events.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["position_lot_id"],
            ["position_lots.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "event_id",
            "position_lot_id",
            name="uq_corporate_action_lot_allocations_event_lot",
        ),
    )
    op.create_index(
        op.f("ix_corporate_action_lot_allocations_event_id"),
        "corporate_action_lot_allocations",
        ["event_id"],
    )
    op.create_index(
        op.f("ix_corporate_action_lot_allocations_position_lot_id"),
        "corporate_action_lot_allocations",
        ["position_lot_id"],
    )


def downgrade() -> None:
    op.drop_table("corporate_action_lot_allocations")
    op.drop_table("corporate_action_ledger_events")
    op.drop_table("corporate_action_entitlements")
