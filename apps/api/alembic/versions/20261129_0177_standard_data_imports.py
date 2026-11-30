"""保存标准数据文件的来源、转换版本及内容指纹。"""

import sqlalchemy as sa

from alembic import op

revision = "20261129_0177"
down_revision = "20261129_0176"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "standard_data_import_receipts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_code", sa.String(100), nullable=False),
        sa.Column("converter_ref", sa.String(160), nullable=False),
        sa.Column(
            "source_id",
            sa.String(36),
            sa.ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_standard_data_import_receipts_item_code", "standard_data_import_receipts", ["item_code"]
    )


def downgrade() -> None:
    op.drop_table("standard_data_import_receipts")
