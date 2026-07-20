"""再平衡建议拒绝决策

Revision ID: 20260718_0032
Revises: 20260718_0031
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0032"
down_revision: str | None = "20260718_0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.add_column(sa.Column("rejection_reason", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("rebalance_proposals") as batch_op:
        batch_op.drop_column("rejected_at")
        batch_op.drop_column("rejection_reason")
