"""为本人实际输入消费运行建立查询索引，不改写冻结输入或旧终态。"""

import sqlalchemy as sa

from alembic import op

revision = "20261103_0137"
down_revision = "20261024_0136"
branch_labels = None
depends_on = None


def upgrade() -> None:
    runs = sa.table(
        "program_runs", sa.column("owner_user_id"), sa.column("snapshot", sa.JSON), sa.column("id")
    )
    op.create_index(
        "ix_program_runs_owner_domain_ref_id",
        "program_runs",
        [
            runs.c.owner_user_id,
            runs.c.snapshot["domain_run_ref"].as_string(),
            runs.c.id,
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_program_runs_owner_domain_ref_id", table_name="program_runs")
