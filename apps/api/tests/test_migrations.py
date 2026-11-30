from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from alembic.script import ScriptDirectory

API_ROOT = Path(__file__).resolve().parents[1]
FINAL_REVISION = ScriptDirectory(str(API_ROOT / "alembic")).get_current_head()
PRE_CLEANUP_REVISION = "20260724_0092"

LEGACY_TABLES = frozenset(
    {
        "data_product_specs",
        "data_source_policy_versions",
        "data_pipeline_runs",
        "data_pipeline_step_runs",
        "data_raw_objects",
        "legacy_canonical_partitions",
        "canonical_partition_inputs",
        "data_quality_check_results",
        "legacy_dataset_snapshots",
        "dataset_snapshot_partitions",
        "dataset_releases",
        "data_outbox_events",
        "data_provider_health",
        "data_source_selections",
        "data_jobs",
        "gics_classification_imports",
        "etf_holding_snapshots",
        "etf_holding_components",
        "data_raw_snapshots",
        "data_item_records",
        "data_quality_issues",
        "data_lineage_events",
        "data_providers",
        "fx_rate_records",
        "ingestion_jobs",
        "daily_bars",
        "adjustment_factors",
        "finance_basic",
        "factor_exposure_records",
        "data_quality_results",
        "source_document_archives",
        "source_document_extractions",
    }
)
RETIRED_DATA_PLATFORM_TABLES = frozenset(
    {
        "data_sources",
        "source_streams",
        "data_assets",
        "data_contracts",
        "materialization_definitions",
        "data_runs",
        "data_task_runs",
        "asset_materializations",
        "canonical_partitions",
        "dataset_snapshots",
        "asset_releases",
        "data_query_receipts",
        "source_replica_partitions",
        "standard_data_partitions",
        "standard_data_snapshots",
    }
)
WORKFLOW_RUNTIME_TABLES = frozenset(
    {
        "workflow_runs",
        "workflow_tasks",
        "workflow_approvals",
        "workflow_audit_events",
    }
)
SOURCE_CONTROL_TABLES = frozenset(
    {
        "source_control_connections",
        "source_control_health_observations",
        "source_control_audit_events",
    }
)
REMOVED_REDUNDANT_INDEXES = frozenset(
    {
        "ix_corporate_action_broker_settlements_entitlement_id",
        "ix_corporate_action_broker_settlements_statement_entry_id",
        "ix_fx_conversion_executions_plan_id",
        "ix_fx_conversion_submissions_plan_id",
        "ix_instrument_lifecycle_event_applications_corporate_action_id",
        "ix_orders_broker_last_event_at",
        "ix_portfolio_ledger_snapshots_latest",
        "ix_rebalance_fx_requirements_fx_conversion_plan_id",
        "ix_source_control_connections_connector_code",
        "ix_trade_reviews_trade_id",
    }
)
REQUIRED_CURRENT_INDEXES = frozenset(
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


def run_alembic(
    database_path: Path,
    *arguments: str,
    succeeds: bool = True,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path}"
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    if succeeds:
        assert completed.returncode == 0, completed.stdout + completed.stderr
    else:
        assert completed.returncode != 0
    return completed


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }


def _assert_pure_target_schema(database_path: Path) -> None:
    with sqlite3.connect(database_path) as connection:
        tables = _tables(connection)
        assert "factor_comparison_views" in tables
        assert "strategy_versions" in tables
        assert "strategy_execution_applications" in tables
        assert "strategy_comparison_reviews" in tables
        assert "strategy_evidence_reviews" in tables
        assert "model_experiments" in tables
        assert "model_comparisons" in tables
        assert "strategy_model_decisions" in tables
        assert {"automation_plans", "automation_occurrences"} <= tables
        assert {
            "research_projects",
            "research_references",
            "research_evidence",
            "research_hypotheses",
            "research_conclusions",
            "research_event_candidates",
            "portfolio_opening_facts",
            "external_fact_imports",
            "external_ledger_postings",
            "policy_capital_snapshots",
            "standard_data_import_receipts",
        } <= tables
        assert {"strategy_code"} <= {
            row[1] for row in connection.execute("PRAGMA table_info(watchlists)")
        }
        assert {"strategy_code", "strategy_instrument_id"} <= {
            row[1] for row in connection.execute("PRAGMA table_info(research_projects)")
        }
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        assert revision == (FINAL_REVISION,)
        assert not tables & LEGACY_TABLES
        assert not tables & RETIRED_DATA_PLATFORM_TABLES
        assert "standard_data_cache_entries" not in tables
        assert WORKFLOW_RUNTIME_TABLES <= tables
        assert SOURCE_CONTROL_TABLES <= tables
        assert "fixed_data_access_references" in tables
        fixed_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fixed_data_access_references)")
        }
        assert fixed_columns == {
            "id",
            "item_code",
            "version_id",
            "workspace_key",
            "label",
            "owner_subject",
            "shared",
            "registered_at",
            "preparation_run_id",
            "input_versions_json",
        }
        assert "input_configurations" in tables
        assert "input_dataset_bindings" in tables

        indexes = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name IS NOT NULL"
            )
        }
        assert not indexes & REMOVED_REDUNDANT_INDEXES
        assert REQUIRED_CURRENT_INDEXES <= indexes

        workflow_triggers = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger' "
                "AND name LIKE 'trg_workflow_audit_events_%'"
            )
        }
        assert workflow_triggers == {
            "trg_workflow_audit_events_no_update",
            "trg_workflow_audit_events_no_delete",
        }

        target_factor_columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(target_position_factor_exposures)")
        }
        assert {
            "as_of",
            "source_hash",
            "snapshot_id",
            "release_id",
            "query_receipt_id",
        } <= target_factor_columns

        all_foreign_key_targets = {
            str(row[2])
            for table_name in tables
            for row in connection.execute(f'PRAGMA foreign_key_list("{table_name}")')
        }
        assert not all_foreign_key_targets & LEGACY_TABLES


def test_empty_database_direct_upgrade_produces_pure_target_schema(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "empty-direct.sqlite"

    run_alembic(database_path, "upgrade", "head")

    _assert_pure_target_schema(database_path)


def test_pre_cleanup_head_upgrades_without_legacy_objects(tmp_path: Path) -> None:
    database_path = tmp_path / "old-head.sqlite"
    run_alembic(database_path, "upgrade", PRE_CLEANUP_REVISION)
    with sqlite3.connect(database_path) as connection:
        assert LEGACY_TABLES - {
            "legacy_canonical_partitions",
            "legacy_dataset_snapshots",
        } <= _tables(connection)

    run_alembic(database_path, "upgrade", "head")

    _assert_pure_target_schema(database_path)


def test_final_cleanup_migration_rejects_in_place_downgrade(tmp_path: Path) -> None:
    database_path = tmp_path / "irreversible.sqlite"
    run_alembic(database_path, "upgrade", "head")

    completed = run_alembic(
        database_path,
        "downgrade",
        PRE_CLEANUP_REVISION,
        succeeds=False,
    )

    assert "不支持恢复旧体系" in completed.stdout + completed.stderr


def test输入桥接迁移保留旧配置且回退不改原字节(tmp_path: Path) -> None:
    database_path = tmp_path / "fixed-dataset-upgrade.sqlite"
    run_alembic(database_path, "upgrade", "20261024_0135")
    frozen = '{"contract":"wealth-os.input-configuration/v1","fixture":"旧配置原文"}'
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO input_configurations VALUES (?, ?, ?, ?, ?, ?)",
            ("original", "user:alice", "original", "sha256:" + "a" * 64, frozen, "2026-10-24"),
        )
    for _ in range(2):
        run_alembic(database_path, "upgrade", "head")
        with sqlite3.connect(database_path) as connection:
            assert connection.execute(
                "SELECT snapshot_json FROM input_configurations"
            ).fetchone() == (frozen,)
            assert connection.execute("SELECT COUNT(*) FROM input_dataset_bindings").fetchone() == (
                0,
            )
        run_alembic(database_path, "downgrade", "20261024_0135")
        with sqlite3.connect(database_path) as connection:
            assert "input_dataset_bindings" not in _tables(connection)
            assert connection.execute(
                "SELECT snapshot_json FROM input_configurations"
            ).fetchone() == (frozen,)


def test消费索引迁移不改写旧输入与运行终态(tmp_path: Path) -> None:
    database_path = tmp_path / "consumer-index.sqlite"
    run_alembic(database_path, "upgrade", "20261024_0136")
    snapshot = '{"domain_run_ref":"original","runner":{"name":"dataset.create"},"历史":"原文"}'
    values = (
        "old-run",
        "alice",
        "old-request",
        "a" * 64,
        "b" * 64,
        "SUCCEEDED",
        1,
        '{"原输入":true}',
        '{"原环境":true}',
        snapshot,
        "2026-10-24",
    )
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO program_runs (id,owner_user_id,idempotency_key,request_hash,fingerprint,"
            "status,lock_version,input_json,environment_json,snapshot,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            values,
        )
    for _ in range(2):
        run_alembic(database_path, "upgrade", "head")
        with sqlite3.connect(database_path) as connection:
            indexes = {r[1] for r in connection.execute("PRAGMA index_list(program_runs)")}
            assert "ix_program_runs_owner_domain_ref_id" in indexes
            assert (
                connection.execute(
                    "SELECT id,owner_user_id,idempotency_key,request_hash,fingerprint,"
                    "status,lock_version,input_json,environment_json,snapshot,created_at "
                    "FROM program_runs"
                ).fetchone()
                == values
            )
        run_alembic(database_path, "downgrade", "20261024_0136")
        with sqlite3.connect(database_path) as connection:
            indexes = {r[1] for r in connection.execute("PRAGMA index_list(program_runs)")}
            assert "ix_program_runs_owner_domain_ref_id" not in indexes
            assert connection.execute(
                "SELECT snapshot,status,input_json FROM program_runs"
            ).fetchone() == (snapshot, "SUCCEEDED", '{"原输入":true}')


def test_研究迁移保留现有项目引用及撤回状态(tmp_path: Path) -> None:
    database_path = tmp_path / "research-judgments.sqlite"
    previous = "20261125_0147"
    run_alembic(database_path, "upgrade", previous)
    stamp = "2026-11-25 01:00:00"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO users (id, email, display_name, password_hash, is_active, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("owner", "owner@example.test", "样本用户", "unusable", True, stamp, stamp),
        )
        connection.execute(
            "INSERT INTO research_projects (id, owner_user_id, request_key, title, focus, "
            "question, scope, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("project", "owner", "fixture", "收录历史材料", "样本证券", "样本问题", "", stamp),
        )
        connection.execute(
            "INSERT INTO research_references (id, project_id, reference_key, kind, title, "
            "known_at, created_at, state, state_updated_at, uri) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "source",
                "project",
                "fixture",
                "zotero",
                "历史材料",
                stamp,
                stamp,
                "withdrawn",
                stamp,
                "zotero://select/library/items/FIXTURE",
            ),
        )
        records = connection.execute("SELECT * FROM research_references").fetchall()
    run_alembic(database_path, "upgrade", "head")
    with sqlite3.connect(database_path) as connection:
        assert {"research_evidence", "research_hypotheses"} <= _tables(connection)
        assert connection.execute("SELECT * FROM research_references").fetchall() == records
        connection.execute("PRAGMA foreign_keys=ON")
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    run_alembic(database_path, "downgrade", previous)
    with sqlite3.connect(database_path) as connection:
        assert not {"research_evidence", "research_hypotheses"} & _tables(connection)
        assert connection.execute("SELECT * FROM research_references").fetchall() == records
