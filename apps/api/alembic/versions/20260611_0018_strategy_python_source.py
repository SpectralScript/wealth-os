"""策略版本源码元数据

Revision ID: 20260611_0018
Revises: 20260531_0017
Create Date: 2026-06-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260611_0018"
down_revision: str | None = "20260531_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "strategy_versions",
        sa.Column(
            "language",
            sa.String(length=40),
            nullable=False,
            server_default="builtin",
        ),
    )
    op.add_column("strategy_versions", sa.Column("source_code", sa.Text(), nullable=True))
    op.add_column(
        "strategy_versions",
        sa.Column(
            "runtime",
            sa.String(length=80),
            nullable=False,
            server_default="signal_engine_v1",
        ),
    )
    op.add_column(
        "strategy_versions",
        sa.Column(
            "data_items",
            sa.JSON(),
            nullable=False,
            server_default='["cn_a_daily_bars"]',
        ),
    )


def downgrade() -> None:
    op.drop_column("strategy_versions", "data_items")
    op.drop_column("strategy_versions", "runtime")
    op.drop_column("strategy_versions", "source_code")
    op.drop_column("strategy_versions", "language")
