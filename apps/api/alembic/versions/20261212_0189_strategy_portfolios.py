"""冻结策略组合及独立模拟账本。"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0189"
down_revision = "20261212_0188"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_portfolios",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("ledger", sa.JSON(), nullable=False),
        sa.Column("reviews", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.UniqueConstraint("owner", "digest", name="uq_strategy_portfolio_digest"),
    )


def downgrade() -> None:
    op.drop_table("strategy_portfolios")
