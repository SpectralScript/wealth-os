"""为再平衡与订单冻结市场状态数据产品引用

Revision ID: 20260724_0092
Revises: 20260724_0091
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260724_0092"
down_revision: str | None = "20260724_0091"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table_name in ("rebalance_proposals", "order_plans"):
        op.add_column(
            table_name,
            sa.Column(
                "market_state_dataset_refs",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            ),
        )


def downgrade() -> None:
    for table_name in ("order_plans", "rebalance_proposals"):
        op.drop_column(table_name, "market_state_dataset_refs")
