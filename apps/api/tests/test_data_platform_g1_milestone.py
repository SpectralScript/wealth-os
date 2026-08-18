from __future__ import annotations

import ast
import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

import app.infrastructure.data as data_infrastructure
import app.models as legacy_models
from app.application import data as data_application
from app.db.base import Base
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
)

API_ROOT = Path(__file__).resolve().parents[1]

G1_TABLES_BY_REVISION = {
    "20260729_0094": {"source_connectors", "stream_definitions"},
    "20260729_0095": {"data_sources", "source_streams", "source_health_checks"},
    "20260729_0096": {"data_assets", "data_contracts"},
    "20260729_0097": {"materialization_definitions", "materialization_inputs"},
    "20260729_0098": {
        "source_selection_policies",
        "source_selection_policy_entries",
    },
    "20260729_0099": {
        "asset_check_definitions",
        "quality_policy_versions",
        "quality_policy_check_specs",
        "asset_check_results",
        "quality_issues",
        "quality_issue_result_links",
    },
    "20260729_0100": {
        "data_automation_policies",
        "data_runs",
        "run_partitions",
        "data_task_runs",
        "data_execution_attempts",
    },
    "20260729_0101": {
        "raw_objects",
        "extraction_events",
        "asset_materializations",
        "canonical_partitions",
    },
    "20260729_0102": {
        "dataset_snapshots",
        "asset_releases",
        "asset_release_heads",
    },
    "20260729_0103": {"lineage_events", "data_query_receipts"},
}
G1_TABLES = frozenset().union(*G1_TABLES_BY_REVISION.values())
POST_G1_COLUMNS = {
    "data_sources": frozenset({"connector_code", "health_check_interval_seconds"}),
    "data_assets": frozenset({"data_layer", "asset_subtype"}),
}
POST_G1_INDEXES = {"data_assets": frozenset({"ix_data_assets_data_layer"})}
POST_G1_UNIQUE_CONSTRAINTS = {
    "data_sources": frozenset({("connector_code",)}),
    "source_connectors": frozenset({("id", "code")}),
}
POST_G1_FOREIGN_KEYS = {
    "data_sources": frozenset(
        {
            (
                ("source_connector_id", "connector_code"),
                ("source_connectors.id", "source_connectors.code"),
            )
        }
    )
}

G1_REPOSITORY_PROTOCOLS = {
    "SourceConnectorRepository",
    "StreamDefinitionRepository",
    "SourceRepository",
    "SourceStreamRepository",
    "SourceHealthCheckRepository",
    "DataAssetRepository",
    "DataContractRepository",
    "MaterializationDefinitionRepository",
    "SourceSelectionPolicyRepository",
    "AssetCheckDefinitionRepository",
    "QualityPolicyVersionRepository",
    "AssetCheckResultRepository",
    "QualityIssueRepository",
    "AutomationPolicyRepository",
    "DataRunRepository",
    "RunPartitionRepository",
    "DataTaskRunRepository",
    "DataExecutionAttemptRepository",
    "RawObjectRepository",
    "ExtractionEventRepository",
    "AssetMaterializationRepository",
    "CanonicalPartitionRepository",
    "DatasetSnapshotRepository",
    "AssetReleaseRepository",
    "AssetReleaseHeadRepository",
    "LineageEventRepository",
    "QueryReceiptRepository",
}


def key(value: str) -> tuple[str, ...]:
    return tuple(value.split())


def edge(
    columns: str,
    targets: str,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    return key(columns), key(targets)


EXPECTED_KEYS = {
    "asset_check_definitions": (
        key("id"),
        {key("code version"), key("id code version")},
    ),
    "asset_check_results": (
        key("id"),
        {key("id data_asset_id data_contract_id")},
    ),
    "asset_materializations": (
        key("id"),
        {
            key("id run_id data_asset_id data_contract_id quality_policy_version_id"),
            key("run_id materialization_definition_id"),
        },
    ),
    "asset_release_heads": (key("data_asset_id channel"), set()),
    "asset_releases": (
        key("id"),
        {
            key("data_asset_id channel generation"),
            key("id data_asset_id channel generation"),
            key("id data_asset_id channel generation snapshot_id"),
        },
    ),
    "canonical_partitions": (
        key("id"),
        {
            key(
                "data_contract_id materialization_definition_id "
                "input_hash partition_key_hash"
            )
        },
    ),
    "data_assets": (key("id"), {key("asset_key")}),
    "data_automation_policies": (
        key("id revision"),
        {
            key(
                "id revision data_asset_id data_contract_id "
                "source_selection_policy_id quality_policy_version_id"
            ),
            key("policy_key revision"),
        },
    ),
    "data_contracts": (
        key("id"),
        {key("data_asset_id version"), key("id data_asset_id")},
    ),
    "data_execution_attempts": (
        key("id"),
        {key("task_run_id attempt_number")},
    ),
    "data_query_receipts": (key("id"), {key("receipt_hash")}),
    "data_runs": (
        key("id"),
        {
            key("id data_asset_id"),
            key("id data_asset_id data_contract_id quality_policy_version_id"),
            key("id data_contract_id source_selection_policy_id"),
            key("idempotency_namespace idempotency_key"),
        },
    ),
    "data_sources": (
        key("id"),
        {key("connector_code"), key("id source_connector_id"), key("source_key")},
    ),
    "data_task_runs": (
        key("id"),
        {
            key("run_id idempotency_key"),
            key("run_id sequence"),
            key("run_id task_key"),
        },
    ),
    "dataset_snapshots": (
        key("id"),
        {
            key("asset_materialization_id"),
            key("data_asset_id manifest_hash"),
            key("id data_asset_id"),
        },
    ),
    "extraction_events": (
        key("id"),
        {key("task_run_id event_sequence")},
    ),
    "lineage_events": (key("id"), {key("event_hash")}),
    "materialization_definitions": (
        key("id"),
        {key("code version"), key("id data_contract_id")},
    ),
    "materialization_inputs": (
        key("materialization_definition_id input_name"),
        {key("materialization_definition_id sequence")},
    ),
    "quality_issue_result_links": (
        key("quality_issue_id asset_check_result_id"),
        set(),
    ),
    "quality_issues": (
        key("id"),
        {key("id data_asset_id data_contract_id")},
    ),
    "quality_policy_check_specs": (
        key("quality_policy_version_id sequence"),
        {
            key("quality_policy_version_id asset_check_code"),
            key("quality_policy_version_id asset_check_definition_id"),
        },
    ),
    "quality_policy_versions": (
        key("id"),
        {key("data_contract_id version"), key("id data_contract_id")},
    ),
    "raw_objects": (
        key("id"),
        {key("sha256 media_type content_encoding retention_class")},
    ),
    "run_partitions": (
        key("id"),
        {key("id run_id"), key("run_id partition_key_hash")},
    ),
    "source_connectors": (
        key("id"),
        {key("code connector_version"), key("code revision"), key("id code")},
    ),
    "source_health_checks": (key("id"), set()),
    "source_selection_policies": (
        key("id"),
        {key("data_contract_id version"), key("id data_contract_id")},
    ),
    "source_selection_policy_entries": (
        key("source_selection_policy_id priority"),
        set(),
    ),
    "source_streams": (
        key("id"),
        {key("id source_id"), key("source_id stream_definition_id")},
    ),
    "stream_definitions": (
        key("id"),
        {
            key("id source_connector_id"),
            key("source_connector_id stream_key revision"),
        },
    ),
}

EXPECTED_FOREIGN_KEYS = {
    "asset_check_results": {
        edge("asset_check_definition_id", "asset_check_definitions.id"),
        edge(
            "asset_materialization_id run_id data_asset_id data_contract_id "
            "quality_policy_version_id",
            "asset_materializations.id asset_materializations.run_id "
            "asset_materializations.data_asset_id asset_materializations.data_contract_id "
            "asset_materializations.quality_policy_version_id",
        ),
        edge("data_asset_id", "data_assets.id"),
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
        edge(
            "quality_policy_version_id asset_check_definition_id",
            "quality_policy_check_specs.quality_policy_version_id "
            "quality_policy_check_specs.asset_check_definition_id",
        ),
        edge(
            "quality_policy_version_id data_contract_id",
            "quality_policy_versions.id quality_policy_versions.data_contract_id",
        ),
        edge(
            "run_id data_asset_id data_contract_id quality_policy_version_id",
            "data_runs.id data_runs.data_asset_id data_runs.data_contract_id "
            "data_runs.quality_policy_version_id",
        ),
    },
    "asset_materializations": {
        edge(
            "materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge(
            "run_id data_asset_id data_contract_id quality_policy_version_id",
            "data_runs.id data_runs.data_asset_id data_runs.data_contract_id "
            "data_runs.quality_policy_version_id",
        ),
    },
    "asset_release_heads": {
        edge(
            "asset_release_id data_asset_id channel generation snapshot_id",
            "asset_releases.id asset_releases.data_asset_id asset_releases.channel "
            "asset_releases.generation asset_releases.snapshot_id",
        )
    },
    "asset_releases": {
        edge(
            "previous_release_id data_asset_id channel previous_generation",
            "asset_releases.id asset_releases.data_asset_id asset_releases.channel "
            "asset_releases.generation",
        ),
        edge(
            "snapshot_id data_asset_id",
            "dataset_snapshots.id dataset_snapshots.data_asset_id",
        ),
    },
    "canonical_partitions": {
        edge(
            "asset_materialization_id run_id data_asset_id data_contract_id "
            "quality_policy_version_id",
            "asset_materializations.id asset_materializations.run_id "
            "asset_materializations.data_asset_id asset_materializations.data_contract_id "
            "asset_materializations.quality_policy_version_id",
        ),
        edge("created_by_task_run_id", "data_task_runs.id"),
        edge(
            "materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge("run_partition_id run_id", "run_partitions.id run_partitions.run_id"),
    },
    "data_automation_policies": {
        edge("data_asset_id", "data_assets.id"),
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
        edge(
            "quality_policy_version_id data_contract_id",
            "quality_policy_versions.id quality_policy_versions.data_contract_id",
        ),
        edge(
            "source_selection_policy_id data_contract_id",
            "source_selection_policies.id source_selection_policies.data_contract_id",
        ),
    },
    "data_contracts": {edge("data_asset_id", "data_assets.id")},
    "data_execution_attempts": {edge("task_run_id", "data_task_runs.id")},
    "data_query_receipts": {
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
        edge(
            "release_id data_asset_id release_channel release_generation snapshot_id",
            "asset_releases.id asset_releases.data_asset_id asset_releases.channel "
            "asset_releases.generation asset_releases.snapshot_id",
        ),
        edge(
            "snapshot_id data_asset_id",
            "dataset_snapshots.id dataset_snapshots.data_asset_id",
        ),
    },
    "data_runs": {
        edge(
            "automation_policy_id automation_policy_revision data_asset_id "
            "data_contract_id source_selection_policy_id quality_policy_version_id",
            "data_automation_policies.id data_automation_policies.revision "
            "data_automation_policies.data_asset_id "
            "data_automation_policies.data_contract_id "
            "data_automation_policies.source_selection_policy_id "
            "data_automation_policies.quality_policy_version_id",
        ),
        edge("data_asset_id", "data_assets.id"),
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
        edge("parent_run_id data_asset_id", "data_runs.id data_runs.data_asset_id"),
        edge(
            "quality_policy_version_id data_contract_id",
            "quality_policy_versions.id quality_policy_versions.data_contract_id",
        ),
        edge(
            "source_selection_policy_id data_contract_id",
            "source_selection_policies.id source_selection_policies.data_contract_id",
        ),
    },
    "data_sources": {
        edge("source_connector_id", "source_connectors.id"),
        edge(
            "source_connector_id connector_code",
            "source_connectors.id source_connectors.code",
        ),
    },
    "data_task_runs": {
        edge("run_id", "data_runs.id"),
        edge("run_partition_id run_id", "run_partitions.id run_partitions.run_id"),
    },
    "dataset_snapshots": {
        edge(
            "asset_materialization_id created_by_run_id data_asset_id "
            "data_contract_id quality_policy_version_id",
            "asset_materializations.id asset_materializations.run_id "
            "asset_materializations.data_asset_id asset_materializations.data_contract_id "
            "asset_materializations.quality_policy_version_id",
        ),
        edge(
            "materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge(
            "quality_policy_version_id data_contract_id",
            "quality_policy_versions.id quality_policy_versions.data_contract_id",
        ),
        edge(
            "source_selection_policy_id data_contract_id",
            "source_selection_policies.id source_selection_policies.data_contract_id",
        ),
    },
    "extraction_events": {
        edge("raw_object_id", "raw_objects.id"),
        edge("run_id", "data_runs.id"),
        edge("run_partition_id run_id", "run_partitions.id run_partitions.run_id"),
        edge("source_id", "data_sources.id"),
        edge("source_stream_id source_id", "source_streams.id source_streams.source_id"),
        edge("task_run_id", "data_task_runs.id"),
    },
    "lineage_events": {
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
        edge(
            "materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge("run_id data_asset_id", "data_runs.id data_runs.data_asset_id"),
    },
    "materialization_definitions": {edge("data_contract_id", "data_contracts.id")},
    "materialization_inputs": {
        edge("materialization_definition_id", "materialization_definitions.id"),
        edge("upstream_asset_key", "data_assets.asset_key"),
    },
    "quality_issue_result_links": {
        edge(
            "asset_check_result_id data_asset_id data_contract_id",
            "asset_check_results.id asset_check_results.data_asset_id "
            "asset_check_results.data_contract_id",
        ),
        edge(
            "quality_issue_id data_asset_id data_contract_id",
            "quality_issues.id quality_issues.data_asset_id "
            "quality_issues.data_contract_id",
        ),
    },
    "quality_issues": {
        edge("data_asset_id", "data_assets.id"),
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
    },
    "quality_policy_check_specs": {
        edge(
            "asset_check_definition_id asset_check_code asset_check_version",
            "asset_check_definitions.id asset_check_definitions.code "
            "asset_check_definitions.version",
        ),
        edge(
            "quality_policy_version_id data_contract_id",
            "quality_policy_versions.id quality_policy_versions.data_contract_id",
        ),
    },
    "quality_policy_versions": {edge("data_contract_id", "data_contracts.id")},
    "run_partitions": {
        edge(
            "run_id data_contract_id source_selection_policy_id",
            "data_runs.id data_runs.data_contract_id "
            "data_runs.source_selection_policy_id",
        ),
        edge(
            "selected_materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge("source_id", "data_sources.id"),
        edge(
            "source_selection_policy_id selected_policy_entry_priority",
            "source_selection_policy_entries.source_selection_policy_id "
            "source_selection_policy_entries.priority",
        ),
        edge("source_stream_id source_id", "source_streams.id source_streams.source_id"),
    },
    "source_health_checks": {
        edge("source_stream_id source_id", "source_streams.id source_streams.source_id")
    },
    "source_selection_policies": {
        edge("data_asset_id", "data_assets.id"),
        edge(
            "data_contract_id data_asset_id",
            "data_contracts.id data_contracts.data_asset_id",
        ),
    },
    "source_selection_policy_entries": {
        edge(
            "materialization_definition_id data_contract_id",
            "materialization_definitions.id materialization_definitions.data_contract_id",
        ),
        edge("source_id", "data_sources.id"),
        edge(
            "source_selection_policy_id data_contract_id",
            "source_selection_policies.id source_selection_policies.data_contract_id",
        ),
        edge("source_stream_id source_id", "source_streams.id source_streams.source_id"),
    },
    "source_streams": {
        edge(
            "source_id source_connector_id",
            "data_sources.id data_sources.source_connector_id",
        ),
        edge(
            "stream_definition_id source_connector_id",
            "stream_definitions.id stream_definitions.source_connector_id",
        ),
    },
    "stream_definitions": {edge("source_connector_id", "source_connectors.id")},
}

EXPECTED_INDEX_NAMES = {
    "asset_check_definitions": {"uq_asset_check_definitions_active_code"},
    "asset_check_results": {
        "ix_asset_check_results_asset",
        "ix_asset_check_results_contract",
        "ix_asset_check_results_definition",
        "ix_asset_check_results_materialization",
        "ix_asset_check_results_policy",
        "ix_asset_check_results_run",
    },
    "asset_materializations": {
        "ix_asset_materializations_data_asset_id",
        "ix_asset_materializations_data_contract_id",
        "ix_asset_materializations_materialization_definition_id",
        "ix_asset_materializations_run_id",
        "ix_asset_materializations_status",
    },
    "asset_release_heads": set(),
    "asset_releases": {
        "ix_asset_releases_asset_channel_published",
        "ix_asset_releases_snapshot_id",
    },
    "canonical_partitions": {
        "ix_canonical_partitions_asset_materialization_id",
        "ix_canonical_partitions_asset_partition",
        "ix_canonical_partitions_data_asset_id",
        "ix_canonical_partitions_run_id",
    },
    "data_assets": {"ix_data_assets_data_layer", "ix_data_assets_domain"},
    "data_automation_policies": {
        "ix_data_automation_policies_data_asset_id",
        "ix_data_automation_policies_data_contract_id",
        "ix_data_automation_policies_next_fire_at",
        "ix_data_automation_policies_quality_policy_version_id",
        "ix_data_automation_policies_source_selection_policy_id",
        "ix_data_automation_policies_status",
        "uq_data_automation_policies_operational_key",
    },
    "data_contracts": {
        "ix_data_contracts_data_asset_id",
        "uq_data_contracts_active_asset",
    },
    "data_execution_attempts": {
        "ix_data_execution_attempts_expired",
        "ix_data_execution_attempts_heartbeat_at",
        "ix_data_execution_attempts_lease_expires_at",
        "ix_data_execution_attempts_status",
        "ix_data_execution_attempts_task_run_id",
        "ix_data_execution_attempts_worker_id",
        "uq_data_execution_attempts_active_task",
    },
    "data_query_receipts": {
        "ix_data_query_receipts_asset_created",
        "ix_data_query_receipts_consumer",
        "ix_data_query_receipts_snapshot_created",
    },
    "data_runs": {
        "ix_data_runs_asset_created",
        "ix_data_runs_data_asset_id",
        "ix_data_runs_data_contract_id",
        "ix_data_runs_parent_run_id",
        "ix_data_runs_quality_policy_version_id",
        "ix_data_runs_source_selection_policy_id",
        "ix_data_runs_status",
    },
    "data_sources": {
        "ix_data_sources_source_connector_id",
    },
    "data_task_runs": {
        "ix_data_task_runs_claimable",
        "ix_data_task_runs_retry_due",
        "ix_data_task_runs_run_id",
        "ix_data_task_runs_run_partition_id",
        "ix_data_task_runs_status",
    },
    "dataset_snapshots": {
        "ix_dataset_snapshots_asset_created",
        "ix_dataset_snapshots_asset_materialization_id",
        "ix_dataset_snapshots_created_by_run_id",
        "ix_dataset_snapshots_data_asset_id",
    },
    "extraction_events": {
        "ix_extraction_events_raw_object_id",
        "ix_extraction_events_request_fingerprint",
        "ix_extraction_events_run_id",
        "ix_extraction_events_run_partition_id",
        "ix_extraction_events_source_id",
        "ix_extraction_events_source_stream_id",
        "ix_extraction_events_source_time",
        "ix_extraction_events_task_run_id",
    },
    "lineage_events": {
        "ix_lineage_events_asset_time",
        "ix_lineage_events_run_time",
    },
    "materialization_definitions": {
        "ix_materialization_definitions_contract",
        "uq_materialization_definitions_active_code",
    },
    "materialization_inputs": {"ix_materialization_inputs_upstream_asset"},
    "quality_issue_result_links": set(),
    "quality_issues": {
        "ix_quality_issues_asset",
        "ix_quality_issues_contract",
        "ix_quality_issues_owner",
        "ix_quality_issues_status",
    },
    "quality_policy_check_specs": {
        "ix_quality_policy_check_specs_definition"
    },
    "quality_policy_versions": {
        "ix_quality_policy_versions_contract",
        "uq_quality_policy_versions_active_contract",
    },
    "raw_objects": set(),
    "run_partitions": {
        "ix_run_partitions_run_id",
        "ix_run_partitions_selected_materialization_definition_id",
        "ix_run_partitions_source_id",
        "ix_run_partitions_source_stream_id",
        "ix_run_partitions_status",
    },
    "source_connectors": {"uq_source_connectors_active_code"},
    "source_health_checks": {"ix_source_health_checks_stream_checked"},
    "source_selection_policies": {
        "ix_source_selection_policies_asset",
        "ix_source_selection_policies_contract",
        "uq_source_selection_policies_active_contract",
    },
    "source_selection_policy_entries": {
        "ix_source_selection_entries_definition",
        "ix_source_selection_entries_source",
        "ix_source_selection_entries_source_stream",
    },
    "source_streams": {
        "ix_source_streams_source_id",
        "ix_source_streams_stream_definition_id",
    },
    "stream_definitions": {"uq_stream_definitions_active_key"},
}

PARTIAL_UNIQUE_INDEXES = {
    "uq_source_connectors_active_code",
    "uq_stream_definitions_active_key",
    "uq_data_contracts_active_asset",
    "uq_materialization_definitions_active_code",
    "uq_source_selection_policies_active_contract",
    "uq_asset_check_definitions_active_code",
    "uq_quality_policy_versions_active_contract",
    "uq_data_automation_policies_operational_key",
    "uq_data_execution_attempts_active_task",
}


def _constraint_columns(
    table: sa.Table,
    constraint_type: type[sa.ColumnCollectionConstraint],
) -> set[tuple[str, ...]]:
    return {
        tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, constraint_type)
    }


def _foreign_key_graph(table: sa.Table) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    return {
        (
            tuple(constraint.columns.keys()),
            tuple(
                element.target_fullname.removeprefix(f"{DATA_PLATFORM_SCHEMA}.")
                for element in constraint.elements
            ),
        )
        for constraint in table.constraints
        if isinstance(constraint, sa.ForeignKeyConstraint)
    }


def _created_tables(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tables: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "op"
            and node.func.attr == "create_table"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            tables.add(node.args[0].value)
    return tables


def _assigned_string(path: Path, variable_name: str) -> str | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        if node.target.id != variable_name:
            continue
        if isinstance(node.value, ast.Constant) and (
            isinstance(node.value.value, str) or node.value.value is None
        ):
            return node.value.value
    raise AssertionError(f"{path.name} 缺少 {variable_name}。")


def run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_g1_has_exact_stage_table_ownership_and_linear_migration_chain() -> None:
    assert len(G1_TABLES) == 31
    assert set(EXPECTED_KEYS) == G1_TABLES
    assert set(EXPECTED_INDEX_NAMES) == G1_TABLES

    previous_revision = "20260728_0093"
    for revision, expected_tables in G1_TABLES_BY_REVISION.items():
        paths = list((API_ROOT / "alembic/versions").glob(f"{revision}_*.py"))
        assert len(paths) == 1
        path = paths[0]
        assert _assigned_string(path, "revision") == revision
        assert _assigned_string(path, "down_revision") == previous_revision
        assert _created_tables(path) == expected_tables
        previous_revision = revision

    assert previous_revision == "20260729_0103"


def test_g1_metadata_matches_blueprint_keys_foreign_keys_and_indexes() -> None:
    tables = {
        table.name: table
        for table in DataPlatformBase.metadata.tables.values()
        if table.name in G1_TABLES
    }
    assert set(tables) == G1_TABLES

    for table_name, table in tables.items():
        expected_primary_key, expected_uniques = EXPECTED_KEYS[table_name]
        assert tuple(table.primary_key.columns.keys()) == expected_primary_key
        assert _constraint_columns(table, sa.UniqueConstraint) == expected_uniques
        assert _foreign_key_graph(table) == EXPECTED_FOREIGN_KEYS.get(table_name, set())
        assert {index.name for index in table.indexes} == EXPECTED_INDEX_NAMES[table_name]


def test_g1_repository_ports_and_orm_registration_stay_in_new_boundary() -> None:
    actual_protocols = {
        name
        for name in data_application.__all__
        if name.endswith("Repository")
    }
    model_classes = {
        mapper.class_.__name__: mapper.class_
        for mapper in DataPlatformBase.registry.mappers
    }

    assert G1_REPOSITORY_PROTOCOLS <= actual_protocols
    assert len(model_classes) >= len(G1_TABLES)
    assert all(
        name in data_infrastructure.__all__
        and getattr(data_infrastructure, name) is model_class
        for name, model_class in model_classes.items()
    )
    assert set(model_classes).isdisjoint(legacy_models.__all__)
    assert all(not hasattr(legacy_models, name) for name in model_classes)
    assert DataPlatformBase.metadata is not Base.metadata
    assert set(DataPlatformBase.metadata.tables).isdisjoint(Base.metadata.tables)
    assert not {
        foreign_key.target_fullname
        for table in DataPlatformBase.metadata.tables.values()
        for foreign_key in table.foreign_keys
        if not foreign_key.target_fullname.startswith(f"{DATA_PLATFORM_SCHEMA}.")
    }


def test_empty_sqlite_upgrade_and_whole_g1_round_trip(tmp_path: Path) -> None:
    database_path = tmp_path / "g1-milestone.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables_at_head = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert revision == ("20260730_0111",)
    assert G1_TABLES <= tables_at_head

    downgrade = run_alembic(database_url, "downgrade", "20260728_0093")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables_at_foundation = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        legacy_snapshot_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(dataset_snapshots)")
        }
        legacy_partition_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(canonical_partitions)")
        }
    assert revision == ("20260728_0093",)
    assert not (
        G1_TABLES - {"dataset_snapshots", "canonical_partitions"}
    ) & tables_at_foundation
    assert "asset_materialization_id" not in legacy_snapshot_columns
    assert "product_code" in legacy_snapshot_columns
    assert "asset_materialization_id" not in legacy_partition_columns

    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        final_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert revision == ("20260818_0125",)
    assert G1_TABLES <= final_tables
    assert "legacy_dataset_snapshots" not in final_tables


def _actual_fk_graph(
    foreign_keys: Iterable[dict[str, Any]],
) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    return {
        (
            tuple(item["constrained_columns"]),
            tuple(
                f"{item['referred_table']}.{column}"
                for column in item["referred_columns"]
            ),
        )
        for item in foreign_keys
    }


def _assert_postgresql_schema_matches_metadata(
    connection: sa.Connection,
    *,
    excluded_columns: dict[str, frozenset[str]] | None = None,
    excluded_indexes: dict[str, frozenset[str]] | None = None,
    excluded_unique_constraints: dict[str, frozenset[tuple[str, ...]]] | None = None,
    excluded_foreign_keys: dict[
        str,
        frozenset[tuple[tuple[str, ...], tuple[str, ...]]],
    ]
    | None = None,
) -> None:
    inspector = sa.inspect(connection)
    actual_tables = set(inspector.get_table_names(schema=DATA_PLATFORM_SCHEMA))
    expected_tables = {
        table.name: table
        for table in DataPlatformBase.metadata.tables.values()
        if table.name in G1_TABLES
    }
    assert G1_TABLES <= actual_tables
    mismatches: list[str] = []

    for table_name, table in expected_tables.items():
        table_excluded_columns = (excluded_columns or {}).get(table_name, frozenset())
        actual_columns = inspector.get_columns(table_name, schema=DATA_PLATFORM_SCHEMA)
        actual_column_names = {column["name"] for column in actual_columns}
        expected_column_names = set(table.columns.keys()) - table_excluded_columns
        if actual_column_names != expected_column_names:
            mismatches.append(
                f"{table_name}.columns: {actual_column_names} != {expected_column_names}"
            )
        actual_nullability = {
            column["name"]: column["nullable"]
            for column in actual_columns
        }
        expected_nullability = {
            column.name: column.nullable
            for column in table.columns
            if column.name not in table_excluded_columns
        }
        if actual_nullability != expected_nullability:
            mismatches.append(
                f"{table_name}.nullability: "
                f"{actual_nullability} != {expected_nullability}"
            )
        actual_primary_key = inspector.get_pk_constraint(
            table_name,
            schema=DATA_PLATFORM_SCHEMA,
        )
        actual_primary_columns = tuple(actual_primary_key["constrained_columns"])
        expected_primary_columns = tuple(table.primary_key.columns.keys())
        if actual_primary_columns != expected_primary_columns:
            mismatches.append(
                f"{table_name}.primary_key: "
                f"{actual_primary_columns} != {expected_primary_columns}"
            )
        actual_uniques = {
            tuple(item["column_names"])
            for item in inspector.get_unique_constraints(
                table_name,
                schema=DATA_PLATFORM_SCHEMA,
            )
        }
        expected_uniques = _constraint_columns(table, sa.UniqueConstraint) - (
            excluded_unique_constraints or {}
        ).get(table_name, frozenset())
        if actual_uniques != expected_uniques:
            mismatches.append(
                f"{table_name}.uniques: {actual_uniques} != {expected_uniques}"
            )
        actual_foreign_keys = _actual_fk_graph(
            inspector.get_foreign_keys(table_name, schema=DATA_PLATFORM_SCHEMA)
        )
        expected_foreign_keys = _foreign_key_graph(table) - (
            excluded_foreign_keys or {}
        ).get(table_name, frozenset())
        if actual_foreign_keys != expected_foreign_keys:
            mismatches.append(
                f"{table_name}.foreign_keys: "
                f"{actual_foreign_keys} != {expected_foreign_keys}"
            )
        actual_indexes = {
            item["name"]: (
                tuple(item["column_names"]),
                item["unique"],
            )
            for item in inspector.get_indexes(
                table_name,
                schema=DATA_PLATFORM_SCHEMA,
            )
            if "duplicates_constraint" not in item
        }
        expected_indexes = {
            index.name: (
                tuple(column.name for column in index.columns),
                index.unique,
            )
            for index in table.indexes
            if index.name not in (excluded_indexes or {}).get(table_name, frozenset())
        }
        if actual_indexes != expected_indexes:
            mismatches.append(
                f"{table_name}.indexes: {actual_indexes} != {expected_indexes}"
            )

    if mismatches:
        raise AssertionError("PostgreSQL 与 G1 ORM metadata 不一致：\n" + "\n".join(mismatches))

    index_rows = connection.execute(
        sa.text(
            "SELECT indexname, indexdef "
            "FROM pg_indexes "
            "WHERE schemaname = 'data_platform' "
            "AND indexname = ANY(:index_names)"
        ),
        {"index_names": sorted(PARTIAL_UNIQUE_INDEXES)},
    )
    actual_partial = {
        row.indexname
        for row in index_rows
        if "UNIQUE INDEX" in row.indexdef and " WHERE " in row.indexdef
    }
    assert actual_partial == PARTIAL_UNIQUE_INDEXES


def test_postgresql_schema_matches_metadata_and_survives_whole_g1_round_trip() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境执行 G1 实库总门禁。")

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            _assert_postgresql_schema_matches_metadata(
                connection,
                excluded_columns=POST_G1_COLUMNS,
                excluded_indexes=POST_G1_INDEXES,
                excluded_unique_constraints=POST_G1_UNIQUE_CONSTRAINTS,
                excluded_foreign_keys=POST_G1_FOREIGN_KEYS,
            )
    finally:
        engine.dispose()

    downgrade = run_alembic(database_url, "downgrade", "20260728_0093")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            assert (
                sa.inspect(connection).get_table_names(schema=DATA_PLATFORM_SCHEMA)
                == []
            )
    finally:
        engine.dispose()

    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            _assert_postgresql_schema_matches_metadata(connection)
    finally:
        engine.dispose()
