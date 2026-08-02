from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Self, cast

import pytest

from app.application.data import (
    AssetReleasePublisher,
    CreateDatasetSnapshotRequest,
    DatasetSnapshotCreator,
    PublishAssetReleaseRequest,
    ReleaseGenerationConflictError,
    ReleaseQualityBlockedError,
    SnapshotContextError,
    SnapshotPersistenceError,
)
from app.application.data.unit_of_work import (
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    AssetReleaseHead,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    ContentHash,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DefinitionCode,
    FitnessDecision,
    FitnessEvaluation,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    PartitionKey,
    Purpose,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
)
from app.infrastructure.data import LocalSnapshotManifestStore

NOW = datetime(2026, 7, 29, 8, tzinfo=UTC)
ASSET_ID = "d1000000-0000-0000-0000-000000000001"
CONTRACT_ID = "d2000000-0000-0000-0000-000000000001"
DEFINITION_ID = "d3000000-0000-0000-0000-000000000001"
RUN_ID = "d4000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "d5000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "d6000000-0000-0000-0000-000000000001"
SOURCE_ID = "d7000000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "d8000000-0000-0000-0000-000000000001"
PARTITION_ID = "d9000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "da000000-0000-0000-0000-000000000001"
TASK_ID = "db000000-0000-0000-0000-000000000001"
RAW_ID = "dc000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "dd000000-0000-0000-0000-000000000001"
SNAPSHOT_2_ID = "dd000000-0000-0000-0000-000000000002"
RELEASE_1_ID = "de000000-0000-0000-0000-000000000001"
RELEASE_2_ID = "de000000-0000-0000-0000-000000000002"
RELEASE_3_ID = "de000000-0000-0000-0000-000000000003"
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)
HASH_C = ContentHash("sha256:" + "c" * 64)
HASH_D = ContentHash("sha256:" + "d" * 64)


def _scope() -> DataScope:
    return DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
        entity_ids=("000001.SZ",),
    )


def _run(*, degraded: bool = False) -> DataRun:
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
        scope=_scope(),
        frozen_materializations=(
            FrozenMaterializationDefinition(
                id=DEFINITION_ID,
                code=DefinitionCode("cn_daily_bars"),
                version=7,
                definition_hash=HASH_B,
            ),
        ),
        frozen_source_bindings=(
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=DEFINITION_ID,
                source_id=SOURCE_ID,
                source_lock_version=3,
                source_stream_id=None,
                source_stream_lock_version=None,
            ),
        ),
        frozen_input_refs=(),
        idempotency_namespace="asset:cn_daily_bars",
        idempotency_key="manual:2026-07-29",
        request_hash=HASH_A,
        parent_run_id=None,
        status=RunStatus.SUCCEEDED if degraded else RunStatus.PUBLISHING,
        degraded=degraded,
        degradation_reasons=("primary_source_unavailable",) if degraded else (),
        trigger_context={},
        summary={},
        error_code=None,
        error_message=None,
        requested_by="user:operator",
        created_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        finished_at=NOW + timedelta(seconds=4) if degraded else None,
        lock_version=6,
    )


def _materialization(
    *,
    status: AssetMaterializationStatus = AssetMaterializationStatus.COMMITTED,
    row_count: int = 100,
) -> AssetMaterialization:
    return AssetMaterialization(
        id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        materialization_definition_id=DEFINITION_ID,
        status=status,
        coverage=_scope(),
        partition_manifest_uri="https://objects.local/canonical/manifest.json",
        partition_manifest_hash=HASH_A,
        row_count=row_count,
        byte_count=2048,
        file_count=1,
        schema_hash=HASH_C,
        input_hash=HASH_D,
        final_check_summary={
            "blocked": False,
            "decision": "allow",
            "passed_checks": 4,
        },
        created_at=NOW + timedelta(seconds=2),
        finalized_at=NOW + timedelta(seconds=3),
        lock_version=4,
    )


def _partition() -> CanonicalPartition:
    return CanonicalPartition(
        id=PARTITION_ID,
        asset_materialization_id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        run_partition_id=RUN_PARTITION_ID,
        created_by_task_run_id=TASK_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=5,
        data_contract_hash=HASH_A,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=7,
        materialization_definition_hash=HASH_B,
        transform_code_hash=HASH_D,
        inputs=(
            CanonicalInputRef(
                kind=CanonicalInputKind.RAW_OBJECT,
                object_id=RAW_ID,
                content_hash=HASH_A,
            ),
        ),
        partition_key=PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),
        coverage=_scope(),
        statistics={"row_count": 100},
        arrow_schema_hash=HASH_C,
        file_hash=HASH_D,
        object_uri="https://objects.local/canonical/partition.parquet",
        row_count=100,
        byte_size=2048,
        effective_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        known_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        ingested_time_range=TimeRange(
            NOW + timedelta(days=1),
            NOW + timedelta(days=1, seconds=1),
        ),
        source_provenance=(
            {
                "source_id": SOURCE_ID,
                "source_stream_id": "df000000-0000-0000-0000-000000000001",
                "connector_code": "tushare",
                "connector_revision": 3,
            },
        ),
        quality_summary={"blocked": False, "decision": "allow"},
        created_at=NOW + timedelta(days=1, seconds=2),
    )


@dataclass
class _State:
    runs: dict[str, DataRun]
    materializations: dict[str, AssetMaterialization]
    partitions: dict[str, CanonicalPartition]
    snapshots: dict[str, DatasetSnapshot]
    releases: dict[str, AssetRelease]
    heads: dict[tuple[str, ReleaseChannel], AssetReleaseHead]
    failed_commits: int = 0


class _GetRepository:
    def __init__(self, values: dict[str, object]) -> None:
        self._values = values

    def get(self, identity: str) -> object | None:
        return self._values.get(identity)


class _PartitionRepository(_GetRepository):
    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> Sequence[CanonicalPartition]:
        return tuple(
            cast(CanonicalPartition, item)
            for item in self._values.values()
            if cast(CanonicalPartition, item).asset_materialization_id == asset_materialization_id
        )


class _SnapshotRepository(_GetRepository):
    def append(self, snapshot: DatasetSnapshot) -> None:
        if snapshot.id in self._values:
            raise DataPersistenceError("snapshot identity conflict")
        self._values[snapshot.id] = snapshot

    def get_by_materialization(
        self,
        asset_materialization_id: str,
    ) -> DatasetSnapshot | None:
        return next(
            (
                cast(DatasetSnapshot, item)
                for item in self._values.values()
                if cast(DatasetSnapshot, item).asset_materialization_id == asset_materialization_id
            ),
            None,
        )


class _ReleaseRepository(_GetRepository):
    def append(self, release: AssetRelease) -> None:
        if release.id in self._values or any(
            cast(AssetRelease, item).data_asset_id == release.data_asset_id
            and cast(AssetRelease, item).channel is release.channel
            and cast(AssetRelease, item).generation == release.generation
            for item in self._values.values()
        ):
            raise DataPersistenceError("release generation conflict")
        self._values[release.id] = release


class _HeadRepository:
    def __init__(
        self,
        values: dict[tuple[str, ReleaseChannel], AssetReleaseHead],
    ) -> None:
        self._values = values

    def get(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
    ) -> AssetReleaseHead | None:
        return self._values.get((data_asset_id, channel))

    def initialize(self, head: AssetReleaseHead) -> None:
        key = (head.data_asset_id, head.channel)
        if key in self._values:
            raise DataPersistenceError("release head conflict")
        self._values[key] = head

    def compare_and_swap(
        self,
        head: AssetReleaseHead,
        *,
        expected_generation: int,
        expected_lock_version: int,
    ) -> bool:
        key = (head.data_asset_id, head.channel)
        current = self._values.get(key)
        if (
            current is None
            or current.generation != expected_generation
            or current.lock_version != expected_lock_version
        ):
            return False
        self._values[key] = head
        return True


class _Uow:
    def __init__(self, state: _State) -> None:
        self._state = state

    def __enter__(self) -> Self:
        self._runs = dict(self._state.runs)
        self._materializations = dict(self._state.materializations)
        self._partitions = dict(self._state.partitions)
        self._snapshots = dict(self._state.snapshots)
        self._releases = dict(self._state.releases)
        self._heads = dict(self._state.heads)
        self.data_runs = _GetRepository(cast(dict[str, object], self._runs))
        self.asset_materializations = _GetRepository(
            cast(dict[str, object], self._materializations)
        )
        self.canonical_partitions = _PartitionRepository(cast(dict[str, object], self._partitions))
        self.dataset_snapshots = _SnapshotRepository(cast(dict[str, object], self._snapshots))
        self.asset_releases = _ReleaseRepository(cast(dict[str, object], self._releases))
        self.asset_release_heads = _HeadRepository(self._heads)
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        if self._state.failed_commits:
            self._state.failed_commits -= 1
            raise DataPersistenceError("injected commit failure")
        self._state.runs = self._runs
        self._state.materializations = self._materializations
        self._state.partitions = self._partitions
        self._state.snapshots = self._snapshots
        self._state.releases = self._releases
        self._state.heads = self._heads


def _state(*, degraded: bool = False) -> _State:
    run = _run(degraded=degraded)
    materialization = _materialization()
    partition = _partition()
    return _State(
        runs={run.id: run},
        materializations={materialization.id: materialization},
        partitions={partition.id: partition},
        snapshots={},
        releases={},
        heads={},
    )


def _uow_factory(state: _State) -> DataPlatformUnitOfWorkFactory:
    return cast(DataPlatformUnitOfWorkFactory, lambda: _Uow(state))


def _snapshot_request(
    *,
    snapshot_id: str = SNAPSHOT_ID,
    fallback_details: dict[str, object] | None = None,
) -> CreateDatasetSnapshotRequest:
    return CreateDatasetSnapshotRequest(
        snapshot_id=snapshot_id,
        asset_materialization_id=MATERIALIZATION_ID,
        watermark_before={"trade_date": "2026-07-28"},
        watermark_after={"trade_date": "2026-07-29"},
        as_of=NOW + timedelta(days=1),
        creation_reason="materialization_committed",
        fallback_details=fallback_details or {},
    )


def _create_snapshot(
    state: _State,
    store_root: Path,
    *,
    request: CreateDatasetSnapshotRequest | None = None,
) -> DatasetSnapshot:
    result = DatasetSnapshotCreator(
        uow_factory=_uow_factory(state),
        manifest_store=LocalSnapshotManifestStore(store_root),
        clock=lambda: NOW + timedelta(days=1, minutes=1),
    ).create(request or _snapshot_request())
    return result.snapshot


def _release_request(
    *,
    release_id: str,
    channel: ReleaseChannel,
    expected_generation: int,
    expected_lock_version: int,
    snapshot: DatasetSnapshot | None = None,
) -> PublishAssetReleaseRequest:
    fitness_evaluation = (
        None
        if snapshot is None or channel is ReleaseChannel.RESEARCH
        else FitnessEvaluation(
            data_asset_id=snapshot.data_asset_id,
            purpose=Purpose.TRADING,
            required_scope=snapshot.coverage,
            decision_time=NOW + timedelta(days=1),
            requested_semantics={"price_basis": "raw"},
            decision=FitnessDecision.ALLOWED,
            findings=(),
            snapshot_id=snapshot.id,
            release_id=None,
            release_channel=ReleaseChannel.PRODUCTION,
            release_generation=None,
            manifest_hash=cast(ContentHash, snapshot.manifest_hash),
            degraded=False,
            evaluated_at=NOW + timedelta(days=1, minutes=1),
        )
    )
    return PublishAssetReleaseRequest(
        release_id=release_id,
        snapshot_id=SNAPSHOT_ID,
        channel=channel,
        expected_generation=expected_generation,
        expected_lock_version=expected_lock_version,
        publication_reason="quality_gate_passed",
        requested_by="user:operator",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        request_evidence={"approval_ticket": "DATA-2601"},
        fitness_evaluation=fitness_evaluation,
        production_confirmed=channel is ReleaseChannel.PRODUCTION,
    )


def test_same_logical_inputs_produce_same_manifest_hash_and_bytes(
    tmp_path: Path,
) -> None:
    first_state = _state()
    second_state = _state()
    first = _create_snapshot(first_state, tmp_path / "first")
    second = _create_snapshot(
        second_state,
        tmp_path / "second",
        request=_snapshot_request(snapshot_id=SNAPSHOT_2_ID),
    )

    assert first.id != second.id
    assert first.manifest_hash == second.manifest_hash
    assert first.manifest_uri == second.manifest_uri
    assert first.manifest_hash is not None
    digest = first.manifest_hash.value.removeprefix("sha256:")
    relative = Path("snapshots/manifests/sha256") / digest[:2] / digest[2:4] / f"{digest}.json"
    assert (tmp_path / "first" / relative).read_bytes() == (
        tmp_path / "second" / relative
    ).read_bytes()


def test_snapshot_is_derived_only_from_committed_consistent_facts(
    tmp_path: Path,
) -> None:
    quarantined = _state()
    quarantined.materializations[MATERIALIZATION_ID] = _materialization(
        status=AssetMaterializationStatus.QUARANTINED
    )
    creator = DatasetSnapshotCreator(
        uow_factory=_uow_factory(quarantined),
        manifest_store=LocalSnapshotManifestStore(tmp_path / "quarantined"),
    )
    with pytest.raises(SnapshotContextError, match="committed"):
        creator.create(_snapshot_request())

    drifted = _state()
    drifted.materializations[MATERIALIZATION_ID] = _materialization(row_count=101)
    creator = DatasetSnapshotCreator(
        uow_factory=_uow_factory(drifted),
        manifest_store=LocalSnapshotManifestStore(tmp_path / "drifted"),
    )
    with pytest.raises(SnapshotContextError, match="汇总"):
        creator.create(_snapshot_request())


def test_snapshot_database_failure_reuses_manifest_on_retry(tmp_path: Path) -> None:
    state = _state()
    state.failed_commits = 1
    store = LocalSnapshotManifestStore(tmp_path)
    creator = DatasetSnapshotCreator(
        uow_factory=_uow_factory(state),
        manifest_store=store,
        clock=lambda: NOW + timedelta(days=1, minutes=1),
    )

    with pytest.raises(SnapshotPersistenceError, match="同一 snapshot_id"):
        creator.create(_snapshot_request())
    assert state.snapshots == {}

    retried = creator.create(_snapshot_request())
    replayed = creator.create(_snapshot_request())
    assert retried.manifest.reused is True
    assert retried.idempotent_replay is False
    assert replayed.idempotent_replay is True
    assert len(state.snapshots) == 1


def test_production_rejects_blocked_and_degraded_snapshots(tmp_path: Path) -> None:
    blocked_state = _state()
    snapshot = _create_snapshot(blocked_state, tmp_path / "blocked")
    blocked_state.snapshots[SNAPSHOT_ID] = replace(
        snapshot,
        quality_summary={"blocked": True, "decision": "deny"},
        manifest_hash=None,
    )
    publisher = AssetReleasePublisher(
        uow_factory=_uow_factory(blocked_state),
        clock=lambda: NOW + timedelta(days=1, minutes=2),
    )
    with pytest.raises(ReleaseQualityBlockedError, match="blocked=false"):
        publisher.publish(
            _release_request(
                release_id=RELEASE_1_ID,
                channel=ReleaseChannel.PRODUCTION,
                expected_generation=0,
                expected_lock_version=0,
            )
        )
    assert blocked_state.releases == {}

    degraded_state = _state(degraded=True)
    _create_snapshot(
        degraded_state,
        tmp_path / "degraded",
        request=_snapshot_request(
            fallback_details={
                "selected_role": "fallback",
                "source_id": SOURCE_ID,
            }
        ),
    )
    publisher = AssetReleasePublisher(
        uow_factory=_uow_factory(degraded_state),
        clock=lambda: NOW + timedelta(days=1, minutes=2),
    )
    with pytest.raises(ReleaseQualityBlockedError, match="degraded"):
        publisher.publish(
            _release_request(
                release_id=RELEASE_1_ID,
                channel=ReleaseChannel.PRODUCTION,
                expected_generation=0,
                expected_lock_version=0,
            )
        )
    research = publisher.publish(
        _release_request(
            release_id=RELEASE_2_ID,
            channel=ReleaseChannel.RESEARCH,
            expected_generation=0,
            expected_lock_version=0,
        )
    )
    assert research.release.fitness_evidence["degraded"] is True
    assert research.release.fitness_evidence["degradation_reasons"] == (
        "primary_source_unavailable",
    )
    assert research.release.fitness_evidence["fallback_details"] == {
        "selected_role": "fallback",
        "source_id": SOURCE_ID,
    }


def test_stale_concurrent_publish_only_one_head_update_succeeds(
    tmp_path: Path,
) -> None:
    state = _state()
    snapshot = _create_snapshot(state, tmp_path)
    ticks = iter(
        (
            NOW + timedelta(days=1, minutes=2),
            NOW + timedelta(days=1, minutes=3),
        )
    )
    publisher = AssetReleasePublisher(
        uow_factory=_uow_factory(state),
        clock=lambda: next(ticks),
    )
    first_request = _release_request(
        release_id=RELEASE_1_ID,
        channel=ReleaseChannel.PRODUCTION,
        expected_generation=0,
        expected_lock_version=0,
        snapshot=snapshot,
    )
    first = publisher.publish(first_request)
    replay = publisher.publish(first_request)
    assert replay.idempotent_replay is True
    assert replay.release == first.release

    winner = publisher.publish(
        _release_request(
            release_id=RELEASE_2_ID,
            channel=ReleaseChannel.PRODUCTION,
            expected_generation=1,
            expected_lock_version=1,
            snapshot=snapshot,
        )
    )
    with pytest.raises(ReleaseGenerationConflictError, match="当前 Head"):
        publisher.publish(
            _release_request(
                release_id=RELEASE_3_ID,
                channel=ReleaseChannel.PRODUCTION,
                expected_generation=1,
                expected_lock_version=1,
                snapshot=snapshot,
            )
        )

    assert winner.head.generation == 2
    assert winner.head.lock_version == 2
    assert len(state.releases) == 2
    assert state.heads[(ASSET_ID, ReleaseChannel.PRODUCTION)] == winner.head


def test_dm26a_does_not_add_legacy_or_dm26b_runtime_edges() -> None:
    command_source = (
        Path(__file__).resolve().parents[1] / "app/application/data/commands/snapshot_release.py"
    ).read_text()
    assert "legacy" not in command_source.lower()
    assert "LineageEvent" not in command_source
    assert "QueryReceipt" not in command_source
