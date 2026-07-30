from __future__ import annotations

import inspect
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa

from app.application.data import (
    AssetReleaseHeadRepository,
    AssetReleaseRepository,
    DatasetSnapshotRepository,
)
from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    AssetReleaseHead,
    ContentHash,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DefinitionCode,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    PartitionKey,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    SnapshotInputRef,
    TimeRange,
    TriggerOrigin,
    validate_release_references,
    validate_snapshot_references,
)
from app.infrastructure.data import (
    AssetReleaseHeadModel,
    AssetReleaseModel,
    DataPlatformBase,
    DatasetSnapshotModel,
    ImmutableDatasetSnapshotError,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0102_snapshot_releases.py"
NOW = datetime(2026, 7, 29, 16, tzinfo=UTC)
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)
HASH_C = ContentHash("sha256:" + "c" * 64)
ASSET_ID = "b1000000-0000-0000-0000-000000000001"
CONTRACT_ID = "b2000000-0000-0000-0000-000000000001"
DEFINITION_ID = "b3000000-0000-0000-0000-000000000001"
RUN_ID = "b4000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "b5000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "b6000000-0000-0000-0000-000000000001"
SOURCE_ID = "b6100000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "b7000000-0000-0000-0000-000000000001"
CANONICAL_ID = "b8000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "b9000000-0000-0000-0000-000000000001"
RELEASE_1_ID = "ba000000-0000-0000-0000-000000000001"
RELEASE_2_ID = "ba000000-0000-0000-0000-000000000002"


def scope() -> DataScope:
    return DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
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


def committed_materialization(
    *,
    status: AssetMaterializationStatus = AssetMaterializationStatus.COMMITTED,
) -> AssetMaterialization:
    return AssetMaterialization(
        id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        materialization_definition_id=DEFINITION_ID,
        status=status,
        coverage=scope(),
        partition_manifest_uri="s3://wealth-quant-canonical/manifests/b7.json",
        partition_manifest_hash=HASH_A,
        row_count=100,
        byte_count=1024,
        file_count=1,
        schema_hash=HASH_C,
        input_hash=HASH_A,
        final_check_summary={"passed_checks": 3, "highest_severity": "info"},
        created_at=NOW + timedelta(seconds=2),
        finalized_at=NOW + timedelta(seconds=3),
        lock_version=4,
    )


def dataset_snapshot(**overrides: object) -> DatasetSnapshot:
    values: dict[str, object] = {
        "id": SNAPSHOT_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "data_contract_version": 2,
        "data_contract_hash": HASH_A,
        "materialization_definition_id": DEFINITION_ID,
        "materialization_code": DefinitionCode("cn_daily_bars"),
        "materialization_version": 3,
        "materialization_definition_hash": HASH_B,
        "asset_materialization_id": MATERIALIZATION_ID,
        "created_by_run_id": RUN_ID,
        "source_selection_policy_id": SOURCE_POLICY_ID,
        "quality_policy_version_id": QUALITY_POLICY_ID,
        "automation_policy_id": None,
        "automation_policy_revision": None,
        "canonical_partition_ids": (CANONICAL_ID,),
        "coverage": scope(),
        "effective_time_range": TimeRange(NOW, NOW + timedelta(days=1)),
        "known_time_range": TimeRange(NOW, NOW + timedelta(days=1)),
        "ingested_time_range": TimeRange(NOW, NOW + timedelta(days=1)),
        "row_count": 100,
        "byte_count": 1024,
        "file_count": 1,
        "schema_hash": HASH_C,
        "input_snapshot_refs": (),
        "source_provenance": (
            {
                "source_id": "bb000000-0000-0000-0000-000000000001",
                "source_stream_id": "bc000000-0000-0000-0000-000000000001",
                "connector_revision": 3,
            },
        ),
        "watermark_before": {"trade_date": "2026-07-28"},
        "watermark_after": {"trade_date": "2026-07-29"},
        "quality_summary": {"status": "passed", "passed_checks": 3},
        "degraded": False,
        "degradation_reasons": (),
        "fallback_details": {},
        "as_of": NOW + timedelta(seconds=4),
        "creation_reason": "materialization_committed",
        "manifest_uri": "s3://wealth-quant-snapshots/b9/manifest.json",
        "created_at": NOW + timedelta(seconds=5),
    }
    values.update(overrides)
    return DatasetSnapshot(**values)  # type: ignore[arg-type]


def asset_release(
    *,
    release_id: str = RELEASE_1_ID,
    snapshot_id: str = SNAPSHOT_ID,
    generation: int = 1,
    previous_release_id: str | None = None,
    previous_generation: int | None = None,
    published_at: datetime = NOW + timedelta(seconds=6),
    fitness_evidence: dict[str, object] | None = None,
) -> AssetRelease:
    return AssetRelease(
        id=release_id,
        data_asset_id=ASSET_ID,
        snapshot_id=snapshot_id,
        channel=ReleaseChannel.RESEARCH,
        generation=generation,
        previous_release_id=previous_release_id,
        previous_generation=previous_generation,
        publication_reason="quality_gate_passed",
        fitness_evidence=(
            fitness_evidence
            if fitness_evidence is not None
            else {"decision": "allow", "purpose": "research"}
        ),
        requested_by="user:operator",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        published_at=published_at,
    )


def test_snapshot_manifest_is_deterministic_and_tamper_evident() -> None:
    first = dataset_snapshot()
    second = dataset_snapshot()

    assert first.manifest_hash == second.manifest_hash
    assert first.manifest_hash is not None
    with pytest.raises(ValueError, match="manifest_hash"):
        dataset_snapshot(manifest_hash=HASH_C)
    changed = dataset_snapshot(row_count=101)
    assert changed.manifest_hash != first.manifest_hash


def test_snapshot_requires_complete_degradation_and_quality_evidence() -> None:
    with pytest.raises(ValueError, match="quality_summary"):
        dataset_snapshot(quality_summary={})
    with pytest.raises(ValueError, match="fallback"):
        dataset_snapshot(
            degraded=True,
            degradation_reasons=("fallback_source",),
            fallback_details={},
        )
    degraded = dataset_snapshot(
        degraded=True,
        degradation_reasons=("primary_unavailable",),
        fallback_details={"selected_role": "fallback", "source_id": "source-2"},
    )
    assert degraded.degraded is True


def test_only_committed_materialization_can_form_snapshot() -> None:
    snapshot = dataset_snapshot()
    validate_snapshot_references(
        snapshot,
        run=data_run(),
        materialization=committed_materialization(),
        canonical_partition_ids=(CANONICAL_ID,),
    )
    with pytest.raises(ValueError, match="committed"):
        validate_snapshot_references(
            snapshot,
            run=data_run(),
            materialization=committed_materialization(
                status=AssetMaterializationStatus.QUARANTINED
            ),
            canonical_partition_ids=(CANONICAL_ID,),
        )


def test_snapshot_input_refs_are_content_bound_and_cannot_self_reference() -> None:
    upstream = SnapshotInputRef(
        snapshot_id="bd000000-0000-0000-0000-000000000001",
        data_asset_id="be000000-0000-0000-0000-000000000001",
        manifest_hash=HASH_A,
    )
    snapshot = dataset_snapshot(input_snapshot_refs=(upstream,))
    assert snapshot.input_snapshot_refs == (upstream,)
    with pytest.raises(ValueError, match="自身"):
        dataset_snapshot(
            input_snapshot_refs=(
                SnapshotInputRef(
                    snapshot_id=SNAPSHOT_ID,
                    data_asset_id=ASSET_ID,
                    manifest_hash=HASH_A,
                ),
            )
        )


def test_release_generation_chain_and_head_cas_are_strict() -> None:
    snapshot = dataset_snapshot()
    first = asset_release()
    validate_release_references(first, snapshot=snapshot, previous_release=None)
    head = AssetReleaseHead.initialize(first)
    second = asset_release(
        release_id=RELEASE_2_ID,
        generation=2,
        previous_release_id=RELEASE_1_ID,
        previous_generation=1,
        published_at=NOW + timedelta(seconds=7),
    )
    validate_release_references(second, snapshot=snapshot, previous_release=first)
    next_head = head.advance(second)

    assert next_head.generation == 2
    assert next_head.lock_version == 2
    with pytest.raises(ValueError, match="严格后继"):
        head.advance(
            asset_release(
                release_id=RELEASE_2_ID,
                generation=2,
                previous_release_id=RELEASE_2_ID,
                previous_generation=1,
                published_at=NOW + timedelta(seconds=7),
            )
        )
    with pytest.raises(ValueError, match="previous_generation"):
        asset_release(
            release_id=RELEASE_2_ID,
            generation=3,
            previous_release_id=RELEASE_1_ID,
            previous_generation=1,
        )


def test_release_requires_non_secret_fitness_evidence() -> None:
    with pytest.raises(ValueError, match="敏感字段"):
        asset_release(
            fitness_evidence={"decision": "allow", "authorization": "secret"},
        )


def test_repository_ports_expose_append_history_and_cas() -> None:
    assert {"append", "get", "get_by_materialization", "list_for_asset"} <= {
        name for name, _ in inspect.getmembers(DatasetSnapshotRepository)
    }
    assert {"append", "get", "get_generation", "list_for_channel"} <= {
        name for name, _ in inspect.getmembers(AssetReleaseRepository)
    }
    assert {"get", "initialize", "compare_and_swap"} <= {
        name for name, _ in inspect.getmembers(AssetReleaseHeadRepository)
    }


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


def test_release_models_use_isolated_metadata_and_expected_keys() -> None:
    assert {
        DatasetSnapshotModel: "dataset_snapshots",
        AssetReleaseModel: "asset_releases",
        AssetReleaseHeadModel: "asset_release_heads",
    } == {
        model: model.__tablename__
        for model in (
            DatasetSnapshotModel,
            AssetReleaseModel,
            AssetReleaseHeadModel,
        )
    }
    assert all(
        model.metadata is DataPlatformBase.metadata
        for model in (
            DatasetSnapshotModel,
            AssetReleaseModel,
            AssetReleaseHeadModel,
        )
    )
    release_table = cast(sa.Table, AssetReleaseModel.__table__)
    uniques = {
        tuple(constraint.columns.keys())
        for constraint in release_table.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    }
    assert ("data_asset_id", "channel", "generation") in uniques
    head_table = cast(sa.Table, AssetReleaseHeadModel.__table__)
    assert tuple(head_table.primary_key.columns.keys()) == (
        "data_asset_id",
        "channel",
    )


def test_orm_rejects_snapshot_update() -> None:
    engine = sa.create_engine("sqlite://")
    options = data_platform_execution_options("sqlite", test_mode=True)
    snapshot_table = cast(sa.Table, DatasetSnapshotModel.__table__)
    with engine.begin() as raw_connection:
        connection = raw_connection.execution_options(**options)
        DataPlatformBase.metadata.create_all(connection, tables=[snapshot_table])
        with sa.orm.Session(bind=connection) as session:
            model = DatasetSnapshotModel(
                id=SNAPSHOT_ID,
                data_asset_id=ASSET_ID,
                data_contract_id=CONTRACT_ID,
                data_contract_version=2,
                data_contract_hash=str(HASH_A),
                materialization_definition_id=DEFINITION_ID,
                materialization_code="cn_daily_bars",
                materialization_version=3,
                materialization_definition_hash=str(HASH_B),
                asset_materialization_id=MATERIALIZATION_ID,
                created_by_run_id=RUN_ID,
                source_selection_policy_id=SOURCE_POLICY_ID,
                quality_policy_version_id=QUALITY_POLICY_ID,
                automation_policy_id=None,
                automation_policy_revision=None,
                canonical_partition_ids=[CANONICAL_ID],
                coverage={},
                effective_start=NOW,
                effective_end=NOW + timedelta(days=1),
                known_start=NOW,
                known_end=NOW + timedelta(days=1),
                ingested_start=NOW,
                ingested_end=NOW + timedelta(days=1),
                row_count=100,
                byte_count=1024,
                file_count=1,
                schema_hash=str(HASH_C),
                input_snapshot_refs=[],
                source_provenance=[{"source_id": "source"}],
                watermark_before={},
                watermark_after={},
                quality_summary={"status": "passed"},
                degraded=False,
                degradation_reasons=[],
                fallback_details={},
                as_of=NOW,
                creation_reason="materialization_committed",
                manifest_uri="s3://wealth-quant-snapshots/b9/manifest.json",
                manifest_hash=str(HASH_A),
                created_at=NOW,
            )
            session.add(model)
            session.flush()
            model.row_count = 101
            with pytest.raises(ImmutableDatasetSnapshotError, match="不可变"):
                session.flush()
            session.rollback()
    engine.dispose()


def _insert_sqlite_release_fixture(connection: sqlite3.Connection) -> None:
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
            'snapshot-test', 'snapshot-test-run', ?, 'publishing', 0, '[]', ?, ?,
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
    connection.execute(
        """
        INSERT INTO asset_materializations (
            id, run_id, data_asset_id, data_contract_id,
            quality_policy_version_id, materialization_definition_id, status,
            coverage, partition_manifest_uri, partition_manifest_hash,
            row_count, byte_count, file_count, schema_hash, input_hash,
            final_check_summary, created_at, finalized_at, lock_version
        ) VALUES (
            ?, ?, ?, ?, ?, ?, 'committed', ?, ?, ?, 100, 1024, 1, ?, ?, ?, ?, ?, 4
        )
        """,
        (
            MATERIALIZATION_ID,
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            QUALITY_POLICY_ID,
            DEFINITION_ID,
            empty,
            "s3://wealth-quant-canonical/manifests/b7.json",
            str(HASH_A),
            str(HASH_C),
            str(HASH_A),
            json.dumps({"passed_checks": 3}),
            NOW.isoformat(),
            (NOW + timedelta(seconds=1)).isoformat(),
        ),
    )
    connection.execute(
        """
        INSERT INTO data_task_runs (
            id, run_id, task_key, task_kind, sequence, idempotency_key,
            dependency_keys, input_refs, output_refs, checkpoint,
            checkpoint_version, status, created_at, lock_version
        ) VALUES (
            'bf000000-0000-0000-0000-000000000001', ?,
            'commit_canonical', 'commit_canonical', 1, 'commit-canonical',
            '[]', '[]', '[]', '{}', 0, 'pending', ?, 1
        )
        """,
        (RUN_ID, NOW.isoformat()),
    )
    connection.execute(
        """
        INSERT INTO canonical_partitions (
            id, asset_materialization_id, run_id, run_partition_id,
            created_by_task_run_id, data_asset_id, data_contract_id,
            quality_policy_version_id, data_contract_version, data_contract_hash,
            materialization_definition_id, materialization_code,
            materialization_version, materialization_definition_hash,
            transform_code_hash, inputs, input_hash, partition_key,
            partition_key_hash, coverage, coverage_hash, statistics,
            arrow_schema_hash, file_hash, object_uri, row_count, byte_size,
            effective_start, effective_end, known_start, known_end,
            ingested_start, ingested_end, source_provenance, quality_summary,
            created_at
        ) VALUES (
            ?, ?, ?, 'bf000000-0000-0000-0000-000000000002',
            'bf000000-0000-0000-0000-000000000001', ?, ?, ?, 2, ?, ?,
            'cn_daily_bars', 3, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 100, 1024,
            ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        (
            CANONICAL_ID,
            MATERIALIZATION_ID,
            RUN_ID,
            ASSET_ID,
            CONTRACT_ID,
            QUALITY_POLICY_ID,
            str(HASH_A),
            DEFINITION_ID,
            str(HASH_B),
            str(HASH_C),
            json.dumps(
                [
                    {
                        "kind": "raw_object",
                        "object_id": "c0000000-0000-0000-0000-000000000001",
                        "content_hash": str(HASH_A),
                    }
                ]
            ),
            str(HASH_A),
            json.dumps({"market": "CN"}),
            str(HASH_B),
            empty,
            str(HASH_C),
            empty,
            str(HASH_C),
            str(HASH_A),
            "s3://wealth-quant-canonical/b8.parquet",
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            NOW.isoformat(),
            (NOW + timedelta(days=1)).isoformat(),
            json.dumps([{"source_id": "source"}]),
            json.dumps({"status": "passed"}),
            NOW.isoformat(),
        ),
    )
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
            "s3://wealth-quant-snapshots/b9/manifest.json",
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
            RELEASE_1_ID,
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
    connection.execute(
        """
        INSERT INTO asset_release_heads (
            data_asset_id, channel, asset_release_id, snapshot_id, generation,
            updated_at, lock_version
        ) VALUES (?, 'research', ?, ?, 1, ?, 1)
        """,
        (ASSET_ID, RELEASE_1_ID, SNAPSHOT_ID, NOW.isoformat()),
    )
    connection.commit()


def test_sqlite_release_migration_round_trip_and_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "dm11c.sqlite"
    database_url = f"sqlite:///{database_path}"
    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        _insert_sqlite_release_fixture(connection)
        with pytest.raises(sqlite3.IntegrityError, match="不可变"):
            connection.execute(
                "UPDATE dataset_snapshots SET row_count = 101 WHERE id = ?",
                (SNAPSHOT_ID,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="generation"):
            connection.execute(
                """
                INSERT INTO asset_releases (
                    id, data_asset_id, snapshot_id, channel, generation,
                    previous_release_id, previous_generation, publication_reason,
                    fitness_evidence, requested_by, approved_by, published_by,
                    published_at, release_hash
                ) VALUES (?, ?, ?, 'research', 3, ?, 2, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    RELEASE_2_ID,
                    ASSET_ID,
                    SNAPSHOT_ID,
                    RELEASE_1_ID,
                    "quality_gate_passed",
                    json.dumps({"decision": "allow"}),
                    "user:operator",
                    "role:data-quality-approver",
                    "system:data-publisher",
                    (NOW + timedelta(seconds=1)).isoformat(),
                    str(HASH_C),
                ),
            )
        with pytest.raises(sqlite3.IntegrityError, match="严格加一"):
            connection.execute(
                """
                UPDATE asset_release_heads
                SET generation = 3, lock_version = 2, updated_at = ?
                WHERE data_asset_id = ? AND channel = 'research'
                """,
                ((NOW + timedelta(seconds=2)).isoformat(), ASSET_ID),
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
    assert {
        "dataset_snapshots",
        "legacy_dataset_snapshots",
        "asset_releases",
        "asset_release_heads",
    } <= tables
    assert {
        "trg_dataset_snapshots_immutable_update",
        "trg_dataset_snapshots_validate",
        "trg_asset_releases_immutable_update",
        "trg_asset_releases_validate",
        "trg_asset_release_heads_protect_update",
    } <= triggers

    downgrade = run_alembic(database_url, "downgrade", "20260729_0101")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def test_migration_declares_append_only_and_cas_guards() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "trg_dataset_snapshots_immutable" in source
    assert "trg_asset_releases_immutable" in source
    assert "trg_asset_releases_validate" in source
    assert "trg_asset_release_heads_protect" in source
    assert "materialization.status = 'committed'" in source
