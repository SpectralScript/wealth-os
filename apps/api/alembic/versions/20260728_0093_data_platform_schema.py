"""建立数据平台独立 schema

Revision ID: 20260728_0093
Revises: 20260724_0092
Create Date: 2026-07-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260728_0093"
down_revision: str | None = "20260724_0092"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DATA_PLATFORM_SCHEMA = "data_platform"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute(f"CREATE SCHEMA IF NOT EXISTS {DATA_PLATFORM_SCHEMA} AUTHORIZATION CURRENT_USER")
    op.execute(f"REVOKE CREATE ON SCHEMA {DATA_PLATFORM_SCHEMA} FROM PUBLIC")
    op.execute(f"GRANT USAGE, CREATE ON SCHEMA {DATA_PLATFORM_SCHEMA} TO CURRENT_USER")
    op.execute(
        f"COMMENT ON SCHEMA {DATA_PLATFORM_SCHEMA} IS "
        "'WealthQuant immutable data platform metadata and runtime facts'"
    )
    op.execute(f"SET LOCAL search_path TO {DATA_PLATFORM_SCHEMA}, public")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute(f"DROP SCHEMA IF EXISTS {DATA_PLATFORM_SCHEMA} RESTRICT")
