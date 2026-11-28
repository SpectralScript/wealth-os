"""保存个股残差反转的冻结截面、事件来源和轻量摘要。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0163"
down_revision = "20261128_0162"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("reversal_research", sa.JSON(), nullable=True))
    op.add_column("research_hypotheses", sa.Column("reversal_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("research_hypotheses", "reversal_summary")
    op.drop_column("research_hypotheses", "reversal_research")
