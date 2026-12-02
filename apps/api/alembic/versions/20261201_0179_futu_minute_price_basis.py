"""为富途分钟缓存区分原始价格、复权方式和基准交易日。"""

import sqlalchemy as sa

from alembic import op

revision = "20261201_0179"
down_revision = "20261130_0178"
branch_labels = None
depends_on = None

_TABLE = "futu_minute_sessions"
_PK = "futu_minute_sessions_pkey"
_KEY = ["source_id", "source_revision", "stock_id", "trade_date"]


def upgrade() -> None:
    with op.batch_alter_table(_TABLE, naming_convention={"pk": "%(table_name)s_pkey"}) as batch:
        batch.add_column(
            sa.Column("price_basis", sa.String(40), nullable=False, server_default="raw")
        )
        batch.drop_constraint(_PK, type_="primary")
        batch.create_primary_key(_PK, [*_KEY, "price_basis"])


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM futu_minute_sessions WHERE price_basis <> 'raw'"))
    with op.batch_alter_table(_TABLE, naming_convention={"pk": "%(table_name)s_pkey"}) as batch:
        batch.drop_constraint(_PK, type_="primary")
        batch.drop_column("price_basis")
        batch.create_primary_key(_PK, _KEY)
