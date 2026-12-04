"""为受管盘后订阅增加全市场样本范围。"""

import sqlalchemy as sa

from alembic import op

revision = "20261204_0185"
down_revision = "20261204_0184"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "factor_close_feeds",
        sa.Column("market_wide", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("factor_close_feeds", "market_wide")
