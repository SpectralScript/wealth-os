"""增加真实组合调整建议引用。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0154"
down_revision = "20261125_0153"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "adjustment_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "risk_id", sa.String(36), sa.ForeignKey("portfolio_risk_assessments.id"), nullable=False
        ),
        sa.Column(
            "valuation_id",
            sa.String(36),
            sa.ForeignKey("portfolio_valuation_records.id"),
            nullable=False,
        ),
        sa.Column(
            "run_id", sa.String(36), sa.ForeignKey("program_runs.id"), nullable=False, unique=True
        ),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "input_hash", name="uq_adjustment_proposal_input"),
    )
    op.create_index(
        "ix_adjustment_proposals_account",
        "adjustment_proposals",
        ["account_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_adjustment_proposals_account", table_name="adjustment_proposals")
    op.drop_table("adjustment_proposals")
