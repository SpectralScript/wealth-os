"""为真实账本批次记录手工录入来源。"""

import sqlalchemy as sa

from alembic import op

revision = "20261129_0175"
down_revision = "20261129_0174"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "external_fact_imports",
        sa.Column("source_kind", sa.String(16), nullable=False, server_default="statement"),
    )


def downgrade() -> None:
    op.drop_column("external_fact_imports", "source_kind")
