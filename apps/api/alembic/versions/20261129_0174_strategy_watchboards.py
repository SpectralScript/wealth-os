"""为独立策略看板复用自选列表并保存研究项目来源。"""

import sqlalchemy as sa

from alembic import op

revision = "20261129_0174"
down_revision = "20261128_0173"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("watchlists", sa.Column("strategy_code", sa.String(2)))
    op.create_index(
        "ux_watchlists_owner_strategy", "watchlists", ["user_id", "strategy_code"], unique=True
    )
    with op.batch_alter_table("watchlist_items") as batch:
        batch.add_column(sa.Column("instrument_id", sa.String(36)))
        batch.create_foreign_key(
            "fk_watchlist_items_instrument", "instruments", ["instrument_id"], ["id"]
        )
        batch.create_index(
            "ux_watchlist_items_instrument", ["watchlist_id", "instrument_id"], unique=True
        )
    op.add_column("research_projects", sa.Column("strategy_code", sa.String(2)))
    op.add_column("research_projects", sa.Column("strategy_instrument_id", sa.String(36)))


def downgrade() -> None:
    groups = sa.table("watchlists", sa.column("id"), sa.column("strategy_code"))
    items = sa.table("watchlist_items", sa.column("watchlist_id"))
    scoped = groups.c.strategy_code.is_not(None)
    op.execute(items.delete().where(items.c.watchlist_id.in_(sa.select(groups.c.id).where(scoped))))
    op.execute(groups.delete().where(scoped))
    op.drop_column("research_projects", "strategy_instrument_id")
    op.drop_column("research_projects", "strategy_code")
    with op.batch_alter_table("watchlist_items") as batch:
        batch.drop_index("ux_watchlist_items_instrument")
        batch.drop_constraint("fk_watchlist_items_instrument", type_="foreignkey")
        batch.drop_column("instrument_id")
    op.drop_index("ux_watchlists_owner_strategy", table_name="watchlists")
    op.drop_column("watchlists", "strategy_code")
