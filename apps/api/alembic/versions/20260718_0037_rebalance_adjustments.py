"""增加再平衡建议人工调整版本

Revision ID: 20260718_0037
Revises: 20260718_0036
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0037"
down_revision: str | None = "20260718_0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.add_column(
            sa.Column("recommended_quantity", sa.Numeric(24, 4), nullable=True)
        )
        batch_op.add_column(
            sa.Column("recommendation_status", sa.String(length=40), nullable=True)
        )
        batch_op.add_column(
            sa.Column("recommendation_reason", sa.Text(), nullable=True)
        )
    op.execute(
        """
        UPDATE rebalance_legs
        SET recommended_quantity = suggested_quantity,
            recommendation_status = status,
            recommendation_reason = reason
        """
    )
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.alter_column("recommended_quantity", nullable=False)
        batch_op.alter_column("recommendation_status", nullable=False)
        batch_op.create_index(
            "ix_rebalance_legs_recommendation_status",
            ["recommendation_status"],
        )

    op.create_table(
        "rebalance_adjustments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("proposal_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["rebalance_proposals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "proposal_id",
            "version",
            name="uq_rebalance_adjustments_proposal_version",
        ),
    )
    op.create_index(
        "ix_rebalance_adjustments_proposal_id",
        "rebalance_adjustments",
        ["proposal_id"],
    )
    op.create_index(
        "ix_rebalance_adjustments_created_by_user_id",
        "rebalance_adjustments",
        ["created_by_user_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_rebalance_adjustments_created_by_user_id",
        table_name="rebalance_adjustments",
    )
    op.drop_index(
        "ix_rebalance_adjustments_proposal_id",
        table_name="rebalance_adjustments",
    )
    op.drop_table("rebalance_adjustments")
    with op.batch_alter_table("rebalance_legs") as batch_op:
        batch_op.drop_index("ix_rebalance_legs_recommendation_status")
        batch_op.drop_column("recommendation_reason")
        batch_op.drop_column("recommendation_status")
        batch_op.drop_column("recommended_quantity")
