"""增加前瞻情景风险证据

Revision ID: 20260719_0072
Revises: 20260719_0071
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0072"
down_revision: str | None = "20260719_0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "risk_snapshots",
        sa.Column(
            "forward_scenario_risk",
            sa.JSON(),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("risk_snapshots", "forward_scenario_risk")
