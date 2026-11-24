"""保存人工结果核验、成交归属与复盘版本。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0156"
down_revision = "20261125_0155"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "decision_outcomes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "decision_id", sa.String(36), sa.ForeignKey("investment_decisions.id"), nullable=False
        ),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("evidence_hash", sa.String(71), nullable=False),
        sa.Column("assessment", sa.Text(), nullable=False),
        sa.Column("difference", sa.Text()),
        sa.Column("review", sa.Text(), nullable=False),
        sa.Column("actions", sa.JSON(), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("replaces_id", sa.String(36), sa.ForeignKey("decision_outcomes.id"), unique=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("account_id", "request_key", name="uq_decision_outcome_request"),
    )
    op.create_index(
        "ix_decision_outcomes_account", "decision_outcomes", ["account_id", "recorded_at", "id"]
    )
    op.create_index(
        "uq_decision_outcomes_current",
        "decision_outcomes",
        ["decision_id"],
        unique=True,
        sqlite_where=sa.text("superseded_at IS NULL"),
        postgresql_where=sa.text("superseded_at IS NULL"),
    )
    op.create_table(
        "decision_outcome_trades",
        sa.Column(
            "outcome_id", sa.String(36), sa.ForeignKey("decision_outcomes.id"), primary_key=True
        ),
        sa.Column(
            "posting_id",
            sa.String(36),
            sa.ForeignKey("external_ledger_postings.id"),
            primary_key=True,
        ),
        sa.Column("row_number", sa.Integer(), primary_key=True),
        sa.Column("released_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "uq_decision_outcome_active_trade",
        "decision_outcome_trades",
        ["posting_id", "row_number"],
        unique=True,
        sqlite_where=sa.text("released_at IS NULL"),
        postgresql_where=sa.text("released_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("decision_outcome_trades")
    op.drop_table("decision_outcomes")
