"""增加券商公司行动实际结算与匹配证据

Revision ID: 20260720_0080
Revises: 20260720_0079
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260720_0080"
down_revision: str | None = "20260720_0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "broker_statement_imports",
        sa.Column(
            "corporate_action_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_table(
        "corporate_action_broker_settlements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("entitlement_id", sa.String(length=36), nullable=False),
        sa.Column("statement_import_id", sa.String(length=36), nullable=False),
        sa.Column("statement_entry_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("broker_type", sa.String(length=40), nullable=False),
        sa.Column("external_event_id", sa.String(length=160), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("actual_gross_cash", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column("actual_tax", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column(
            "actual_cash_in_lieu",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("actual_net_cash", sa.Numeric(precision=24, scale=4), nullable=False),
        sa.Column(
            "actual_share_quantity",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column("match_status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("differences", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("materialized_cash_movement_id", sa.String(length=36)),
        sa.Column("resolution_note", sa.Text()),
        sa.Column("resolved_by_user_id", sa.String(length=36)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "actual_gross_cash >= 0 AND actual_tax >= 0 "
            "AND actual_cash_in_lieu >= 0 AND actual_net_cash >= 0",
            name="ck_corporate_action_broker_settlements_nonnegative_cash",
        ),
        sa.CheckConstraint(
            "actual_tax <= actual_gross_cash",
            name="ck_corporate_action_broker_settlements_tax_not_above_gross",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["entitlement_id"],
            ["corporate_action_entitlements.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["materialized_cash_movement_id"],
            ["cash_movements.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["statement_entry_id"],
            ["broker_statement_entries.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["statement_import_id"],
            ["broker_statement_imports.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "statement_entry_id",
            name="uq_corporate_action_broker_settlements_statement_entry",
        ),
        sa.UniqueConstraint(
            "entitlement_id",
            name="uq_corporate_action_broker_settlements_entitlement",
        ),
        sa.UniqueConstraint(
            "account_id",
            "broker_type",
            "external_event_id",
            name="uq_corporate_action_broker_settlements_external_event",
        ),
    )
    for column in (
        "entitlement_id",
        "statement_import_id",
        "statement_entry_id",
        "account_id",
        "broker_type",
        "external_event_id",
        "settlement_date",
        "match_status",
        "review_status",
        "materialized_cash_movement_id",
        "resolved_by_user_id",
    ):
        op.create_index(
            op.f(f"ix_corporate_action_broker_settlements_{column}"),
            "corporate_action_broker_settlements",
            [column],
        )
    op.create_index(
        "ix_corporate_action_broker_settlements_entitlement_status",
        "corporate_action_broker_settlements",
        ["entitlement_id", "match_status", "review_status"],
    )
    with op.batch_alter_table("broker_statement_entries") as batch_op:
        batch_op.add_column(
            sa.Column(
                "materialized_corporate_action_settlement_id",
                sa.String(length=36),
            )
        )
        batch_op.create_foreign_key(
            "fk_broker_statement_entries_corporate_action_settlement",
            "corporate_action_broker_settlements",
            ["materialized_corporate_action_settlement_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            op.f(
                "ix_broker_statement_entries_materialized_corporate_action_settlement_id"
            ),
            ["materialized_corporate_action_settlement_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("broker_statement_entries") as batch_op:
        batch_op.drop_index(
            op.f(
                "ix_broker_statement_entries_materialized_corporate_action_settlement_id"
            )
        )
        batch_op.drop_constraint(
            "fk_broker_statement_entries_corporate_action_settlement",
            type_="foreignkey",
        )
        batch_op.drop_column("materialized_corporate_action_settlement_id")
    op.drop_table("corporate_action_broker_settlements")
    op.drop_column("broker_statement_imports", "corporate_action_count")
