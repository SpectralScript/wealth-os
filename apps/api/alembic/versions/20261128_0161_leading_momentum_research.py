"""保存主线龙头冻结截面和独立复核摘要。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0161"
down_revision = "20261128_0160"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("leading_research", sa.JSON(), nullable=True))
    op.add_column("research_hypotheses", sa.Column("leading_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("research_hypotheses", "leading_summary")
    op.drop_column("research_hypotheses", "leading_research")
