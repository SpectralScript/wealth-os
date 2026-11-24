"""保存准备输入组和不可变 Dataset 的宿主关联，不改写旧配置。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0136"
down_revision = "20261024_0135"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fixed_data_access_references", sa.Column("input_versions_json", sa.Text()))
    op.create_table(
        "input_dataset_bindings",
        sa.Column("configuration_id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("dataset_id", sa.String(71), nullable=False),
        sa.Column("workspace_key", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("input_dataset_bindings")
    op.drop_column("fixed_data_access_references", "input_versions_json")
