"""为个人自选保存带类型的行情对象。"""

import sqlalchemy as sa
from alembic import op

revision = "20261202_0180"
down_revision = "20261201_0179"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("watchlist_items", sa.Column("display_name", sa.String(160)))
    op.create_table(
        "market_favorites",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(16)),
        sa.Column("symbol", sa.String(40)),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "kind", "symbol"),
    )


def downgrade() -> None:
    op.drop_table("market_favorites")
    op.drop_column("watchlist_items", "display_name")
