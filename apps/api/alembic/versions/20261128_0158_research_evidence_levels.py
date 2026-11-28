"""记录 A 股研究证据层次和在观测前冻结的验证计划。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0158"
down_revision = "20261128_0157"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("research_hypotheses", sa.Column("validation_plan", sa.JSON(), nullable=True))
    op.add_column("research_conclusions", sa.Column("evidence_level", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("research_conclusions", "evidence_level")
    op.drop_column("research_hypotheses", "validation_plan")
