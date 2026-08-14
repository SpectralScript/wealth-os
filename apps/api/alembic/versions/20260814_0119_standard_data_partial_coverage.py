"""为 L2 标准数据增加按对象与区间查缺索引。

Revision ID: 20260814_0119
Revises: 20260813_0118
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0119"
down_revision: str | None = "20260813_0118"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"
INDEX_NAME = "ix_standard_data_cache_overlap_lookup"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    # 等值条件在前、区间边界和 freshness 在后，服务可一次索引扫描取得所有重叠片段。
    op.create_index(
        INDEX_NAME,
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
        schema=_schema(),
    )
    schema = _schema()
    op.add_column(
        "standard_data_coverage_evidence",
        sa.Column("scope_identity_hash", sa.String(71), nullable=True),
        schema=schema,
    )
    op.add_column(
        "standard_data_coverage_evidence",
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=True),
        schema=schema,
    )
    op.add_column(
        "standard_data_coverage_evidence",
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=True),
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


def downgrade() -> None:
    schema = _schema()
    op.drop_index(
        "ix_standard_data_coverage_overlap",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )
    op.drop_column("standard_data_coverage_evidence", "range_end", schema=schema)
    op.drop_column("standard_data_coverage_evidence", "range_start", schema=schema)
    op.drop_column("standard_data_coverage_evidence", "scope_identity_hash", schema=schema)
    op.drop_index(
        INDEX_NAME,
        table_name="standard_data_cache_entries",
        schema=schema,
    )
