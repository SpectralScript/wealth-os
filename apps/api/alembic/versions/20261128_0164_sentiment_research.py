"""保存 F1、F2 冻结证据、历史分组和轻量摘要。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0164"
down_revision = "20261128_0163"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("sentiment_research", sa.JSON(), nullable=True))
    op.add_column("research_hypotheses", sa.Column("sentiment_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("research_hypotheses", "sentiment_summary")
    op.drop_column("research_hypotheses", "sentiment_research")
