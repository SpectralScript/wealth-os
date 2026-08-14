"""把标准数据缓存切换为固定自然分区精确命中。

Revision ID: 20260814_0120
Revises: 20260814_0119
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0120"
down_revision: str | None = "20260814_0119"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    schema = _schema()
    op.add_column(
        "standard_data_cache_entries",
        sa.Column("partition_key", sa.String(64), nullable=True),
        schema=schema,
    )
    cache = sa.table(
        "standard_data_cache_entries",
        sa.column("id", sa.String()),
        sa.column("partition_key", sa.String()),
        schema=schema,
    )
    # 旧的任意区间缓存不能冒充完整自然分区；保留记录供审计，但不会被新规划器命中。
    op.execute(cache.update().values(partition_key=sa.literal("legacy=") + cache.c.id))
    with op.batch_alter_table("standard_data_cache_entries", schema=schema) as batch:
        batch.alter_column("partition_key", existing_type=sa.String(64), nullable=False)
        batch.drop_constraint("uq_standard_data_cache_identity", type_="unique")
        batch.create_unique_constraint(
            "uq_standard_data_cache_partition",
            [
                "item_code",
                "scope_kind",
                "scope_identity",
                "partition_key",
                "converter_ref",
            ],
        )
    op.drop_index(
        "ix_standard_data_cache_lookup",
        table_name="standard_data_cache_entries",
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_cache_overlap_lookup",
        table_name="standard_data_cache_entries",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_cache_lookup",
        "standard_data_cache_entries",
        [
            "item_code",
            "scope_kind",
            "scope_identity",
            "partition_key",
            "converter_ref",
            "fresh_until",
        ],
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_coverage_overlap",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_coverage_partition",
        "standard_data_coverage_evidence",
        ["data_asset_id", "data_contract_id", "scope_hash", "fresh_until"],
        schema=schema,
    )


def downgrade() -> None:
    schema = _schema()
    op.drop_index(
        "ix_standard_data_coverage_partition",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_coverage_overlap",
        "standard_data_coverage_evidence",
        [
            "data_asset_id",
            "data_contract_id",
            "scope_identity_hash",
            "range_start",
            "range_end",
            "fresh_until",
        ],
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_cache_lookup",
        table_name="standard_data_cache_entries",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_cache_overlap_lookup",
        "standard_data_cache_entries",
        [
            "item_code",
            "scope_kind",
            "scope_identity",
            "converter_ref",
            "range_start",
            "range_end",
            "fresh_until",
        ],
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_cache_lookup",
        "standard_data_cache_entries",
        ["item_code", "scope_kind", "scope_identity", "fresh_until"],
        schema=schema,
    )
    with op.batch_alter_table("standard_data_cache_entries", schema=schema) as batch:
        batch.drop_constraint("uq_standard_data_cache_partition", type_="unique")
        batch.create_unique_constraint(
            "uq_standard_data_cache_identity",
            [
                "item_code",
                "scope_kind",
                "scope_identity",
                "range_start",
                "range_end",
                "converter_ref",
            ],
        )
        batch.drop_column("partition_key")
