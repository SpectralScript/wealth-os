"""增加跨币种再平衡资金需求与换汇关联

Revision ID: 20260719_0067
Revises: 20260719_0066
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0067"
down_revision: str | None = "20260719_0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(
            sa.Column("base_currency", sa.String(length=8), nullable=True),
        )
    op.execute(
        """
        UPDATE rebalance_proposals
        SET base_currency = (
            SELECT portfolios.base_currency
            FROM portfolios
            WHERE portfolios.id = rebalance_proposals.portfolio_id
        )
        """
    )
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.alter_column(
            "base_currency",
            existing_type=sa.String(length=8),
            nullable=False,
        )

    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "currency",
                sa.String(length=8),
                nullable=False,
                server_default="CNY",
            ),
        )
        batch_op.add_column(
            sa.Column(
                "fx_rate",
                sa.Numeric(precision=24, scale=10),
                nullable=False,
                server_default="1",
            ),
        )

    op.create_table(
        "rebalance_fx_requirements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("proposal_id", sa.String(length=36), nullable=False),
        sa.Column("source_account_id", sa.String(length=36), nullable=False),
        sa.Column("destination_account_id", sa.String(length=36), nullable=False),
        sa.Column("source_currency", sa.String(length=8), nullable=False),
        sa.Column("destination_currency", sa.String(length=8), nullable=False),
        sa.Column(
            "required_destination_amount",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "estimated_source_sell_amount",
            sa.Numeric(precision=24, scale=4),
            nullable=False,
        ),
        sa.Column(
            "reference_rate",
            sa.Numeric(precision=24, scale=10),
            nullable=False,
        ),
        sa.Column("fx_rate_record_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("fx_conversion_plan_id", sa.String(length=36)),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["destination_account_id"],
            ["accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fx_conversion_plan_id"],
            ["fx_conversion_plans.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["fx_rate_record_id"],
            ["fx_rate_records.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["rebalance_proposals.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_account_id"],
            ["accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "fx_conversion_plan_id",
            name="uq_rebalance_fx_requirements_fx_conversion_plan_id",
        ),
        sa.UniqueConstraint(
            "proposal_id",
            "destination_currency",
            name="uq_rebalance_fx_requirements_proposal_currency",
        ),
    )
    for column in (
        "proposal_id",
        "source_account_id",
        "destination_account_id",
        "fx_rate_record_id",
        "status",
        "fx_conversion_plan_id",
    ):
        op.create_index(
            op.f(f"ix_rebalance_fx_requirements_{column}"),
            "rebalance_fx_requirements",
            [column],
            unique=False,
        )

    with op.batch_alter_table("fx_conversion_plans") as batch_op:
        batch_op.add_column(
            sa.Column("rebalance_proposal_id", sa.String(length=36)),
        )
        batch_op.add_column(
            sa.Column("rebalance_fx_requirement_id", sa.String(length=36)),
        )
        batch_op.create_foreign_key(
            "fk_fx_conversion_plans_rebalance_proposal_id",
            "rebalance_proposals",
            ["rebalance_proposal_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            op.f("ix_fx_conversion_plans_rebalance_proposal_id"),
            ["rebalance_proposal_id"],
            unique=False,
        )
        batch_op.create_index(
            op.f("ix_fx_conversion_plans_rebalance_fx_requirement_id"),
            ["rebalance_fx_requirement_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("fx_conversion_plans") as batch_op:
        batch_op.drop_index(
            op.f("ix_fx_conversion_plans_rebalance_fx_requirement_id")
        )
        batch_op.drop_index(
            op.f("ix_fx_conversion_plans_rebalance_proposal_id")
        )
        batch_op.drop_constraint(
            "fk_fx_conversion_plans_rebalance_proposal_id",
            type_="foreignkey",
        )
        batch_op.drop_column("rebalance_fx_requirement_id")
        batch_op.drop_column("rebalance_proposal_id")

    for column in reversed(
        (
            "proposal_id",
            "source_account_id",
            "destination_account_id",
            "fx_rate_record_id",
            "status",
            "fx_conversion_plan_id",
        )
    ):
        op.drop_index(
            op.f(f"ix_rebalance_fx_requirements_{column}"),
            table_name="rebalance_fx_requirements",
        )
    op.drop_table("rebalance_fx_requirements")
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_column("fx_rate")
        batch_op.drop_column("currency")
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.drop_column("base_currency")
