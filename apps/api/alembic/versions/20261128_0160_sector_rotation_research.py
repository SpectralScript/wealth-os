"""保存冻结行业轮动研究，列表单独读取复核摘要。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0160"
down_revision = "20261128_0159"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("rotation_research", sa.JSON(), nullable=True))
    op.add_column("research_hypotheses", sa.Column("rotation_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("research_hypotheses", "rotation_summary")
    op.drop_column("research_hypotheses", "rotation_research")
