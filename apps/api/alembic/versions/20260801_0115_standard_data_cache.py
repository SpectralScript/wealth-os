"""增加标准数据按需数据库缓存。

Revision ID: 20260801_0115
Revises: 20260801_0114
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260801_0115"
down_revision: str | None = "20260801_0114"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    schema = None if op.get_bind().dialect.name == "sqlite" else SCHEMA
    op.create_table(
        "standard_data_cache_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_code", sa.String(128), nullable=False),
        sa.Column("scope_kind", sa.String(32), nullable=False),
        sa.Column("scope_identity", sa.String(256), nullable=False),
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fresh_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("connector_code", sa.String(96), nullable=False),
        sa.Column("api_names", sa.JSON(), nullable=False),
        sa.Column("converter_ref", sa.String(128), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("range_start < range_end", name="ck_standard_data_cache_range"),
        sa.CheckConstraint("fetched_at < fresh_until", name="ck_standard_data_cache_freshness"),
        sa.CheckConstraint("row_count >= 0", name="ck_standard_data_cache_row_count"),
        sa.UniqueConstraint(
            "item_code",
            "scope_kind",
            "scope_identity",
            "range_start",
            "range_end",
            "converter_ref",
            name="uq_standard_data_cache_identity",
        ),
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_cache_lookup",
        "standard_data_cache_entries",
        ["item_code", "scope_kind", "scope_identity", "fresh_until"],
        schema=schema,
    )
    policies = sa.table(
        "data_automation_policies",
        sa.column("policy_key", sa.String()),
        sa.column("status", sa.String()),
        sa.column("next_fire_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
        sa.column("lock_version", sa.Integer()),
        schema=schema,
    )
    op.execute(
        policies.update()
        .where(
            policies.c.policy_key.like("standard_%_refresh"),
            policies.c.status != "disabled",
        )
        .values(
            status="disabled",
            next_fire_at=None,
            updated_at=sa.func.now(),
            lock_version=policies.c.lock_version + 1,
        )
    )


def downgrade() -> None:
    schema = None if op.get_bind().dialect.name == "sqlite" else SCHEMA
    op.drop_index(
        "ix_standard_data_cache_lookup",
        table_name="standard_data_cache_entries",
        schema=schema,
    )
    op.drop_table("standard_data_cache_entries", schema=schema)
