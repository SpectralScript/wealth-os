"""增加 attempt 派发隔离、有界恢复次数和展示投影 CAS 版本。"""

import sqlalchemy as sa

from alembic import op

revision = "20261024_0131"
down_revision = "20261024_0130"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "program_runs",
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
    )
    for name in ("recovery_attempts", "projection_version"):
        op.add_column(
            "program_runs", sa.Column(name, sa.Integer(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    op.drop_column("program_runs", "attempt_number")
    for name in ("projection_version", "recovery_attempts"):
        op.drop_column("program_runs", name)
