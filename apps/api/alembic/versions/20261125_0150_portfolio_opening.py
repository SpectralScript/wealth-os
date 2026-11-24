"""保存真实账户期初与修正版本。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0150"
down_revision = "20261125_0149"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portfolio_opening_facts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("previous_id", sa.String(36), sa.ForeignKey("portfolio_opening_facts.id")),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.UniqueConstraint("account_id", "version", name="uq_portfolio_opening_version"),
        sa.UniqueConstraint("account_id", "request_key", name="uq_portfolio_opening_request"),
        sa.UniqueConstraint("previous_id", name="uq_portfolio_opening_successor"),
    )


def downgrade() -> None:
    # 有账本投影时，删除版本表会切断现金和成本批次的来源。
    if op.get_bind().execute(sa.text("SELECT 1 FROM portfolio_opening_facts LIMIT 1")).first():
        raise RuntimeError("已有期初事实，请通过备份恢复保留完整账本。")
    op.drop_table("portfolio_opening_facts")
