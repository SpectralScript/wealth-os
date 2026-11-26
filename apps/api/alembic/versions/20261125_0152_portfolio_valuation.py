"""保存固定账本与行情版本对应的估值回执。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0152"
down_revision = "20261125_0151"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portfolio_valuation_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("business_input", sa.JSON(), nullable=False),
        sa.Column("source_identity", sa.String(71), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("valuation", sa.JSON(), nullable=False),
        sa.UniqueConstraint("account_id", "input_hash", name="uq_portfolio_valuation_input"),
    )
    op.create_index(
        "ix_portfolio_valuation_account_id", "portfolio_valuation_records", ["account_id", "id"]
    )


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM portfolio_valuation_records LIMIT 1")).first():
        raise RuntimeError("已有固定组合估值，请通过备份恢复保留业务引用和审计。")
    op.drop_table("portfolio_valuation_records")
