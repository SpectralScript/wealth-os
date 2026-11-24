"""保存固定模型实验申请与技术回执。"""

import sqlalchemy as sa

from alembic import op

revision = "20261124_0142"
down_revision = "20261124_0141"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_experiments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "configuration_id",
            sa.String(36),
            sa.ForeignKey("input_configurations.id"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("snapshot_hash", sa.String(71), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_user_id", "snapshot_hash", name="uq_model_experiment_owner_hash"
        ),
    )
    op.create_index("ix_model_experiment_owner_id", "model_experiments", ["owner_user_id", "id"])


def downgrade() -> None:
    op.drop_table("model_experiments")
