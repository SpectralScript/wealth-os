"""缩量共振模拟与实盘跟踪记录。"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0186"
down_revision = "20261204_0185"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resonance_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("mode", sa.String(12), nullable=False),
        sa.Column("strategy", sa.String(12), nullable=False),
        sa.Column("active_key", sa.String(60), unique=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("resonance_runs")
