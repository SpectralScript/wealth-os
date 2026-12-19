"""真实账户投资方法归属与策略启动依据。"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0188"
down_revision = "20261212_0187"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "method_allocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("command", sa.JSON(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.UniqueConstraint("account_id", "version", name="uq_method_version"),
        sa.UniqueConstraint("account_id", "request_key", name="uq_method_key"),
    )
    op.add_column("resonance_runs", sa.Column("admission", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("resonance_runs", "admission")
    op.drop_table("method_allocations")
