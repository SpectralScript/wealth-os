"""增加宿主运行事务发件箱和有界结果投影。"""

import sqlalchemy as sa

from alembic import op

revision = "20260921_0129"
down_revision = "20260921_0128"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("program_runs", sa.Column("lease_expires_at", sa.DateTime(timezone=True)))
    op.create_index("ix_program_runs_lease_expires_at", "program_runs", ["lease_expires_at"])
    op.add_column("program_runs", sa.Column("delivery_due_at", sa.DateTime(timezone=True)))
    op.add_column("program_runs", sa.Column("published_at", sa.DateTime(timezone=True)))
    op.add_column(
        "program_runs",
        sa.Column("delivery_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("program_runs", sa.Column("result_projection", sa.JSON()))


def downgrade() -> None:
    op.drop_index("ix_program_runs_lease_expires_at", table_name="program_runs")
    op.drop_column("program_runs", "lease_expires_at")
    for name in ("result_projection", "delivery_count", "published_at", "delivery_due_at"):
        op.drop_column("program_runs", name)
