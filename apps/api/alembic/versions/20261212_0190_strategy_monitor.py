"""单独保存策略组合运行摘要，目录无需加载账本。"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0190"
down_revision = "20261212_0189"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("strategy_portfolios", sa.Column("monitor", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("strategy_portfolios", "monitor")
