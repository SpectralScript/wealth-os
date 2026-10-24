"""为本人运行列表补充创建时间索引，不改写聚合事实。"""

from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision = "20261024_0132"
down_revision = "20261024_0131"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "program_runs", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True)
    )
    runs = sa.table(
        "program_runs",
        sa.column("id", sa.String()),
        sa.column("snapshot", sa.JSON()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    bind = op.get_bind()
    rows = bind.execute(sa.select(runs.c.id, runs.c.snapshot)).mappings()
    for batch in rows.partitions(500):
        for row in batch:
            created = datetime.fromisoformat(row["snapshot"]["created_at"]).astimezone(UTC)
            bind.execute(sa.update(runs).where(runs.c.id == row["id"]).values(created_at=created))
    with op.batch_alter_table("program_runs") as batch_op:
        batch_op.alter_column(
            "created_at", existing_type=sa.DateTime(timezone=True), nullable=False
        )
    op.create_index(
        "ix_program_runs_owner_created_id", "program_runs", ["owner_user_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_index("ix_program_runs_owner_created_id", table_name="program_runs")
    op.drop_column("program_runs", "created_at")
