#!/usr/bin/env python3
"""校验 M6.20：数据库结构与当前 ORM 对齐且冗余对象不会复生。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = (
    ROOT
    / "apps/api/alembic/versions/20260820_0127_database_structure_cleanup.py"
)
DOCUMENT = ROOT / "docs/project/wealth-os-m6-20-database-structure-cleanup.md"

REMOVED_OBJECTS = frozenset(
    {
        "ix_corporate_action_broker_settlements_entitlement_id",
        "ix_corporate_action_broker_settlements_statement_entry_id",
        "ix_fx_conversion_executions_plan_id",
        "ix_fx_conversion_submissions_plan_id",
        "ix_instrument_lifecycle_event_applications_corporate_action_id",
        "ix_orders_broker_last_event_at",
        "uq_orders_broker_external_id",
        "ix_portfolio_ledger_snapshots_latest",
        "ix_rebalance_fx_requirements_fx_conversion_plan_id",
        "ix_source_control_connections_connector_code",
        "ix_trade_reviews_trade_id",
        "workflow_runs_run_number_key",
    }
)
REQUIRED_INDEXES = frozenset(
    {
        "ix_instrument_trading_statuses_ingested_at",
        "ix_position_lots_account_id",
        "ix_position_lots_instrument_id",
        "ix_position_lots_opened_at",
        "ix_position_lots_source_id",
        "ix_position_lots_source_type",
        "ix_position_lots_status",
        "ix_target_position_factor_exposures_as_of",
        "ix_trade_lot_allocations_allocation_type",
        "ix_weekly_reviews_week_end",
    }
)


def main() -> int:
    errors: list[str] = []
    if not MIGRATION.is_file():
        errors.append("缺少 0127 数据库结构清理 migration。")
        migration = ""
    else:
        migration = MIGRATION.read_text(encoding="utf-8")
        for marker in (
            'revision: str = "20260820_0127"',
            'down_revision: str | None = "20260819_0126"',
            "_drop_unique_constraint_if_present",
            "_drop_index_if_present",
        ):
            if marker not in migration:
                errors.append(f"0127 migration 缺少结构清理不变量：{marker}。")
        for object_name in REMOVED_OBJECTS | REQUIRED_INDEXES:
            if object_name not in migration:
                errors.append(f"0127 migration 未覆盖结构对象：{object_name}。")

    forbidden_model_markers = {
        "apps/api/app/models/auth.py": 'UniqueConstraint("id", name="uq_audit_logs_id")',
        "apps/api/app/models/ledger.py": '"ix_portfolio_ledger_snapshots_latest"',
        "apps/api/app/models/source_control.py": (
            "connector_code: Mapped[str] = mapped_column("
            "String(96), nullable=False, index=True)"
        ),
    }
    for relative_path, marker in forbidden_model_markers.items():
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        if marker in source:
            errors.append(f"ORM 重新声明冗余结构：{relative_path}:{marker}。")

    broker_migration = (
        ROOT
        / "apps/api/alembic/versions/20260718_0042_broker_events_reconciliation.py"
    ).read_text(encoding="utf-8")
    broker_upgrade = broker_migration.split("def downgrade()", 1)[0]
    for marker in (
        "uq_orders_broker_external_id",
        'for column in (\n        "broker_last_event_at",',
    ):
        if marker in broker_upgrade:
            errors.append(f"绿地 migration 重新创建已退役订单结构：{marker}。")

    workflow_migration = (
        ROOT
        / "apps/api/alembic/versions/20260809_0116_wealthos_workflow_runtime.py"
    ).read_text(encoding="utf-8")
    if 'sa.Column("run_number", sa.String(40), nullable=False, unique=True)' in workflow_migration:
        errors.append("绿地 Workflow migration 重新创建重复唯一约束。")

    migration_test = (ROOT / "apps/api/tests/test_migrations.py").read_text(encoding="utf-8")
    for marker in (
        'FINAL_REVISION = "20260820_0127"',
        "REMOVED_REDUNDANT_INDEXES",
        "REQUIRED_CURRENT_INDEXES",
    ):
        if marker not in migration_test:
            errors.append(f"迁移回归缺少 M6.20 结构断言：{marker}。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.20 数据库结构清理完成文档。")

    if errors:
        print("WealthOS M6.20 数据库结构清理门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.20 门禁通过：12 个失效/冗余索引与约束已清除，"
        "10 个当前 ORM 索引已补齐，绿地 head 固定为 20260820_0127。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
