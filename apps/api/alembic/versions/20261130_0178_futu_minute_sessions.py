"""按来源版本和交易日保存富途分钟行情。"""

import sqlalchemy as sa

from alembic import op

revision = "20261130_0178"
down_revision = "20261129_0177"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "futu_minute_sessions",
        sa.Column(
            "source_id",
            sa.String(36),
            sa.ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("source_revision", sa.Integer(), primary_key=True),
        sa.Column("stock_id", sa.BigInteger(), primary_key=True),
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("rows", sa.LargeBinary(), nullable=False),
        sa.Column("live_checked_at", sa.DateTime(timezone=True)),
        sa.Column("history_checked_at", sa.DateTime(timezone=True)),
        sa.Column("history_final", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("futu_minute_sessions")
