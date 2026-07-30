from __future__ import annotations

import inspect
import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa

from app.application.data import LineageEventRepository, QueryReceiptRepository
from app.domain.data import (
    AssetRelease,
    ContentHash,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DefinitionCode,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    LineageDatasetKind,
    LineageDatasetRef,
    LineageEvent,
    LineageEventType,
    PartitionKey,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
    lineage_job_name,
    validate_lineage_event_references,
    validate_query_receipt_references,
)
from app.infrastructure.data import (
    DataPlatformBase,
    LineageEventModel,
    QueryReceiptModel,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0103_lineage_query_receipts.py"
NOW = datetime(2026, 7, 29, 18, tzinfo=UTC)
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)
HASH_C = ContentHash("sha256:" + "c" * 64)
ASSET_ID = "c1000000-0000-0000-0000-000000000001"
CONTRACT_ID = "c2000000-0000-0000-0000-000000000001"
DEFINITION_ID = "c3000000-0000-0000-0000-000000000001"
RUN_ID = "c4000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "c5000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "c6000000-0000-0000-0000-000000000001"
SOURCE_ID = "c6100000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "c7000000-0000-0000-0000-000000000001"
CANONICAL_ID = "c8000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "c9000000-0000-0000-0000-000000000001"
RELEASE_ID = "ca000000-0000-0000-0000-000000000001"
LINEAGE_ID = "cb000000-0000-0000-0000-000000000001"
RECEIPT_ID = "cc000000-0000-0000-0000-000000000001"


def scope() -> DataScope:
    return DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
        entity_ids=("instrument:000001.SZ",),
    )


def data_run() -> DataRun:
    return DataRun(
        id=RUN_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        source_selection_policy_id=SOURCE_POLICY_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        automation_policy_id=None,
        automation_policy_revision=None,
        firing_key=None,
        trigger_origin=TriggerOrigin.MANUAL,
        selection_mode=SelectionMode.INCREMENTAL,
        run_target=RunTarget.END_TO_END,
        scope=scope(),
        frozen_materializations=(
            FrozenMaterializationDefinition(
                id=DEFINITION_ID,
                code=DefinitionCode("cn_daily_bars"),
                version=3,
                definition_hash=HASH_B,
            ),
        ),
        frozen_source_bindings=(
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=DEFINITION_ID,
                source_id=SOURCE_ID,
                source_lock_version=2,
                source_stream_id=None,
                source_stream_lock_version=None,
            ),
        ),
        frozen_input_refs=(),
        idempotency_namespace="asset:cn_daily_bars",
        idempotency_key="manual:2026-07-29",
        request_hash=HASH_A,
        parent_run_id=None,
        status=RunStatus.PUBLISHING,
        degraded=False,
        degradation_reasons=(),
        trigger_context={},
        summary={},
        error_code=None,
        error_message=None,
        requested_by="user:operator",
        created_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        finished_at=None,
        lock_version=5,
    )


def dataset_snapshot() -> DatasetSnapshot:
    return DatasetSnapshot(
        id=SNAPSHOT_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=2,
        data_contract_hash=HASH_A,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=3,
        materialization_definition_hash=HASH_B,
        asset_materialization_id=MATERIALIZATION_ID,
        created_by_run_id=RUN_ID,
        source_selection_policy_id=SOURCE_POLICY_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        automation_policy_id=None,
        automation_policy_revision=None,
        canonical_partition_ids=(CANONICAL_ID,),
        coverage=scope(),
        effective_time_range=scope().time_range,
        known_time_range=scope().time_range,
        ingested_time_range=scope().time_range,
        row_count=100,
        byte_count=1024,
        file_count=1,
        schema_hash=HASH_C,
        input_snapshot_refs=(),
        source_provenance=({"source_id": "source:primary"},),
        watermark_before={"trade_date": "2026-07-28"},
        watermark_after={"trade_date": "2026-07-29"},
        quality_summary={"status": "passed"},
        degraded=False,
        degradation_reasons=(),
        fallback_details={},
        as_of=NOW + timedelta(seconds=2),
        creation_reason="materialization_committed",
        manifest_uri="s3://wealth-quant-snapshots/c9/manifest.json",
        created_at=NOW + timedelta(seconds=3),
    )


def asset_release(snapshot: DatasetSnapshot) -> AssetRelease:
    return AssetRelease(
        id=RELEASE_ID,
        data_asset_id=ASSET_ID,
        snapshot_id=snapshot.id,
        channel=ReleaseChannel.RESEARCH,
        generation=1,
        previous_release_id=None,
        previous_generation=None,
        publication_reason="quality_gate_passed",
        fitness_evidence={"decision": "allow", "purpose": "research"},
        requested_by="user:operator",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        published_at=NOW + timedelta(seconds=4),
    )


def snapshot_dataset_ref() -> LineageDatasetRef:
    return LineageDatasetRef(
        namespace="wealth-quant/data-platform",
        name=f"dataset_snapshot/{SNAPSHOT_ID}",
        kind=LineageDatasetKind.DATASET_SNAPSHOT,
        internal_id=SNAPSHOT_ID,
        data_asset_id=ASSET_ID,
        facets={
            "schema": {"schema_hash": str(HASH_C)},
            "version": {"manifest_hash": str(HASH_A)},
            "quality": {"status": "passed"},
        },
    )


def lineage_event(**overrides: object) -> LineageEvent:
    values: dict[str, object] = {
        "id": LINEAGE_ID,
        "event_type": LineageEventType.COMPLETE,
        "event_time": NOW + timedelta(seconds=5),
        "producer": "urn:wealth-quant:data-platform",
        "schema_url": "https://openlineage.io/spec/2-0-2/OpenLineage.json",
        "job_namespace": "wealth-quant/data-platform",
        "job_name": lineage_job_name(ASSET_ID, DEFINITION_ID),
        "run_id": RUN_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "materialization_definition_id": DEFINITION_ID,
        "inputs": (),
        "outputs": (snapshot_dataset_ref(),),
        "job_facets": {"jobType": {"processingType": "BATCH"}},
        "run_facets": {"scope": {"scope_hash": str(HASH_A)}},
        "created_at": NOW + timedelta(seconds=6),
    }
    values.update(overrides)
    return LineageEvent(**values)  # type: ignore[arg-type]


def query_receipt(**overrides: object) -> QueryReceipt:
    snapshot = dataset_snapshot()
    release = asset_release(snapshot)
    assert snapshot.manifest_hash is not None
    assert release.release_hash is not None
    values: dict[str, object] = {
        "id": RECEIPT_ID,
        "consumer_type": "research_run",
        "consumer_id": "research:run-20260729",
        "purpose": Purpose.RESEARCH,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "data_contract_version": 2,
        "snapshot_id": SNAPSHOT_ID,
        "release_id": RELEASE_ID,
        "release_channel": ReleaseChannel.RESEARCH,
        "release_generation": 1,
        "release_hash": release.release_hash,
        "scope": scope(),
        "decision_time": NOW + timedelta(seconds=5),
        "semantics": {
            "normalization": "raw",
            "point_in_time": "known_at_lte_decision_time",
        },
        "selected_fields": ("instrument_id", "trade_date", "close"),
        "manifest_hash": snapshot.manifest_hash,
        "result_row_count": 100,
        "result_truncated": False,
        "result_hash": HASH_C,
        "quality_findings": (),
        "degraded": False,
        "fallback_details": {},
        "created_at": NOW + timedelta(seconds=6),
    }
    values.update(overrides)
    return QueryReceipt(**values)  # type: ignore[arg-type]


def test_lineage_dataset_and_event_are_serializable_and_tamper_evident() -> None:
    event = lineage_event()

    assert event.event_hash == lineage_event().event_hash
    assert event.outputs[0].kind is LineageDatasetKind.DATASET_SNAPSHOT
    with pytest.raises(ValueError, match="event_hash"):
        lineage_event(event_hash=HASH_A)
    with pytest.raises(ValueError, match="output"):
        lineage_event(outputs=())
    with pytest.raises(ValueError, match="稳定派生"):
        lineage_event(job_name="wealth-quant/data-platform/manual-name")
    with pytest.raises(ValueError, match="敏感字段"):
        lineage_event(run_facets={"authorization": "Bearer secret"})


def test_lineage_reference_validation_uses_frozen_run_context() -> None:
    event = lineage_event()
    validate_lineage_event_references(event, run=data_run())

    with pytest.raises(ValueError, match="冻结"):
        validate_lineage_event_references(
            replace(
                event,
                data_contract_id="c2000000-0000-0000-0000-000000000002",
                event_hash=None,
            ),
            run=data_run(),
        )


def test_query_receipt_freezes_query_and_result_without_result_body() -> None:
    receipt = query_receipt()

    assert receipt.query_hash == query_receipt().query_hash
    assert receipt.receipt_hash == query_receipt().receipt_hash
    assert not {
        "sql",
        "result",
        "result_body",
        "result_payload",
        "raw_result",
    } & set(QueryReceipt.__dataclass_fields__)
    with pytest.raises(ValueError, match="query_hash"):
        query_receipt(query_hash=HASH_A)
    with pytest.raises(ValueError, match="敏感字段"):
        query_receipt(semantics={"api_token": "secret"})
    with pytest.raises(ValueError, match="fallback"):
        query_receipt(degraded=True, fallback_details={})


def test_query_receipt_reference_validation_closes_snapshot_and_release() -> None:
    snapshot = dataset_snapshot()
    release = asset_release(snapshot)
    receipt = query_receipt()
    validate_query_receipt_references(
        receipt,
        snapshot=snapshot,
        release=release,
    )

    with pytest.raises(ValueError, match="AssetRelease"):
        validate_query_receipt_references(
            replace(
                receipt,
                release_generation=2,
                query_hash=None,
                receipt_hash=None,
            ),
            snapshot=snapshot,
            release=release,
        )


def test_repository_ports_are_append_only_and_query_by_authoritative_identity() -> None:
    assert {"append", "get", "list_for_run", "list_for_dataset"} <= {
        name for name, _ in inspect.getmembers(LineageEventRepository)
    }
    assert {"append", "get", "list_for_consumer", "list_for_snapshot"} <= {
        name for name, _ in inspect.getmembers(QueryReceiptRepository)
    }


def test_models_use_isolated_metadata_and_do_not_store_result_body() -> None:
    assert {
        LineageEventModel: "lineage_events",
        QueryReceiptModel: "data_query_receipts",
    } == {
        model: model.__tablename__
        for model in (LineageEventModel, QueryReceiptModel)
    }
    assert all(
        model.metadata is DataPlatformBase.metadata
        for model in (LineageEventModel, QueryReceiptModel)
    )
    receipt_table = cast(sa.Table, QueryReceiptModel.__table__)
    assert not {
        "sql",
        "result",
        "result_body",
        "result_payload",
        "raw_result",
    } & set(receipt_table.columns.keys())
    release_fk = next(
        constraint
        for constraint in receipt_table.constraints
        if isinstance(constraint, sa.ForeignKeyConstraint)
        and constraint.name == "fk_data_query_receipts_release_context"
    )
    assert tuple(release_fk.columns.keys()) == (
        "release_id",
        "data_asset_id",
        "release_channel",
        "release_generation",
        "snapshot_id",
    )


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


def _insert_sqlite_access_fixture(connection: sqlite3.Connection) -> None:
    empty = json.dumps({})
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute(
        """
        INSERT INTO data_runs (
            id, data_asset_id, data_contract_id, source_selection_policy_id,
            quality_policy_version_id, trigger_origin, selection_mode, run_target,
            scope, scope_hash, frozen_materializations, frozen_input_refs,
            idempotency_namespace, idempotency_key, request_hash, status, degraded,
            degradation_reasons, trigger_context, summary, requested_by, created_at,
            started_at, lock_version
        ) VALUES (
            ?, ?, ?, ?, ?, 'manual', 'incremental', 'end_to_end', ?, ?, ?, '[]',
            'lineage-test', 'lineage-test-run', ?, 'publishing', 0, '[]', ?, ?,
            'system:test', ?, ?, 1
        )
        """,
        (
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            SOURCE_POLICY_ID,
            QUALITY_POLICY_ID,
            empty,
            str(HASH_A),
            json.dumps([{"id": DEFINITION_ID}]),
            str(HASH_B),
            empty,
            empty,
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    connection.execute("DROP TRIGGER trg_dataset_snapshots_validate")
    connection.execute(
        """
        INSERT INTO dataset_snapshots (
            id, data_asset_id, data_contract_id, data_contract_version,
            data_contract_hash, materialization_definition_id, materialization_code,
            materialization_version, materialization_definition_hash,
            asset_materialization_id, created_by_run_id,
            source_selection_policy_id, quality_policy_version_id,
            canonical_partition_ids, coverage, effective_start, effective_end,
            known_start, known_end, ingested_start, ingested_end, row_count,
            byte_count, file_count, schema_hash, input_snapshot_refs,
            source_provenance, watermark_before, watermark_after, quality_summary,
            degraded, degradation_reasons, fallback_details, as_of,
            creation_reason, manifest_uri, manifest_hash, created_at
        ) VALUES (
            ?, ?, ?, 2, ?, ?, 'cn_daily_bars', 3, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, 100, 1024, 1, ?, '[]', ?, ?, ?, ?, 0, '[]', '{}', ?, ?,
            ?, ?, ?
        )
        """,
        (
            SNAPSHOT_ID,
            ASSET_ID,
            CONTRACT_ID,
            str(HASH_A),
            DEFINITION_ID,
            str(HASH_B),
            MATERIALIZATION_ID,
            RUN_ID,
            SOURCE_POLICY_ID,
            QUALITY_POLICY_ID,
            json.dumps([CANONICAL_ID]),
            empty,
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            str(HASH_C),
            json.dumps([{"source_id": "source"}]),
            empty,
            empty,
            json.dumps({"status": "passed"}),
            NOW.isoformat(),
            "materialization_committed",
            "s3://wealth-quant-snapshots/c9/manifest.json",
            str(HASH_A),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        """
        INSERT INTO asset_releases (
            id, data_asset_id, snapshot_id, channel, generation,
            publication_reason, fitness_evidence, requested_by, approved_by,
            published_by, published_at, release_hash
        ) VALUES (?, ?, ?, 'research', 1, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            RELEASE_ID,
            ASSET_ID,
            SNAPSHOT_ID,
            "quality_gate_passed",
            json.dumps({"decision": "allow"}),
            "user:operator",
            "role:data-quality-approver",
            "system:data-publisher",
            NOW.isoformat(),
            str(HASH_B),
        ),
    )
    dataset_ref = json.dumps(
        {
            "namespace": "wealth-quant/data-platform",
            "name": f"dataset_snapshot/{SNAPSHOT_ID}",
            "kind": "dataset_snapshot",
            "internal_id": SNAPSHOT_ID,
            "data_asset_id": ASSET_ID,
            "facets": {"quality": {"status": "passed"}},
        }
    )
    connection.execute(
        """
        INSERT INTO lineage_events (
            id, event_type, event_time, producer, schema_url, job_namespace,
            job_name, run_id, data_asset_id, data_contract_id,
            materialization_definition_id, inputs, outputs, job_facets,
            run_facets, event_hash, created_at
        ) VALUES (
            ?, 'COMPLETE', ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, '{}', '{}', ?, ?
        )
        """,
        (
            LINEAGE_ID,
            NOW.isoformat(),
            "urn:wealth-quant:data-platform",
            "https://openlineage.io/spec/2-0-2/OpenLineage.json",
            "wealth-quant/data-platform",
            lineage_job_name(ASSET_ID, DEFINITION_ID),
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            DEFINITION_ID,
            json.dumps([json.loads(dataset_ref)]),
            str(HASH_A),
            NOW.isoformat(),
        ),
    )
    connection.execute(
        """
        INSERT INTO data_query_receipts (
            id, consumer_type, consumer_id, purpose, data_asset_id,
            data_contract_id, data_contract_version, snapshot_id, release_id,
            release_channel, release_generation, release_hash, scope,
            scope_start, scope_end, scope_hash, decision_time, semantics,
            selected_fields, query_hash, manifest_hash, result_row_count,
            result_truncated, result_hash, quality_findings, degraded,
            fallback_details, receipt_hash, created_at
        ) VALUES (
            ?, 'research_run', 'research:run-20260729', 'research', ?, ?, 2, ?, ?,
            'research', 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 100, 0, ?, '[]', 0,
            '{}', ?, ?
        )
        """,
        (
            RECEIPT_ID,
            ASSET_ID,
            CONTRACT_ID,
            SNAPSHOT_ID,
            RELEASE_ID,
            str(HASH_B),
            empty,
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            str(HASH_A),
            NOW.isoformat(),
            json.dumps({"normalization": "raw"}),
            json.dumps(["instrument_id", "trade_date", "close"]),
            str(HASH_A),
            str(HASH_A),
            str(HASH_C),
            str(HASH_B),
            NOW.isoformat(),
        ),
    )
    connection.commit()


def test_sqlite_migration_round_trip_and_append_only_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "dm11d.sqlite"
    database_url = f"sqlite:///{database_path}"
    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        _insert_sqlite_access_fixture(connection)
        with pytest.raises(sqlite3.IntegrityError, match="不可变"):
            connection.execute(
                "UPDATE lineage_events SET event_type = 'FAIL' WHERE id = ?",
                (LINEAGE_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="不可变"):
            connection.execute(
                "DELETE FROM data_query_receipts WHERE id = ?",
                (RECEIPT_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="内部 Dataset"):
            connection.execute(
                """
                INSERT INTO lineage_events (
                    id, event_type, event_time, producer, schema_url, job_namespace,
                    job_name, run_id, data_asset_id, data_contract_id,
                    materialization_definition_id, inputs, outputs, job_facets,
                    run_facets, event_hash, created_at
                ) VALUES (
                    'cb000000-0000-0000-0000-000000000002', 'COMPLETE', ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, '[]', ?, '{}', '{}', ?, ?
                )
                """,
                (
                    NOW.isoformat(),
                    "urn:wealth-quant:data-platform",
                    "https://openlineage.io/spec/2-0-2/OpenLineage.json",
                    "wealth-quant/data-platform",
                    lineage_job_name(ASSET_ID, DEFINITION_ID),
                    RUN_ID,
                    ASSET_ID,
                    CONTRACT_ID,
                    DEFINITION_ID,
                    json.dumps(
                        [
                            {
                                "namespace": "wealth-quant/data-platform",
                                "name": "dataset_snapshot/missing",
                                "kind": "dataset_snapshot",
                                "internal_id": "c9000000-0000-0000-0000-000000000099",
                                "data_asset_id": ASSET_ID,
                                "facets": {},
                            }
                        ]
                    ),
                    str(HASH_C),
                    NOW.isoformat(),
                ),
            )
        with pytest.raises(sqlite3.IntegrityError, match="完整查询证据"):
            connection.execute(
                """
                INSERT INTO data_query_receipts (
                    id, consumer_type, consumer_id, purpose, data_asset_id,
                    data_contract_id, data_contract_version, snapshot_id, release_id,
                    release_channel, release_generation, release_hash, scope,
                    scope_start, scope_end, scope_hash, decision_time, semantics,
                    selected_fields, query_hash, manifest_hash, result_row_count,
                    result_truncated, result_hash, quality_findings, degraded,
                    fallback_details, receipt_hash, created_at
                ) SELECT
                    'cc000000-0000-0000-0000-000000000002', consumer_type,
                    consumer_id, purpose, data_asset_id, data_contract_id,
                    data_contract_version, snapshot_id, release_id, release_channel,
                    release_generation, ?, scope, scope_start, scope_end, scope_hash,
                    decision_time, semantics, selected_fields, ?, manifest_hash,
                    result_row_count, result_truncated, result_hash,
                    quality_findings, degraded, fallback_details, ?, created_at
                FROM data_query_receipts WHERE id = ?
                """,
                (str(HASH_C), str(HASH_C), str(HASH_C), RECEIPT_ID),
            )
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }

    assert revision == ("20260730_0111",)
    assert {"lineage_events", "data_query_receipts"} <= tables
    assert {
        "trg_lineage_events_immutable_update",
        "trg_lineage_events_validate",
        "trg_data_query_receipts_immutable_update",
        "trg_data_query_receipts_validate",
    } <= triggers

    downgrade = run_alembic(database_url, "downgrade", "20260729_0102")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def test_migration_declares_reference_and_append_only_guards() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "trg_lineage_events_immutable" in source
    assert "trg_lineage_events_validate" in source
    assert "trg_data_query_receipts_immutable" in source
    assert "trg_data_query_receipts_validate" in source
    assert "json_array_elements(run.frozen_materializations)" in source
