"""增加历史模拟尾部风险证据

Revision ID: 20260719_0070
Revises: 20260719_0069
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0070"
down_revision: str | None = "20260719_0069"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "risk_snapshots",
        sa.Column(
            "historical_tail_risk",
            sa.JSON(),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("risk_snapshots", "historical_tail_risk")
