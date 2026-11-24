"""保存离线账单和真实账本确认、冲销回执。"""

import sqlalchemy as sa

from alembic import op

revision = "20261125_0151"
down_revision = "20261125_0150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "external_fact_imports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("request_key", sa.String(128), nullable=False),
        sa.Column("source_file_name", sa.String(160), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.Date()),
        sa.Column("period_end", sa.Date()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_hash", sa.String(64), nullable=False),
        sa.Column("baseline_id", sa.String(36)),
        sa.Column("baseline_kind", sa.String(16)),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.UniqueConstraint("account_id", "source_sha256", name="uq_external_fact_source"),
        sa.UniqueConstraint("account_id", "request_key", name="uq_external_fact_request"),
    )
    op.create_index("ix_external_fact_account_id", "external_fact_imports", ["account_id", "id"])
    op.create_table(
        "external_ledger_postings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "import_id", sa.String(36), sa.ForeignKey("external_fact_imports.id"), nullable=False
        ),
        sa.Column("reverses_id", sa.String(36), sa.ForeignKey("external_ledger_postings.id")),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("cash_delta", sa.Numeric(24, 4), nullable=False),
        sa.Column("available_cash_delta", sa.Numeric(24, 4), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.Column("allocations", sa.JSON(), nullable=False),
        sa.UniqueConstraint("import_id", "action", name="uq_external_ledger_posting_action"),
        sa.UniqueConstraint("reverses_id", name="uq_external_ledger_reversal"),
    )


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM external_fact_imports LIMIT 1")).first():
        raise RuntimeError("已有离线外部事实，请通过备份恢复保留来源与审计。")
    op.drop_table("external_ledger_postings")
    op.drop_table("external_fact_imports")
