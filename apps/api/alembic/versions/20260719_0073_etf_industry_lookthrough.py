"""增加 ETF 行业穿透冻结证据

Revision ID: 20260719_0073
Revises: 20260719_0072
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0073"
down_revision: str | None = "20260719_0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "target_positions",
        sa.Column(
            "industry_exposures",
            sa.JSON(),
            server_default="{}",
            nullable=False,
        ),
    )
    op.add_column(
        "target_positions",
        sa.Column(
            "industry_lookthrough",
            sa.JSON(),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("target_positions", "industry_lookthrough")
    op.drop_column("target_positions", "industry_exposures")
