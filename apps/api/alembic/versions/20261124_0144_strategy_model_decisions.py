"""保存策略版本采用、暂停、退役与回滚历史。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0144"
down_revision = "20261124_0143"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_model_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "strategy_version_id",
            sa.String(36),
            sa.ForeignKey("strategy_versions.id"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(8), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("model_hash", sa.String(71), nullable=False),
        sa.Column("binding_json", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("strategy_version_id", "revision", name="uq_strategy_model_revision"),
        sa.CheckConstraint("revision >= 1", name="ck_strategy_model_revision"),
        sa.CheckConstraint(
            "action IN ('adopt','pause','retire','rollback')", name="ck_strategy_model_action"
        ),
        sa.CheckConstraint(
            "status IN ('active','paused','retired')", name="ck_strategy_model_status"
        ),
    )
    op.create_index(
        "ix_strategy_model_retired_hash",
        "strategy_model_decisions",
        ["strategy_version_id", "model_hash", "status"],
    )


def downgrade() -> None:
    op.drop_table("strategy_model_decisions")
