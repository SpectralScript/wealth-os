"""保存超跌修复截面和独立研究摘要。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0162"
down_revision = "20261128_0161"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("recovery_research", sa.JSON(), nullable=True))
    op.add_column("research_hypotheses", sa.Column("recovery_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("research_hypotheses", "recovery_summary")
    op.drop_column("research_hypotheses", "recovery_research")
