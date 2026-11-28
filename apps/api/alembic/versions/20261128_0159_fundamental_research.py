"""在研究假设版本中保存基本面输入及计算结果。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0159"
down_revision = "20261128_0158"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "research_hypotheses", sa.Column("fundamental_research", sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("research_hypotheses", "fundamental_research")
