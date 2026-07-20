"""增加版本化 FX 汇率与账本折算证据

Revision ID: 20260719_0053
Revises: 20260718_0052
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0053"
down_revision: str | None = "20260718_0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fx_rate_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("base_currency", sa.String(length=8), nullable=False),
        sa.Column("quote_currency", sa.String(length=8), nullable=False),
        sa.Column("rate_date", sa.Date(), nullable=False),
        sa.Column("rate", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("source_reference", sa.String(length=500), nullable=True),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("known_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "base_currency <> quote_currency",
            name="ck_fx_rate_records_distinct_pair",
        ),
        sa.CheckConstraint("rate > 0", name="ck_fx_rate_records_positive_rate"),
        sa.ForeignKeyConstraint(["provider_id"], ["data_providers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_id",
            "base_currency",
            "quote_currency",
            "rate_date",
            "source_hash",
            name="uq_fx_rate_records_version",
        ),
    )
    for column in (
        "provider_id",
        "base_currency",
        "quote_currency",
        "rate_date",
        "source_hash",
        "known_at",
        "ingested_at",
    ):
        op.create_index(f"ix_fx_rate_records_{column}", "fx_rate_records", [column])

    with op.batch_alter_table("portfolio_ledger_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column(
                "fx_rate_count",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )

    with op.batch_alter_table("account_ledger_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column(
                "fx_rate",
                sa.Numeric(precision=24, scale=10),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column(
                "previous_fx_rate",
                sa.Numeric(precision=24, scale=10),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column("fx_rate_record_id", sa.String(length=36), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "previous_fx_rate_record_id",
                sa.String(length=36),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "cash_balance_base",
                sa.Numeric(precision=24, scale=4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "available_cash_base",
                sa.Numeric(precision=24, scale=4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.create_foreign_key(
            "fk_account_ledger_snapshots_fx_rate_record",
            "fx_rate_records",
            ["fx_rate_record_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_account_ledger_snapshots_previous_fx_rate_record",
            "fx_rate_records",
            ["previous_fx_rate_record_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_account_ledger_snapshots_fx_rate_record_id",
            ["fx_rate_record_id"],
        )
        batch_op.create_index(
            "ix_account_ledger_snapshots_previous_fx_rate_record_id",
            ["previous_fx_rate_record_id"],
        )
    op.execute(
        sa.text(
            "UPDATE account_ledger_snapshots "
            "SET cash_balance_base = cash_balance, "
            "available_cash_base = available_cash"
        )
    )

    with op.batch_alter_table("position_ledger_snapshots") as batch_op:
        batch_op.add_column(
            sa.Column(
                "currency",
                sa.String(length=8),
                nullable=False,
                server_default="",
            )
        )
        batch_op.add_column(
            sa.Column(
                "fx_rate",
                sa.Numeric(precision=24, scale=10),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column(
                "previous_fx_rate",
                sa.Numeric(precision=24, scale=10),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(
            sa.Column("fx_rate_record_id", sa.String(length=36), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "previous_fx_rate_record_id",
                sa.String(length=36),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "market_value_base",
                sa.Numeric(precision=24, scale=4),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.create_foreign_key(
            "fk_position_ledger_snapshots_fx_rate_record",
            "fx_rate_records",
            ["fx_rate_record_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_position_ledger_snapshots_previous_fx_rate_record",
            "fx_rate_records",
            ["previous_fx_rate_record_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_position_ledger_snapshots_currency",
            ["currency"],
        )
        batch_op.create_index(
            "ix_position_ledger_snapshots_fx_rate_record_id",
            ["fx_rate_record_id"],
        )
        batch_op.create_index(
            "ix_position_ledger_snapshots_previous_fx_rate_record_id",
            ["previous_fx_rate_record_id"],
        )
    op.execute(
        sa.text(
            "UPDATE position_ledger_snapshots "
            "SET currency = ("
            "SELECT portfolio_ledger_snapshots.base_currency "
            "FROM portfolio_ledger_snapshots "
            "WHERE portfolio_ledger_snapshots.id = "
            "position_ledger_snapshots.ledger_snapshot_id"
            "), market_value_base = market_value"
        )
    )

    op.create_table(
        "fx_rate_ledger_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("ledger_snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("base_currency", sa.String(length=8), nullable=False),
        sa.Column("current_rate", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("previous_rate", sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column("current_record_id", sa.String(length=36), nullable=False),
        sa.Column("previous_record_id", sa.String(length=36), nullable=False),
        sa.Column("current_rate_date", sa.Date(), nullable=False),
        sa.Column("previous_rate_date", sa.Date(), nullable=False),
        sa.Column("conversion_method", sa.String(length=40), nullable=False),
        sa.CheckConstraint(
            "current_rate > 0 AND previous_rate > 0",
            name="ck_fx_rate_ledger_snapshots_positive_rates",
        ),
        sa.ForeignKeyConstraint(
            ["current_record_id"],
            ["fx_rate_records.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_snapshot_id"],
            ["portfolio_ledger_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["previous_record_id"],
            ["fx_rate_records.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ledger_snapshot_id",
            "currency",
            name="uq_fx_rate_ledger_snapshots_currency",
        ),
    )
    for column in (
        "ledger_snapshot_id",
        "currency",
        "base_currency",
        "current_record_id",
        "previous_record_id",
    ):
        op.create_index(
            f"ix_fx_rate_ledger_snapshots_{column}",
            "fx_rate_ledger_snapshots",
            [column],
        )

    with op.batch_alter_table("portfolio_ledger_snapshots") as batch_op:
        batch_op.alter_column("fx_rate_count", server_default=None)
    with op.batch_alter_table("account_ledger_snapshots") as batch_op:
        for column in (
            "fx_rate",
            "previous_fx_rate",
            "cash_balance_base",
            "available_cash_base",
        ):
            batch_op.alter_column(column, server_default=None)
    with op.batch_alter_table("position_ledger_snapshots") as batch_op:
        for column in (
            "currency",
            "fx_rate",
            "previous_fx_rate",
            "market_value_base",
        ):
            batch_op.alter_column(column, server_default=None)


def downgrade() -> None:
    op.drop_table("fx_rate_ledger_snapshots")
    with op.batch_alter_table("position_ledger_snapshots") as batch_op:
        batch_op.drop_index(
            "ix_position_ledger_snapshots_previous_fx_rate_record_id"
        )
        batch_op.drop_index("ix_position_ledger_snapshots_fx_rate_record_id")
        batch_op.drop_index("ix_position_ledger_snapshots_currency")
        batch_op.drop_constraint(
            "fk_position_ledger_snapshots_previous_fx_rate_record",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_position_ledger_snapshots_fx_rate_record",
            type_="foreignkey",
        )
        for column in (
            "market_value_base",
            "previous_fx_rate_record_id",
            "fx_rate_record_id",
            "previous_fx_rate",
            "fx_rate",
            "currency",
        ):
            batch_op.drop_column(column)
    with op.batch_alter_table("account_ledger_snapshots") as batch_op:
        batch_op.drop_index(
            "ix_account_ledger_snapshots_previous_fx_rate_record_id"
        )
        batch_op.drop_index("ix_account_ledger_snapshots_fx_rate_record_id")
        batch_op.drop_constraint(
            "fk_account_ledger_snapshots_previous_fx_rate_record",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_account_ledger_snapshots_fx_rate_record",
            type_="foreignkey",
        )
        for column in (
            "available_cash_base",
            "cash_balance_base",
            "previous_fx_rate_record_id",
            "fx_rate_record_id",
            "previous_fx_rate",
            "fx_rate",
        ):
            batch_op.drop_column(column)
    with op.batch_alter_table("portfolio_ledger_snapshots") as batch_op:
        batch_op.drop_column("fx_rate_count")
    op.drop_table("fx_rate_records")
