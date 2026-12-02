"""保存股票聚类的盘后快照和可重放输入。"""

import sqlalchemy as sa

from alembic import op

revision = "20261202_0181"
down_revision = "20261202_0180"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_cluster_snapshots",
        sa.Column("source_key", sa.String(128), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("algorithm_version", sa.Integer(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("inputs", sa.LargeBinary(), nullable=False),
        sa.Column("results", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("source_key", "trade_date"),
    )


def downgrade() -> None:
    op.drop_table("stock_cluster_snapshots")
