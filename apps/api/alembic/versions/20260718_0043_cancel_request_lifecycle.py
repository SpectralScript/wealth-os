"""增加券商撤单请求生命周期

Revision ID: 20260718_0043
Revises: 20260718_0042
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0043"
down_revision: str | None = "20260718_0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "cancel_requested_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("cancel_request_reason", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "broker_cancel_request_id",
                sa.String(length=160),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_column("broker_cancel_request_id")
        batch_op.drop_column("cancel_request_reason")
        batch_op.drop_column("cancel_requested_at")
