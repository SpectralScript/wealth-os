"""让 L1/L2 批量覆盖查询绑定当前输入和实现身份。

Revision ID: 20260814_0121
Revises: 20260814_0120
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260814_0121"
down_revision: str | None = "20260814_0120"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    schema = _schema()
    op.drop_index(
        "ix_source_replica_coverage_reusable",
        table_name="source_replica_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_source_replica_coverage_reusable",
        "source_replica_coverage_evidence",
        [
            "data_asset_id",
            "data_contract_id",
            "source_stream_id",
            "materialization_fingerprint",
            "scope_hash",
            "fresh_until",
        ],
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_coverage_reusable",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_coverage_reusable",
        "standard_data_coverage_evidence",
        [
            "data_asset_id",
            "data_contract_id",
            "input_snapshot_hash",
            "materialization_fingerprint",
            "scope_hash",
            "fresh_until",
        ],
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_coverage_partition",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )


def downgrade() -> None:
    schema = _schema()
    op.create_index(
        "ix_standard_data_coverage_partition",
        "standard_data_coverage_evidence",
        ["data_asset_id", "data_contract_id", "scope_hash", "fresh_until"],
        schema=schema,
    )
    op.drop_index(
        "ix_standard_data_coverage_reusable",
        table_name="standard_data_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_standard_data_coverage_reusable",
        "standard_data_coverage_evidence",
        [
            "data_asset_id",
            "data_contract_id",
            "scope_hash",
            "input_snapshot_hash",
            "materialization_fingerprint",
            "fresh_until",
        ],
        schema=schema,
    )
    op.drop_index(
        "ix_source_replica_coverage_reusable",
        table_name="source_replica_coverage_evidence",
        schema=schema,
    )
    op.create_index(
        "ix_source_replica_coverage_reusable",
        "source_replica_coverage_evidence",
        [
            "data_asset_id",
            "data_contract_id",
            "source_stream_id",
            "scope_hash",
            "materialization_fingerprint",
            "fresh_until",
        ],
        schema=schema,
    )
