"""增加平台固定数据授权引用，不保存量化正文或技术目录。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0133"
down_revision = "20261024_0132"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fixed_data_access_references",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_code", sa.String(100), nullable=False),
        sa.Column("version_id", sa.String(71), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("owner_subject", sa.String(100), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_subject", "item_code", "version_id", name="uq_fixed_data_access"
        ),
    )
    op.create_index("ix_fixed_data_item_id", "fixed_data_access_references", ["item_code", "id"])


def downgrade() -> None:
    op.drop_index("ix_fixed_data_item_id", table_name="fixed_data_access_references")
    op.drop_table("fixed_data_access_references")
