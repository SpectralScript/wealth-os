"""为固定数据授权引用绑定受管准备目录，不保存技术目录正文。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0134"
down_revision = "20261024_0133"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("fixed_data_access_references") as batch:
        batch.add_column(
            sa.Column("workspace_key", sa.String(64), nullable=False, server_default="")
        )
        batch.drop_constraint("uq_fixed_data_access", type_="unique")
        batch.create_unique_constraint(
            "uq_fixed_data_access", ["owner_subject", "item_code", "version_id", "workspace_key"]
        )


def downgrade() -> None:
    with op.batch_alter_table("fixed_data_access_references") as batch:
        batch.drop_constraint("uq_fixed_data_access", type_="unique")
        batch.drop_column("workspace_key")
        batch.create_unique_constraint(
            "uq_fixed_data_access", ["owner_subject", "item_code", "version_id"]
        )
