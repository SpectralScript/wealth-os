"""保留同一交易日不同算法版本的股票聚类快照。"""

import sqlalchemy as sa

from alembic import op

revision = "20261202_0182"
down_revision = "20261202_0181"
branch_labels = None
depends_on = None

_TABLE = "stock_cluster_snapshots"
_NAMING = {"pk": "pk_%(table_name)s"}


def upgrade() -> None:
    name = f"pk_{_TABLE}" if op.get_context().dialect.name == "sqlite" else f"{_TABLE}_pkey"
    with op.batch_alter_table(_TABLE, naming_convention=_NAMING) as batch:
        batch.drop_constraint(name, type_="primary")
        batch.create_primary_key(f"pk_{_TABLE}", ["source_key", "trade_date", "algorithm_version"])


def downgrade() -> None:
    snapshots = sa.table(
        _TABLE, sa.column("source_key"), sa.column("trade_date"), sa.column("algorithm_version")
    )
    later = snapshots.alias("later_version")
    op.execute(
        snapshots.delete().where(
            sa.exists().where(
                later.c.source_key == snapshots.c.source_key,
                later.c.trade_date == snapshots.c.trade_date,
                later.c.algorithm_version > snapshots.c.algorithm_version,
            )
        )
    )
    with op.batch_alter_table(_TABLE, naming_convention=_NAMING) as batch:
        batch.drop_constraint(f"pk_{_TABLE}", type_="primary")
        batch.create_primary_key(f"{_TABLE}_pkey", ["source_key", "trade_date"])
