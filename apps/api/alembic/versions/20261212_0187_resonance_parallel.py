"""按策略独立运行，同一真实账户只能有一份活动计划。"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0187"
down_revision = "20261212_0186"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE resonance_runs SET active_key = owner || ':' || mode || ':' || strategy "
        "WHERE active_key IS NOT NULL"
    )
    active = sa.text("active_key IS NOT NULL")
    op.create_index(
        "uq_resonance_active_account",
        "resonance_runs",
        ["account_id"],
        unique=True,
        postgresql_where=active,
        sqlite_where=active,
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT COUNT(*) FROM (SELECT owner, mode FROM resonance_runs "
            "WHERE active_key IS NOT NULL GROUP BY owner, mode HAVING COUNT(*) > 1) AS conflicts"
        )
    ):
        raise RuntimeError("回退前请先将每种模式归档至最多一个活动策略")
    op.drop_index("uq_resonance_active_account", table_name="resonance_runs")
    op.execute(
        "UPDATE resonance_runs SET active_key = owner || ':' || mode "
        "WHERE active_key IS NOT NULL"
    )
