"""保留盲测抽取前选定的范围，支持跨策略匿名抽样。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0173"
down_revision = "20261128_0172"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_attempts", sa.Column("requested_strategy", sa.String(8)))
    attempts = sa.table("training_attempts", sa.column("case_id"), sa.column("requested_strategy"))
    cases = sa.table("training_cases", sa.column("id"), sa.column("strategy"))
    op.execute(
        attempts.update().values(
            requested_strategy=sa.select(cases.c.strategy)
            .where(cases.c.id == attempts.c.case_id)
            .scalar_subquery()
        )
    )


def downgrade() -> None:
    op.drop_column("training_attempts", "requested_strategy")
