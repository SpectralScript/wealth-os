from __future__ import annotations

import inspect
import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.application.data import (
    AssetCheckDefinitionRepository,
    AssetCheckResultRepository,
    QualityIssueRepository,
    QualityPolicyVersionRepository,
)
from app.domain.data import (
    AssetCheckCode,
    AssetCheckDefinition,
    AssetCheckEvaluatorRef,
    AssetCheckExecutionPhase,
    AssetCheckResult,
    AssetCheckResultStatus,
    AssetCheckTargetKind,
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DefinitionStatus,
    PartitionKey,
    Purpose,
    QualityDimension,
    QualityEvidenceKind,
    QualityEvidenceRef,
    QualityFinding,
    QualityGate,
    QualityIssue,
    QualityIssueStatus,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QualitySeverity,
    QualityWaiverPolicy,
    validate_asset_check_definition_target,
    validate_asset_check_result_references,
    validate_quality_issue_results,
    validate_quality_issue_waiver,
    validate_quality_policy_references,
)
from app.infrastructure.data import (
    AssetCheckDefinitionModel,
    AssetCheckResultModel,
    AssetMaterializationModel,
    DataAssetModel,
    DataContractModel,
    DataPlatformBase,
    DataRunModel,
    MaterializationDefinitionModel,
    QualityIssueModel,
    QualityIssueResultLinkModel,
    QualityPolicyCheckSpecModel,
    QualityPolicyVersionModel,
    SourceSelectionPolicyModel,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0099_quality_governance.py"

ASSET_ID = "81000000-0000-0000-0000-000000000001"
CONTRACT_ID = "82000000-0000-0000-0000-000000000001"
CHECK_ID = "83000000-0000-0000-0000-000000000001"
POLICY_ID = "84000000-0000-0000-0000-000000000001"
RESULT_ID = "85000000-0000-0000-0000-000000000001"
RUN_ID = "86000000-0000-0000-0000-000000000001"
SOURCE_SELECTION_POLICY_ID = "86000000-0000-0000-0000-000000000002"
MATERIALIZATION_ID = "87000000-0000-0000-0000-000000000001"
ISSUE_ID = "88000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 7, 29, 12, tzinfo=UTC)
HASH = "sha256:" + "a" * 64

SCHEMA_FIELDS: list[dict[str, object]] = [
    {
        "name": "instrument_id",
        "type": "uuid",
        "unit": None,
        "nullable": False,
        "description": "永久证券标识。",
    },
    {
        "name": "effective_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "事实生效时间。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "事实已知时间。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "平台入库时间。",
    },
]


def data_asset() -> DataAsset:
    return DataAsset(
        id=ASSET_ID,
        asset_key=AssetKey("cn_a_daily_bars"),
        name="中国 A 股日行情",
        description="来源无关的规范行情。",
        domain="market_data",
        owner="team:quant-data",
        asset_kind=AssetKind.TIMESERIES,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=NOW,
    )


def data_contract(
    *,
    default_policy_id: str | None = POLICY_ID,
) -> DataContract:
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=DefinitionStatus.ACTIVE,
        schema_definition={"fields": SCHEMA_FIELDS},
        primary_key=("instrument_id", "effective_at"),
        entity_keys=("instrument_id",),
        grain={"description": "每个证券每个业务时点一行"},
        partition_spec={"fields": ["effective_at"]},
        sort_spec={"fields": ["instrument_id", "effective_at"]},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={"mode": "not_applicable"},
        normalization_semantics={},
        contract_constraints={},
        freshness_policy={},
        retention_policy={},
        storage_policy={"format": "parquet"},
        preview_policy={},
        access_policy={"purposes": ["research", "trading"]},
        default_quality_policy_version_id=default_policy_id,
        compatibility=None,
        created_by="system:catalog",
        published_at=NOW,
        created_at=NOW,
    )


def check_definition(
    *,
    status: DefinitionStatus = DefinitionStatus.ACTIVE,
) -> AssetCheckDefinition:
    return AssetCheckDefinition(
        id=CHECK_ID,
        code=AssetCheckCode("primary_key_unique"),
        version=1,
        status=status,
        target_kind=AssetCheckTargetKind.ASSET,
        target_ref={"data_asset_id": ASSET_ID},
        quality_dimension=QualityDimension.UNIQUENESS,
        evaluator_ref=AssetCheckEvaluatorRef("primary_key_unique"),
        parameters={"max_duplicate_count": 0},
        default_severity=QualitySeverity.ERROR,
        execution_phase=AssetCheckExecutionPhase.PRE_RELEASE,
        evidence_schema={"type": "object", "required": ["duplicate_count"]},
        created_by="system:catalog",
        created_at=NOW,
        activated_at=NOW if status is DefinitionStatus.ACTIVE else None,
    )


def research_gate() -> QualityGate:
    return QualityGate(
        max_warning_count=5,
        max_warning_ratio=0.01,
        max_error_count=0,
        max_error_ratio=0,
        required_dimensions=(QualityDimension.UNIQUENESS,),
        block_on_critical=True,
    )


def production_gate() -> QualityGate:
    return QualityGate(
        max_warning_count=0,
        max_warning_ratio=0,
        max_error_count=0,
        max_error_ratio=0,
        required_dimensions=(QualityDimension.UNIQUENESS,),
        block_on_critical=True,
    )


def quality_policy(
    *,
    status: DefinitionStatus = DefinitionStatus.ACTIVE,
) -> QualityPolicyVersion:
    return QualityPolicyVersion(
        id=POLICY_ID,
        data_contract_id=CONTRACT_ID,
        version=1,
        status=status,
        check_specs=(
            QualityPolicyCheckSpec(
                sequence=1,
                asset_check_definition_id=CHECK_ID,
                asset_check_code=AssetCheckCode("primary_key_unique"),
                asset_check_version=1,
                required=True,
            ),
        ),
        research_gate=research_gate(),
        production_gate=production_gate(),
        waiver_policy=QualityWaiverPolicy(
            enabled=True,
            allowed_approver_roles=("role:data-quality-approver",),
            allowed_purposes=(Purpose.RESEARCH,),
            max_duration_seconds=172_800,
            approval_required=True,
            distinct_approver_required=True,
        ),
        created_by="system:catalog",
        created_at=NOW,
        activated_at=NOW if status is DefinitionStatus.ACTIVE else None,
    )


def failed_result() -> AssetCheckResult:
    return AssetCheckResult(
        id=RESULT_ID,
        asset_check_definition_id=CHECK_ID,
        quality_policy_version_id=POLICY_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        run_id=RUN_ID,
        asset_materialization_id=MATERIALIZATION_ID,
        partition_key=PartitionKey({"trade_date": "2026-07-29"}),
        status=AssetCheckResultStatus.FAILED,
        severity=QualitySeverity.ERROR,
        metrics={"row_count": 100, "duplicate_count": 2},
        findings=(
            QualityFinding(
                code="duplicate_primary_key",
                severity=QualitySeverity.ERROR,
                message="发现重复业务主键。",
                location={"partition": "trade_date=2026-07-29"},
                observed_value=2,
                expected_value=0,
            ),
        ),
        evidence_refs=(
            QualityEvidenceRef(
                kind=QualityEvidenceKind.CANONICAL_PARTITION,
                reference="canonical_partition:87000000-0000-0000-0000-000000000001",
                content_hash=None,
                metadata={"row_count": 100},
            ),
        ),
        result_message="主键唯一性检查未通过。",
        started_at=NOW,
        completed_at=NOW + timedelta(seconds=1),
    )


def open_issue() -> QualityIssue:
    return QualityIssue(
        id=ISSUE_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        result_ids=(RESULT_ID,),
        status=QualityIssueStatus.OPEN,
        title="日行情存在重复主键",
        description="生产发布前发现重复证券与交易日组合。",
        owner=None,
        resolution=None,
        approved_by=None,
        applicable_purposes=(),
        waiver_expires_at=None,
        created_by="user:reporter",
        created_at=NOW,
        updated_at=NOW,
        acknowledged_at=None,
        resolved_at=None,
        waived_at=None,
    )


def run_alembic(database_url: str, *arguments: str) -> subprocess.CompletedProcess[str]:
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


def test_check_definition_is_versioned_frozen_and_uses_controlled_evaluator() -> None:
    left = check_definition()
    right = check_definition()

    assert left.definition_hash == right.definition_hash
    assert left.target_ref == {"data_asset_id": ASSET_ID}
    with pytest.raises(TypeError):
        left.target_ref["data_asset_id"] = "changed"  # type: ignore[index]
    with pytest.raises(ValueError, match="snake_case"):
        AssetCheckEvaluatorRef("package.module:evaluate")
    with pytest.raises(FrozenInstanceError):
        left.parameters = {}  # type: ignore[misc]


def test_quality_policy_orders_actual_check_versions_and_production_is_stricter() -> None:
    policy = quality_policy()

    assert policy.check_specs[0].asset_check_definition_id == CHECK_ID
    assert policy.production_gate.max_warning_count == 0
    assert policy.definition_hash == quality_policy().definition_hash

    with pytest.raises(ValueError, match="更宽松"):
        QualityPolicyVersion(
            id=POLICY_ID,
            data_contract_id=CONTRACT_ID,
            version=1,
            status=DefinitionStatus.DRAFT,
            check_specs=policy.check_specs,
            research_gate=production_gate(),
            production_gate=research_gate(),
            waiver_policy=policy.waiver_policy,
            created_by="system:catalog",
            created_at=NOW,
            activated_at=None,
        )


def test_quality_references_require_real_contract_policy_and_required_dimension() -> None:
    asset = data_asset()
    contract = data_contract()
    definition = check_definition()
    policy = quality_policy()

    validate_asset_check_definition_target(
        definition,
        assets={asset.id: asset},
        materializations={},
        sources={},
        source_streams={},
        source_selection_policies={},
    )
    validate_quality_policy_references(
        policy,
        contract=contract,
        definitions={definition.id: definition},
    )
    validate_asset_check_result_references(
        failed_result(),
        asset=asset,
        contract=contract,
        definition=definition,
        policy=policy,
    )

    with pytest.raises(ValueError, match="默认政策"):
        validate_quality_policy_references(
            policy,
            contract=data_contract(default_policy_id=None),
            definitions={definition.id: definition},
        )


def test_asset_check_result_is_immutable_and_status_evidence_is_consistent() -> None:
    result = failed_result()

    assert result.result_hash is not None
    assert result.findings[0].observed_value == 2
    with pytest.raises(FrozenInstanceError):
        result.status = AssetCheckResultStatus.PASSED  # type: ignore[misc]
    with pytest.raises(ValueError, match="passed"):
        AssetCheckResult(
            id=RESULT_ID,
            asset_check_definition_id=CHECK_ID,
            quality_policy_version_id=POLICY_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            run_id=RUN_ID,
            asset_materialization_id=MATERIALIZATION_ID,
            partition_key=None,
            status=AssetCheckResultStatus.PASSED,
            severity=QualitySeverity.INFO,
            metrics={},
            findings=result.findings,
            evidence_refs=(),
            result_message=None,
            started_at=NOW,
            completed_at=NOW,
        )


def test_quality_issue_waive_preserves_result_and_requires_scoped_approval() -> None:
    result = failed_result()
    issue = open_issue()
    waived = issue.waive(
        owner="user:operator",
        resolution="仅用于两日内的研究验证，不进入生产发布。",
        approved_by="user:approver",
        applicable_purposes=(Purpose.RESEARCH,),
        waiver_expires_at=NOW + timedelta(days=1),
        occurred_at=NOW + timedelta(minutes=10),
    )

    validate_quality_issue_results(waived, results={result.id: result})
    validate_quality_issue_waiver(
        waived,
        policy=quality_policy(),
        approver_roles=("role:data-quality-approver",),
    )
    assert result.status is AssetCheckResultStatus.FAILED
    assert waived.status is QualityIssueStatus.WAIVED
    assert waived.reopen(occurred_at=NOW + timedelta(days=1)).status is QualityIssueStatus.OPEN

    self_approved = issue.waive(
        owner="user:operator",
        resolution="错误的自批准。",
        approved_by="user:reporter",
        applicable_purposes=(Purpose.RESEARCH,),
        waiver_expires_at=NOW + timedelta(days=1),
        occurred_at=NOW + timedelta(minutes=10),
    )
    with pytest.raises(ValueError, match="职责分离"):
        validate_quality_issue_waiver(
            self_approved,
            policy=quality_policy(),
            approver_roles=("role:data-quality-approver",),
        )


def test_quality_repository_protocols_expose_revision_fact_and_disposition_boundaries() -> None:
    assert {
        "add_revision",
        "get_active",
        "get_revision",
        "list_revisions",
        "transition_status",
        "update_draft",
    } <= {name for name, _ in inspect.getmembers(AssetCheckDefinitionRepository)}
    assert {
        "add_revision",
        "get_active",
        "get_revision",
        "list_revisions",
        "transition_status",
        "update_draft",
    } <= {name for name, _ in inspect.getmembers(QualityPolicyVersionRepository)}
    assert {"append", "get", "list_for_materialization", "list_for_run"} <= {
        name for name, _ in inspect.getmembers(AssetCheckResultRepository)
    }
    assert {"add", "get", "list_by_status", "update"} <= {
        name for name, _ in inspect.getmembers(QualityIssueRepository)
    }


def test_quality_orm_metadata_has_normalized_links_and_no_legacy_foreign_keys() -> None:
    tables = DataPlatformBase.metadata.tables
    expected = {
        "asset_check_definitions",
        "quality_policy_versions",
        "quality_policy_check_specs",
        "asset_check_results",
        "quality_issues",
        "quality_issue_result_links",
    }
    assert {
        AssetCheckDefinitionModel.__tablename__,
        QualityPolicyVersionModel.__tablename__,
        QualityPolicyCheckSpecModel.__tablename__,
        AssetCheckResultModel.__tablename__,
        QualityIssueModel.__tablename__,
        QualityIssueResultLinkModel.__tablename__,
    } == expected
    assert all(f"data_platform.{table_name}" in tables for table_name in expected)

    quality_foreign_keys = {
        foreign_key.target_fullname
        for table_name in expected
        for foreign_key in tables[f"data_platform.{table_name}"].foreign_keys
    }
    assert not any(
        "data_products" in target or "datahub" in target for target in quality_foreign_keys
    )
    result_foreign_key_columns = {
        foreign_key.parent.name for foreign_key in AssetCheckResultModel.__table__.foreign_keys
    }
    assert "run_id" in result_foreign_key_columns
    assert "asset_materialization_id" in result_foreign_key_columns


def test_sqlite_migration_enforces_immutable_facts_policy_and_issue_links(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "quality-governance.sqlite"
    database_url = f"sqlite:///{database_path}"
    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        _insert_sqlite_quality_fixture(connection)

        with pytest.raises(sqlite3.IntegrityError, match="不可变事实"):
            connection.execute(
                "UPDATE asset_check_results SET severity = 'warning' WHERE id = ?",
                (RESULT_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="不可变事实"):
            connection.execute(
                "DELETE FROM asset_check_results WHERE id = ?",
                (RESULT_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="draft"):
            connection.execute(
                "UPDATE quality_policy_check_specs SET required = 0 "
                "WHERE quality_policy_version_id = ?",
                (POLICY_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO quality_policy_versions "
                "(id, data_contract_id, version, status, research_gate, "
                "production_gate, waiver_policy, definition_hash, created_by, "
                "created_at, activated_at) "
                "VALUES (?, ?, 2, 'active', ?, ?, ?, ?, ?, ?, ?)",
                (
                    "84000000-0000-0000-0000-000000000002",
                    CONTRACT_ID,
                    json.dumps({}),
                    json.dumps({}),
                    json.dumps({}),
                    HASH,
                    "system:catalog",
                    NOW.isoformat(),
                    NOW.isoformat(),
                ),
            )

        connection.execute(
            "UPDATE quality_issues SET status = 'resolved', owner = ?, resolution = ?, "
            "resolved_at = ?, updated_at = ? WHERE id = ?",
            (
                "user:operator",
                "已经通过新物化修复。",
                (NOW + timedelta(hours=1)).isoformat(),
                (NOW + timedelta(hours=1)).isoformat(),
                ISSUE_ID,
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可修改检查结果关联"):
            connection.execute(
                "DELETE FROM quality_issue_result_links WHERE quality_issue_id = ?",
                (ISSUE_ID,),
            )

    downgrade = run_alembic(database_url, "downgrade", "20260729_0098")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def _insert_sqlite_quality_fixture(connection: sqlite3.Connection) -> None:
    empty = json.dumps({})
    connection.execute(
        "INSERT INTO data_assets "
        "(id, asset_key, name, description, domain, owner, asset_kind, "
        "classification, visibility, status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ASSET_ID,
            "cn_a_daily_bars",
            "中国 A 股日行情",
            "来源无关的规范行情。",
            "market_data",
            "team:quant-data",
            "timeseries",
            "internal",
            "organization",
            "active",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO data_contracts "
        "(id, data_asset_id, version, status, schema_definition, schema_hash, "
        "primary_key, entity_keys, grain, partition_spec, sort_spec, "
        "effective_time_field, known_time_field, ingested_time_field, timezone, "
        "frequency, currency_semantics, normalization_semantics, "
        "contract_constraints, freshness_policy, retention_policy, storage_policy, "
        "preview_policy, access_policy, compatibility, definition_hash, created_by, "
        "published_at, created_at) "
        "VALUES (?, ?, 1, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
        "?, ?, ?, ?, NULL, ?, ?, ?, ?)",
        (
            CONTRACT_ID,
            ASSET_ID,
            json.dumps({"fields": SCHEMA_FIELDS}),
            HASH,
            json.dumps(["instrument_id", "effective_at"]),
            json.dumps(["instrument_id"]),
            empty,
            empty,
            empty,
            "effective_at",
            "known_at",
            "ingested_at",
            "UTC",
            "1d",
            empty,
            empty,
            empty,
            empty,
            empty,
            empty,
            empty,
            empty,
            HASH,
            "system:catalog",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO asset_check_definitions "
        "(id, code, version, status, target_kind, target_ref, quality_dimension, "
        "evaluator_ref, parameters, default_severity, execution_phase, "
        "evidence_schema, definition_hash, created_by, created_at, activated_at) "
        "VALUES (?, ?, 1, 'active', 'asset', ?, 'uniqueness', ?, ?, 'error', "
        "'pre_release', ?, ?, ?, ?, ?)",
        (
            CHECK_ID,
            "primary_key_unique",
            json.dumps({"data_asset_id": ASSET_ID}),
            "primary_key_unique",
            empty,
            empty,
            HASH,
            "system:catalog",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO materialization_definitions "
        "(id, data_contract_id, code, version, status, materialization_kind, "
        "transform_ref, transform_version, code_hash, parameter_schema, "
        "default_parameters, output_schema_hash, resource_policy, "
        "partition_planner_ref, asset_check_codes, deterministic, definition_hash, "
        "created_by, created_at, activated_at) "
        "VALUES (?, ?, ?, 1, 'active', 'ingestion', ?, 1, ?, ?, ?, ?, ?, ?, ?, 1, "
        "?, ?, ?, ?)",
        (
            MATERIALIZATION_ID,
            CONTRACT_ID,
            "quality_test_materialization",
            "quality_test_transform",
            HASH,
            json.dumps(
                {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                }
            ),
            empty,
            HASH,
            json.dumps(
                {
                    "memory_mb": 128,
                    "timeout_seconds": 60,
                    "max_rows": 1000,
                    "max_output_bytes": 1048576,
                }
            ),
            "daily_partition",
            json.dumps(["primary_key_unique"]),
            HASH,
            "system:catalog",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    gate = json.dumps(
        {
            "max_warning_count": 0,
            "max_warning_ratio": 0,
            "max_error_count": 0,
            "max_error_ratio": 0,
            "required_dimensions": ["uniqueness"],
            "block_on_critical": True,
        }
    )
    waiver = json.dumps(
        {
            "enabled": True,
            "allowed_approver_roles": ["role:data-quality-approver"],
            "allowed_purposes": ["research"],
            "max_duration_seconds": 172800,
            "approval_required": True,
            "distinct_approver_required": True,
        }
    )
    connection.execute(
        "INSERT INTO quality_policy_versions "
        "(id, data_contract_id, version, status, research_gate, production_gate, "
        "waiver_policy, definition_hash, created_by, created_at) "
        "VALUES (?, ?, 1, 'draft', ?, ?, ?, ?, ?, ?)",
        (
            POLICY_ID,
            CONTRACT_ID,
            gate,
            gate,
            waiver,
            HASH,
            "system:catalog",
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO quality_policy_check_specs "
        "(quality_policy_version_id, sequence, data_contract_id, "
        "asset_check_definition_id, asset_check_code, asset_check_version, required) "
        "VALUES (?, 1, ?, ?, ?, 1, 1)",
        (POLICY_ID, CONTRACT_ID, CHECK_ID, "primary_key_unique"),
    )
    connection.execute(
        "UPDATE quality_policy_versions SET status = 'validating' WHERE id = ?",
        (POLICY_ID,),
    )
    connection.execute(
        "UPDATE quality_policy_versions SET status = 'active', activated_at = ? WHERE id = ?",
        (NOW.isoformat(), POLICY_ID),
    )
    connection.execute(
        "INSERT INTO source_selection_policies "
        "(id, data_asset_id, data_contract_id, version, status, "
        "selection_granularity, fallback_policy, mixed_source_policy, "
        "quality_thresholds, quota_budget, manual_approval_rules, definition_hash, "
        "created_by, created_at, activated_at) "
        "VALUES (?, ?, ?, 1, 'active', 'run', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            SOURCE_SELECTION_POLICY_ID,
            ASSET_ID,
            CONTRACT_ID,
            empty,
            empty,
            empty,
            empty,
            empty,
            HASH,
            "system:catalog",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO data_runs "
        "(id, data_asset_id, data_contract_id, source_selection_policy_id, "
        "quality_policy_version_id, trigger_origin, selection_mode, run_target, "
        "scope, scope_hash, frozen_materializations, frozen_input_refs, "
        "idempotency_namespace, idempotency_key, request_hash, status, degraded, "
        "degradation_reasons, trigger_context, summary, requested_by, created_at, "
        "lock_version) "
        "VALUES (?, ?, ?, ?, ?, 'manual', 'incremental', 'end_to_end', ?, ?, ?, ?, "
        "?, ?, ?, 'queued', 0, ?, ?, ?, ?, ?, 1)",
        (
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            SOURCE_SELECTION_POLICY_ID,
            POLICY_ID,
            empty,
            HASH,
            json.dumps([{"id": MATERIALIZATION_ID}]),
            json.dumps([]),
            "quality-test",
            "quality-test-run",
            HASH,
            json.dumps([]),
            empty,
            empty,
            "system:test",
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO asset_materializations "
        "(id, run_id, data_asset_id, data_contract_id, quality_policy_version_id, "
        "materialization_definition_id, status, row_count, byte_count, file_count, "
        "final_check_summary, created_at, lock_version) "
        "VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, 0, 0, ?, ?, 1)",
        (
            MATERIALIZATION_ID,
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            POLICY_ID,
            MATERIALIZATION_ID,
            empty,
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO asset_check_results "
        "(id, asset_check_definition_id, quality_policy_version_id, data_asset_id, "
        "data_contract_id, run_id, asset_materialization_id, status, severity, metrics, "
        "findings, evidence_refs, started_at, completed_at, result_hash, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 'passed', 'info', ?, ?, ?, ?, ?, ?, ?)",
        (
            RESULT_ID,
            CHECK_ID,
            POLICY_ID,
            ASSET_ID,
            CONTRACT_ID,
            RUN_ID,
            MATERIALIZATION_ID,
            empty,
            json.dumps([]),
            json.dumps([]),
            NOW.isoformat(),
            NOW.isoformat(),
            HASH,
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO quality_issues "
        "(id, data_asset_id, data_contract_id, status, title, description, "
        "applicable_purposes, created_by, created_at, updated_at, lock_version) "
        "VALUES (?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, 1)",
        (
            ISSUE_ID,
            ASSET_ID,
            CONTRACT_ID,
            "日行情存在重复主键",
            "生产发布前发现重复证券与交易日组合。",
            json.dumps([]),
            "user:reporter",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        "INSERT INTO quality_issue_result_links "
        "(quality_issue_id, asset_check_result_id, data_asset_id, data_contract_id, "
        "linked_at, linked_by) VALUES (?, ?, ?, ?, ?, ?)",
        (
            ISSUE_ID,
            RESULT_ID,
            ASSET_ID,
            CONTRACT_ID,
            NOW.isoformat(),
            "user:reporter",
        ),
    )
    connection.commit()


def test_migration_declares_database_guards_and_runtime_fk_followup() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert 'revision: str = "20260729_0099"' in source
    assert 'down_revision: str | None = "20260729_0098"' in source
    assert "trg_asset_check_results_immutable" in source
    assert "trg_quality_policy_check_specs_protect" in source
    assert "trg_quality_issue_result_links_protect" in source
    assert "实际外键由 0100 添加" in source


def test_postgresql_quality_guards_reject_fact_and_published_revision_mutation() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证质量治理数据库保护。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                _insert_postgresql_quality_fixture(connection)

                result_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="不可变事实"):
                        connection.execute(
                            AssetCheckResultModel.__table__.update()
                            .where(AssetCheckResultModel.id == RESULT_ID)
                            .values(severity="warning")
                        )
                finally:
                    if result_savepoint.is_active:
                        result_savepoint.rollback()

                spec_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="只有 draft"):
                        connection.execute(
                            QualityPolicyCheckSpecModel.__table__.update()
                            .where(
                                QualityPolicyCheckSpecModel.quality_policy_version_id == POLICY_ID
                            )
                            .values(required=False)
                        )
                finally:
                    if spec_savepoint.is_active:
                        spec_savepoint.rollback()

                policy_savepoint = connection.begin_nested()
                try:
                    with pytest.raises(sa.exc.DBAPIError, match="revision 已冻结"):
                        connection.execute(
                            QualityPolicyVersionModel.__table__.update()
                            .where(QualityPolicyVersionModel.id == POLICY_ID)
                            .values(research_gate={"changed": True})
                        )
                finally:
                    if policy_savepoint.is_active:
                        policy_savepoint.rollback()
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _insert_postgresql_quality_fixture(connection: sa.Connection) -> None:
    connection.execute(
        DataAssetModel.__table__.insert().values(
            id=ASSET_ID,
            asset_key="postgres_quality_guard_asset",
            name="PostgreSQL quality guard asset",
            description="验证质量治理 trigger。",
            domain="test",
            owner="system:test",
            asset_kind="timeseries",
            classification="internal",
            visibility="private",
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    connection.execute(
        DataContractModel.__table__.insert().values(
            id=CONTRACT_ID,
            data_asset_id=ASSET_ID,
            version=1,
            status="active",
            schema_definition={"fields": SCHEMA_FIELDS},
            schema_hash=HASH,
            primary_key=["instrument_id", "effective_at"],
            entity_keys=["instrument_id"],
            grain={"description": "probe"},
            partition_spec={"fields": ["effective_at"]},
            sort_spec={"fields": ["instrument_id"]},
            effective_time_field="effective_at",
            known_time_field="known_at",
            ingested_time_field="ingested_at",
            timezone="UTC",
            frequency="1d",
            currency_semantics={},
            normalization_semantics={},
            contract_constraints={},
            freshness_policy={},
            retention_policy={},
            storage_policy={"format": "parquet"},
            preview_policy={},
            access_policy={"purposes": ["test"]},
            compatibility=None,
            definition_hash=HASH,
            created_by="system:test",
            published_at=NOW,
            created_at=NOW,
        )
    )
    connection.execute(
        AssetCheckDefinitionModel.__table__.insert().values(
            id=CHECK_ID,
            code="primary_key_unique",
            version=1,
            status="active",
            target_kind="asset",
            target_ref={"data_asset_id": ASSET_ID},
            quality_dimension="uniqueness",
            evaluator_ref="primary_key_unique",
            parameters={},
            default_severity="error",
            execution_phase="pre_release",
            evidence_schema={},
            definition_hash=HASH,
            created_by="system:test",
            created_at=NOW,
            activated_at=NOW,
        )
    )
    gate = {
        "max_warning_count": 0,
        "max_warning_ratio": 0,
        "max_error_count": 0,
        "max_error_ratio": 0,
        "required_dimensions": ["uniqueness"],
        "block_on_critical": True,
    }
    waiver = {
        "enabled": True,
        "allowed_approver_roles": ["role:data-quality-approver"],
        "allowed_purposes": ["research"],
        "max_duration_seconds": 172800,
        "approval_required": True,
        "distinct_approver_required": True,
    }
    connection.execute(
        QualityPolicyVersionModel.__table__.insert().values(
            id=POLICY_ID,
            data_contract_id=CONTRACT_ID,
            version=1,
            status="draft",
            research_gate=gate,
            production_gate=gate,
            waiver_policy=waiver,
            definition_hash=HASH,
            created_by="system:test",
            created_at=NOW,
        )
    )
    connection.execute(
        QualityPolicyCheckSpecModel.__table__.insert().values(
            quality_policy_version_id=POLICY_ID,
            sequence=1,
            data_contract_id=CONTRACT_ID,
            asset_check_definition_id=CHECK_ID,
            asset_check_code="primary_key_unique",
            asset_check_version=1,
            required=True,
        )
    )
    connection.execute(
        QualityPolicyVersionModel.__table__.update()
        .where(QualityPolicyVersionModel.id == POLICY_ID)
        .values(status="validating")
    )
    connection.execute(
        QualityPolicyVersionModel.__table__.update()
        .where(QualityPolicyVersionModel.id == POLICY_ID)
        .values(status="active", activated_at=NOW)
    )
    connection.execute(
        SourceSelectionPolicyModel.__table__.insert().values(
            id=SOURCE_SELECTION_POLICY_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            version=1,
            status="active",
            selection_granularity="run",
            fallback_policy={},
            mixed_source_policy={},
            quality_thresholds={},
            quota_budget={},
            manual_approval_rules={},
            definition_hash=HASH,
            created_by="system:test",
            created_at=NOW,
            activated_at=NOW,
        )
    )
    connection.execute(
        DataRunModel.__table__.insert().values(
            id=RUN_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            source_selection_policy_id=SOURCE_SELECTION_POLICY_ID,
            quality_policy_version_id=POLICY_ID,
            trigger_origin="manual",
            selection_mode="incremental",
            run_target="end_to_end",
            scope={},
            scope_hash=HASH,
            frozen_materializations=[{"id": MATERIALIZATION_ID}],
            frozen_input_refs=[],
            idempotency_namespace="quality-test",
            idempotency_key="quality-test-run",
            request_hash=HASH,
            status="queued",
            degraded=False,
            degradation_reasons=[],
            trigger_context={},
            summary={},
            requested_by="system:test",
            created_at=NOW,
            lock_version=1,
        )
    )
    connection.execute(
        MaterializationDefinitionModel.__table__.insert().values(
            id=MATERIALIZATION_ID,
            data_contract_id=CONTRACT_ID,
            code="postgres_quality_guard_materialization",
            version=1,
            status="active",
            materialization_kind="ingestion",
            transform_ref="postgres_quality_guard_transform",
            transform_version=1,
            code_hash=HASH,
            parameter_schema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
            default_parameters={},
            output_schema_hash=HASH,
            resource_policy={
                "memory_mb": 128,
                "timeout_seconds": 60,
                "max_rows": 1000,
                "max_output_bytes": 1_048_576,
            },
            partition_planner_ref="daily_partition",
            asset_check_codes=["primary_key_unique"],
            deterministic=True,
            definition_hash=HASH,
            created_by="system:test",
            created_at=NOW,
            activated_at=NOW,
        )
    )
    connection.execute(
        AssetMaterializationModel.__table__.insert().values(
            id=MATERIALIZATION_ID,
            run_id=RUN_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            quality_policy_version_id=POLICY_ID,
            materialization_definition_id=MATERIALIZATION_ID,
            status="pending",
            row_count=0,
            byte_count=0,
            file_count=0,
            final_check_summary={},
            created_at=NOW,
            lock_version=1,
        )
    )
    connection.execute(
        AssetCheckResultModel.__table__.insert().values(
            id=RESULT_ID,
            asset_check_definition_id=CHECK_ID,
            quality_policy_version_id=POLICY_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            run_id=RUN_ID,
            asset_materialization_id=MATERIALIZATION_ID,
            status="passed",
            severity="info",
            metrics={},
            findings=[],
            evidence_refs=[],
            started_at=NOW,
            completed_at=NOW,
            result_hash=HASH,
            created_at=NOW,
        )
    )
    connection.execute(
        QualityIssueModel.__table__.insert().values(
            id=ISSUE_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            status="open",
            title="质量问题",
            description="数据库保护验证。",
            applicable_purposes=[],
            created_by="system:test",
            created_at=NOW,
            updated_at=NOW,
            lock_version=1,
        )
    )
    connection.execute(
        QualityIssueResultLinkModel.__table__.insert().values(
            quality_issue_id=ISSUE_ID,
            asset_check_result_id=RESULT_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            linked_at=NOW,
            linked_by="system:test",
        )
    )
