"""删除 JSON 缓存兼容路径，启用 L1/L2 Parquet 与 Snapshot。

Revision ID: 20260814_0122
Revises: 20260814_0121
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0122"
down_revision: str | None = "20260814_0121"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    schema = _schema()
    op.create_table(
        "source_replica_partitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("asset_key", sa.String(160), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("connector_code", sa.String(96), nullable=False),
        sa.Column("api_name", sa.String(128), nullable=False),
        sa.Column("scope_identity", sa.String(256), nullable=False),
        sa.Column("partition_key", sa.String(96), nullable=False),
        sa.Column("request_hash", sa.String(71), nullable=False),
        sa.Column("primary_key", sa.JSON(), nullable=False),
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fresh_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("object_uri", sa.String(2048), nullable=True),
        sa.Column("object_hash", sa.String(71), nullable=True),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("range_start < range_end", name="ck_source_replica_partition_range"),
        sa.CheckConstraint("fetched_at < fresh_until", name="ck_source_replica_partition_fresh"),
        sa.CheckConstraint("byte_size >= 0", name="ck_source_replica_partition_bytes"),
        sa.CheckConstraint("row_count >= 0", name="ck_source_replica_partition_rows"),
        schema=schema,
    )
    op.create_index(
        "ix_source_replica_partition_lookup",
        "source_replica_partitions",
        [
            "connector_code",
            "api_name",
            "scope_identity",
            "partition_key",
            "request_hash",
            "fresh_until",
        ],
        schema=schema,
    )
    op.create_table(
        "standard_data_partitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_code", sa.String(128), nullable=False),
        sa.Column("scope_kind", sa.String(32), nullable=False),
        sa.Column("scope_identity", sa.String(256), nullable=False),
        sa.Column("partition_key", sa.String(96), nullable=False),
        sa.Column("input_hash", sa.String(71), nullable=False),
        sa.Column("converter_ref", sa.String(128), nullable=False),
        sa.Column("primary_key", sa.JSON(), nullable=False),
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("materialized_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fresh_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("object_uri", sa.String(2048), nullable=True),
        sa.Column("object_hash", sa.String(71), nullable=True),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("source_partition_ids", sa.JSON(), nullable=False),
        sa.CheckConstraint("range_start < range_end", name="ck_standard_data_partition_range"),
        sa.CheckConstraint(
            "materialized_at < fresh_until",
            name="ck_standard_data_partition_fresh",
        ),
        sa.CheckConstraint("byte_size >= 0", name="ck_standard_data_partition_bytes"),
        sa.CheckConstraint("row_count >= 0", name="ck_standard_data_partition_rows"),
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_partition_lookup",
        "standard_data_partitions",
        [
            "item_code",
            "scope_identity",
            "partition_key",
            "input_hash",
            "converter_ref",
            "fresh_until",
        ],
        schema=schema,
    )
    op.create_table(
        "standard_data_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("item_code", sa.String(128), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("manifest_hash", sa.String(71), nullable=False, unique=True),
        sa.Column("manifest_uri", sa.String(2048), nullable=False),
        sa.Column("partition_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_snapshot_item_created",
        "standard_data_snapshots",
        ["item_code", "created_at"],
        schema=schema,
    )
    op.drop_table("standard_data_cache_entries", schema=schema)


def downgrade() -> None:
    raise RuntimeError(
        "20260814_0122 已删除标准数据 JSON 行缓存；不得原地恢复兼容表。"
        "如需回滚，请恢复迁移前的完整数据库备份与匹配的应用制品。"
    )
