"""保存固定组合风险业务口径和人工豁免。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0153"
down_revision = "20261125_0152"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portfolio_risk_assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "valuation_id",
            sa.String(36),
            sa.ForeignKey("portfolio_valuation_records.id"),
            nullable=False,
        ),
        sa.Column(
            "program_run_id",
            sa.String(36),
            sa.ForeignKey("program_runs.id"),
            unique=True,
        ),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.UniqueConstraint("account_id", "input_hash", name="uq_portfolio_risk_input"),
    )
    op.create_index(
        "ix_portfolio_risk_account",
        "portfolio_risk_assessments",
        ["account_id", "created_at", "id"],
    )
    op.create_table(
        "portfolio_risk_exceptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.String(36),
            sa.ForeignKey("portfolio_risk_assessments.id"),
            nullable=False,
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("result_hash", sa.String(71), nullable=False),
        sa.Column("approved_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.UniqueConstraint("assessment_id", "request_key", name="uq_portfolio_risk_exception_key"),
    )
    op.create_index(
        "ix_portfolio_risk_exception_assessment",
        "portfolio_risk_exceptions",
        ["assessment_id", "approved_at", "id"],
    )


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM portfolio_risk_assessments LIMIT 1")).first():
        raise RuntimeError("已有组合风险记录，请通过备份恢复保留审计。")
    op.drop_table("portfolio_risk_exceptions")
    op.drop_table("portfolio_risk_assessments")
