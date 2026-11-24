"""保存本人正式投资决定、冻结证据与人工版本关系。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0155"
down_revision = "20261125_0154"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "investment_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "proposal_id", sa.String(36), sa.ForeignKey("adjustment_proposals.id"), nullable=False
        ),
        sa.Column("confirmed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("evidence_hash", sa.String(71), nullable=False),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("scenario", sa.String(24)),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "replaces_id", sa.String(36), sa.ForeignKey("investment_decisions.id"), unique=True
        ),
        sa.Column("lifecycle", sa.String(12), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.Column("retired_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("withdrawal_reason", sa.Text()),
        sa.Column("withdrawal_key", sa.String(128)),
        sa.UniqueConstraint("account_id", "request_key", name="uq_investment_decision_request"),
        sa.CheckConstraint(
            "lifecycle IN ('current', 'withdrawn', 'superseded')",
            name="investment_decision_lifecycle",
        ),
    )
    op.create_index(
        "ix_investment_decisions_account",
        "investment_decisions",
        ["account_id", "confirmed_at", "id"],
    )
    op.create_index(
        "uq_investment_decisions_current_proposal",
        "investment_decisions",
        ["proposal_id"],
        unique=True,
        sqlite_where=sa.text("lifecycle = 'current'"),
        postgresql_where=sa.text("lifecycle = 'current'"),
    )


def downgrade() -> None:
    op.drop_index("uq_investment_decisions_current_proposal", table_name="investment_decisions")
    op.drop_index("ix_investment_decisions_account", table_name="investment_decisions")
    op.drop_table("investment_decisions")
