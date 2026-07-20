"""保持内置策略代码唯一

Revision ID: 20260719_0063
Revises: 20260719_0062
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0063"
down_revision: str | None = "20260719_0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_strategies_builtin_code",
        "strategies",
        ["code"],
        unique=True,
        postgresql_where=sa.text("owner_user_id IS NULL"),
        sqlite_where=sa.text("owner_user_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_strategies_builtin_code", table_name="strategies")
