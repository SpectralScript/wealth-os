"""不可逆清除旧数据模块数据库对象。

Revision ID: 20260730_0112
Revises: 20260730_0111
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260730_0112"
down_revision: str | None = "20260730_0111"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}

# 只允许显式名称；这里没有 glob、LIKE 或按前缀枚举后删除。
_LEGACY_VIEWS: tuple[str, ...] = ()
_LEGACY_FUNCTIONS: tuple[str, ...] = ()
_LEGACY_TABLES_IN_DROP_ORDER = (
    "source_document_extractions",
    "source_document_archives",
    "data_outbox_events",
    "canonical_partition_inputs",
    "dataset_snapshot_partitions",
    "dataset_releases",
    "data_quality_check_results",
    "data_pipeline_step_runs",
    "data_raw_objects",
    "legacy_canonical_partitions",
    "canonical_partitions",
    "legacy_dataset_snapshots",
    "dataset_snapshots",
    "data_lineage_events",
    "data_raw_snapshots",
    "data_jobs",
    "data_pipeline_runs",
    "data_source_policy_versions",
    "data_product_specs",
    "data_quality_issues",
    "data_item_records",
    "etf_holding_components",
    "etf_holding_snapshots",
    "gics_classification_imports",
    "data_provider_health",
    "data_source_selections",
    "data_quality_results",
    "daily_bars",
    "adjustment_factors",
    "finance_basic",
    "factor_exposure_records",
    "fx_rate_records",
    "ingestion_jobs",
    "data_providers",
)

_BUSINESS_FOREIGN_KEYS = (
    ("research_runs", "dataset_snapshot_id", "legacy_dataset_snapshots"),
    ("research_runs", "dataset_snapshot_id", "dataset_snapshots"),
    ("research_runs", "dataset_release_id", "dataset_releases"),
    ("risk_snapshots", "dataset_snapshot_id", "legacy_dataset_snapshots"),
    ("risk_snapshots", "dataset_snapshot_id", "dataset_snapshots"),
    ("risk_snapshots", "dataset_release_id", "dataset_releases"),
    ("performance_daily", "dataset_snapshot_id", "legacy_dataset_snapshots"),
    ("performance_daily", "dataset_snapshot_id", "dataset_snapshots"),
    ("performance_daily", "dataset_release_id", "dataset_releases"),
    ("rebalance_proposals", "dataset_snapshot_id", "legacy_dataset_snapshots"),
    ("rebalance_proposals", "dataset_snapshot_id", "dataset_snapshots"),
    ("rebalance_proposals", "dataset_release_id", "dataset_releases"),
    ("order_plans", "dataset_snapshot_id", "legacy_dataset_snapshots"),
    ("order_plans", "dataset_snapshot_id", "dataset_snapshots"),
    ("order_plans", "dataset_release_id", "dataset_releases"),
    ("source_document_archives", "job_id", "data_jobs"),
    ("source_document_archives", "evidence_record_id", "data_item_records"),
    ("source_document_extractions", "job_id", "data_jobs"),
    ("fx_rate_ledger_snapshots", "current_record_id", "fx_rate_records"),
    ("fx_rate_ledger_snapshots", "previous_record_id", "fx_rate_records"),
    ("account_ledger_snapshots", "fx_rate_record_id", "fx_rate_records"),
    (
        "account_ledger_snapshots",
        "previous_fx_rate_record_id",
        "fx_rate_records",
    ),
    ("position_ledger_snapshots", "fx_rate_record_id", "fx_rate_records"),
    (
        "position_ledger_snapshots",
        "previous_fx_rate_record_id",
        "fx_rate_records",
    ),
    (
        "target_position_factor_exposures",
        "factor_exposure_record_id",
        "factor_exposure_records",
    ),
    ("rebalance_fx_requirements", "fx_rate_record_id", "fx_rate_records"),
    ("fx_conversion_plans", "fx_rate_record_id", "fx_rate_records"),
)


def upgrade() -> None:
    _add_target_factor_evidence_columns()
    for table_name, column_name, referred_table in _BUSINESS_FOREIGN_KEYS:
        _drop_foreign_key(table_name, column_name, referred_table)
    _drop_explicit_legacy_routines()
    for table_name in _LEGACY_TABLES_IN_DROP_ORDER:
        _drop_legacy_table_if_present(table_name)


def downgrade() -> None:
    raise RuntimeError(
        "20260730_0112 是 G8 最终清除迁移，不允许恢复旧数据模块结构；"
        "如需回退，必须整体恢复切换前数据库备份。"
    )


def _add_target_factor_evidence_columns() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    schema = "public" if bind.dialect.name == "postgresql" else None
    if not inspector.has_table("target_position_factor_exposures", schema=schema):
        return
    columns = {
        column["name"]
        for column in inspector.get_columns(
            "target_position_factor_exposures",
            schema=schema,
        )
    }
    additions = (
        sa.Column("as_of", sa.Date(), nullable=True),
        sa.Column("source_hash", sa.String(64), nullable=True),
        sa.Column("snapshot_id", sa.String(36), nullable=True),
        sa.Column("release_id", sa.String(36), nullable=True),
        sa.Column("query_receipt_id", sa.String(36), nullable=True),
    )
    with op.batch_alter_table(
        "target_position_factor_exposures",
        schema=schema,
    ) as batch_op:
        for column in additions:
            if column.name not in columns:
                batch_op.add_column(column)

    # 能从旧证据恢复的字段在删除前回填；新 Snapshot/Release/Receipt 不伪造。
    if inspector.has_table("factor_exposure_records"):
        op.execute(
            sa.text(
                """
                UPDATE target_position_factor_exposures
                SET as_of = (
                        SELECT old.as_of
                        FROM factor_exposure_records AS old
                        WHERE old.id = target_position_factor_exposures.factor_exposure_record_id
                    ),
                    source_hash = (
                        SELECT old.source_hash
                        FROM factor_exposure_records AS old
                        WHERE old.id = target_position_factor_exposures.factor_exposure_record_id
                    )
                WHERE as_of IS NULL OR source_hash IS NULL
                """
            )
        )


def _drop_foreign_key(
    table_name: str,
    column_name: str,
    referred_table: str,
) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    schema = "public" if bind.dialect.name == "postgresql" else None
    if not inspector.has_table(table_name, schema=schema):
        return
    matching = [
        foreign_key
        for foreign_key in inspector.get_foreign_keys(table_name, schema=schema)
        if foreign_key["referred_table"] == referred_table
        and foreign_key["constrained_columns"] == [column_name]
    ]
    if not matching:
        return
    with op.batch_alter_table(
        table_name,
        schema=schema,
        naming_convention=_NAMING_CONVENTION,
    ) as batch_op:
        for foreign_key in matching:
            constraint_name = foreign_key["name"] or (
                f"fk_{table_name}_{column_name}_{referred_table}"
            )
            batch_op.drop_constraint(constraint_name, type_="foreignkey")


def _drop_explicit_legacy_routines() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for view_name in _LEGACY_VIEWS:
        op.execute(sa.text(f'DROP VIEW IF EXISTS public."{view_name}"'))
    for function_name in _LEGACY_FUNCTIONS:
        op.execute(sa.text(f'DROP FUNCTION IF EXISTS public."{function_name}"()'))


def _drop_legacy_table_if_present(table_name: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    schema = "public" if bind.dialect.name == "postgresql" else None
    effective_name = table_name
    if bind.dialect.name == "sqlite":
        if table_name == "dataset_snapshots":
            # SQLite 下该旧名称已在 0102 改为 legacy_dataset_snapshots；
            # 当前 dataset_snapshots 是目标表，绝不能删除。
            return
        if table_name == "canonical_partitions":
            # SQLite 下该旧名称已在 0101 改为 legacy_canonical_partitions。
            return
    if not inspector.has_table(effective_name, schema=schema):
        return
    if bind.dialect.name == "postgresql":
        op.execute(sa.text(f'REVOKE ALL ON TABLE public."{effective_name}" FROM PUBLIC'))
    op.drop_table(effective_name, schema=schema)
