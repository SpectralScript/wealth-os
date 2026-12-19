"""封存旧模拟实例，按来源保存历史回放增量。"""

import sqlalchemy as sa

from alembic import op

revision = "20261213_0191"
down_revision = "20261212_0190"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resonance_replay_days",
        sa.Column("source", sa.String(64), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
    )
    op.execute(
        "UPDATE resonance_runs SET active_key=NULL, stopped_at=CURRENT_TIMESTAMP, "
        "updated_at=CURRENT_TIMESTAMP, version=version+1 "
        "WHERE mode='paper' AND active_key IS NOT NULL"
    )
    op.execute(
        "UPDATE strategy_portfolios SET status='archived', revision=revision+1 "
        "WHERE status IN ('running','paused')"
    )


def downgrade() -> None:
    op.drop_table("resonance_replay_days")
