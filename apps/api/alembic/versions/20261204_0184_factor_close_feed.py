"""为指定账号登记盘后因子标准数据订阅。"""

import sqlalchemy as sa

from alembic import op

revision = "20261204_0184"
down_revision = "20261204_0183"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "factor_close_feeds",
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column(
            "source_id",
            sa.String(36),
            sa.ForeignKey("source_control_connections.id"),
            nullable=False,
        ),
        sa.Column("symbols", sa.JSON(), nullable=False),
        sa.Column("history_days", sa.Integer(), nullable=False),
        sa.Column("ready_through", sa.Date(), nullable=True),
        sa.Column("sample_start", sa.Date(), nullable=True),
        sa.Column("workspace_key", sa.String(64), nullable=True),
        sa.Column("source_revision", sa.Integer(), nullable=True),
        sa.Column("versions", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("factor_close_feeds")
