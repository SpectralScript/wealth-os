"""保存可追溯的政策资金研究截面。"""

import sqlalchemy as sa

from alembic import op

revision = "20261129_0176"
down_revision = "20261129_0175"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "policy_capital_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "owner_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("model_version", sa.String(32), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("score", sa.Float()),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("packet", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "owner_user_id", "fingerprint", name="uq_policy_capital_snapshot_input"
        ),
    )
    op.create_index(
        "ix_policy_capital_snapshot_owner_date",
        "policy_capital_snapshots",
        ["owner_user_id", "as_of", "id"],
    )


def downgrade() -> None:
    op.drop_table("policy_capital_snapshots")
