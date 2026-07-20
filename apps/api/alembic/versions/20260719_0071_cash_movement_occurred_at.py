"""增加现金流水真实发生时间

Revision ID: 20260719_0071
Revises: 20260719_0070
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0071"
down_revision: str | None = "20260719_0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cash_movements",
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("cash_movements", "occurred_at")
