"""增加可选结果保存政策和公共制品引用。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0130"
down_revision = "20260921_0129"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "program_runs",
        sa.Column("persist_result", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("program_runs", sa.Column("result_reference", sa.JSON()))


def downgrade() -> None:
    op.drop_column("program_runs", "result_reference")
    op.drop_column("program_runs", "persist_result")
