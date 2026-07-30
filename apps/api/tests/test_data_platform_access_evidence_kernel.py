from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Self, cast

import pytest

from app.application.data import (
    QueryConsumptionRecorder,
    QueryReceiptContextError,
    QueryReceiptPersistence,
    QueryReceiptPersistenceError,
    RecordQueryConsumptionRequest,
    SignedQueryReceipt,
    SnapshotLineageRecorder,
)
from app.application.data.commands.access_evidence import (
    LineagePersistenceError,
    LineageResolutionError,
)
from app.application.data.unit_of_work import (
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    ConnectorCode,
    ContentHash,
    CredentialRef,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DefinitionCode,
    ExtractionCompleteness,
    ExtractionEvent,
    ExtractionResult,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    LineageDatasetKind,
    LineageEvent,
    PartitionKey,
    Purpose,
    QueryReceipt,
    RawObject,
    RawRetentionClass,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    SnapshotInputRef,
    Source,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
    SourceStream,
    StreamKey,
    TimeRange,
    TriggerOrigin,
)
from app.infrastructure.data import (
    Ed25519QueryReceiptSigner,
    Ed25519QueryReceiptVerifier,
)

NOW = datetime(2026, 7, 29, 8, tzinfo=UTC)
ASSET_ID = "e1000000-0000-0000-0000-000000000001"
CONTRACT_ID = "e2000000-0000-0000-0000-000000000001"
DEFINITION_ID = "e3000000-0000-0000-0000-000000000001"
RUN_ID = "e4000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "e5000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "e6000000-0000-0000-0000-000000000001"
SOURCE_ID = "e7000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "e7100000-0000-0000-0000-000000000001"
STREAM_DEFINITION_ID = "e7200000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "e8000000-0000-0000-0000-000000000001"
PARTITION_ID = "e9000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "ea000000-0000-0000-0000-000000000001"
TASK_ID = "eb000000-0000-0000-0000-000000000001"
RAW_ID = "ec000000-0000-0000-0000-000000000001"
EXTRACTION_ID = "ed000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "ee000000-0000-0000-0000-000000000001"
RELEASE_ID = "ef000000-0000-0000-0000-000000000001"
RECEIPT_ID = "f0000000-0000-0000-0000-000000000001"
PREVIEW_RECEIPT_ID = "f0000000-0000-0000-0000-000000000002"
DERIVED_RUN_ID = "f1000000-0000-0000-0000-000000000001"
DERIVED_MATERIALIZATION_ID = "f2000000-0000-0000-0000-000000000001"
DERIVED_PARTITION_ID = "f3000000-0000-0000-0000-000000000001"
DERIVED_SNAPSHOT_ID = "f4000000-0000-0000-0000-000000000001"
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


def _source() -> Source:
    return Source(
        id=SOURCE_ID,
        connector_code=ConnectorCode("tushare"),
        connector_revision=1,
        source_key=SourceKey("tushare_primary"),
        name="TuShare 主来源",
        environment=SourceEnvironment.PRODUCTION,
        credential_ref=CredentialRef("vault://data/tushare"),
        config={},
        enabled=True,
        health_status=SourceHealthStatus.HEALTHY,
        last_checked_at=NOW,
        quota_policy={},
        compliance_policy={},
        created_by="system:test",
        updated_by="system:test",
        lock_version=1,
    )


def _source_stream() -> SourceStream:
    return SourceStream(
        id=SOURCE_STREAM_ID,
        source_id=SOURCE_ID,
        source_key=SourceKey("tushare_primary"),
        connector_code=ConnectorCode("tushare"),
        connector_revision=1,
        stream_definition_id=STREAM_DEFINITION_ID,
        stream_key=StreamKey("daily"),
        stream_revision=1,
        enabled=True,
        rate_limit_override={},
        timeout_override={},
        coverage_constraints={},
        permission_evidence={},
        health_status=SourceHealthStatus.HEALTHY,
        last_schema_probe_at=NOW,
        lock_version=1,
    )


def _run() -> DataRun:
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
                version=3,
                definition_hash=HASH_B,
            ),
        ),
        frozen_source_bindings=(
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=DEFINITION_ID,
                source_id=SOURCE_ID,
                source_lock_version=1,
                source_stream_id=SOURCE_STREAM_ID,
                source_stream_lock_version=1,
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


def _raw_object() -> RawObject:
    return RawObject(
        id=RAW_ID,
        sha256=HASH_A,
        uri="https://objects.local/raw/object.json",
        media_type="application/json",
        content_encoding="identity",
        byte_size=2048,
        retention_class=RawRetentionClass.STANDARD,
        schema_fingerprint=HASH_B,
        encryption_key_ref=None,
        retention_until=None,
        legal_hold=False,
        created_at=NOW + timedelta(seconds=2),
    )


def _extraction() -> ExtractionEvent:
    return ExtractionEvent(
        id=EXTRACTION_ID,
        run_id=RUN_ID,
        task_run_id=TASK_ID,
        run_partition_id=RUN_PARTITION_ID,
        event_sequence=1,
        source_id=SOURCE_ID,
        source_stream_id=SOURCE_STREAM_ID,
        raw_object_id=RAW_ID,
        request_fingerprint=HASH_B,
        request_summary={"trade_date": "2026-07-29"},
        source_request_id="tushare:request-1",
        page_cursor={},
        requested_at=NOW + timedelta(seconds=1),
        responded_at=NOW + timedelta(seconds=2),
        source_event_at=NOW,
        protocol_status="200",
        completeness=ExtractionCompleteness.COMPLETE,
        row_count=100,
        quota_evidence={"request_count": 1},
        rate_limit_evidence={},
        result=ExtractionResult.SUCCEEDED,
        error_code=None,
        connector_code=ConnectorCode("tushare"),
        connector_revision=1,
        created_at=NOW + timedelta(seconds=2),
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
        data_contract_version=2,
        data_contract_hash=HASH_B,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=3,
        materialization_definition_hash=HASH_B,
        transform_code_hash=HASH_C,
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
        byte_size=4096,
        effective_time_range=_scope().time_range,
        known_time_range=_scope().time_range,
        ingested_time_range=TimeRange(
            NOW + timedelta(days=1),
            NOW + timedelta(days=1, seconds=1),
        ),
        source_provenance=(
            {
                "source_id": SOURCE_ID,
                "source_stream_id": SOURCE_STREAM_ID,
                "connector_code": "tushare",
                "connector_revision": 1,
            },
        ),
        quality_summary={"blocked": False, "decision": "allow"},
        created_at=NOW + timedelta(days=1, seconds=2),
    )


def _materialization() -> AssetMaterialization:
    return AssetMaterialization(
        id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        materialization_definition_id=DEFINITION_ID,
        status=AssetMaterializationStatus.COMMITTED,
        coverage=_scope(),
        partition_manifest_uri="https://objects.local/canonical/manifest.json",
        partition_manifest_hash=HASH_D,
        row_count=100,
        byte_count=4096,
        file_count=1,
        schema_hash=HASH_C,
        input_hash=HASH_A,
        final_check_summary={"blocked": False, "decision": "allow"},
        created_at=NOW + timedelta(seconds=2),
        finalized_at=NOW + timedelta(days=1, seconds=3),
        lock_version=4,
    )


def _snapshot() -> DatasetSnapshot:
    return DatasetSnapshot(
        id=SNAPSHOT_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=2,
        data_contract_hash=HASH_B,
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
        canonical_partition_ids=(PARTITION_ID,),
        coverage=_scope(),
        effective_time_range=_scope().time_range,
        known_time_range=_scope().time_range,
        ingested_time_range=TimeRange(
            NOW + timedelta(days=1),
            NOW + timedelta(days=1, seconds=1),
        ),
        row_count=100,
        byte_count=4096,
        file_count=1,
        schema_hash=HASH_C,
        input_snapshot_refs=(),
        source_provenance=_partition().source_provenance,
        watermark_before={"trade_date": "2026-07-28"},
        watermark_after={"trade_date": "2026-07-29"},
        quality_summary={"blocked": False, "decision": "allow"},
        degraded=False,
        degradation_reasons=(),
        fallback_details={},
        as_of=NOW + timedelta(days=1),
        creation_reason="materialization_committed",
        manifest_uri="https://objects.local/snapshots/manifest.json",
        created_at=NOW + timedelta(days=1, seconds=4),
    )


def _release(snapshot: DatasetSnapshot) -> AssetRelease:
    return AssetRelease(
        id=RELEASE_ID,
        data_asset_id=ASSET_ID,
        snapshot_id=snapshot.id,
        channel=ReleaseChannel.RESEARCH,
        generation=1,
        previous_release_id=None,
        previous_generation=None,
        publication_reason="quality_gate_passed",
        fitness_evidence={"decision": "allow", "channel": "research"},
        requested_by="user:operator",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        published_at=NOW + timedelta(days=1, seconds=5),
    )


@dataclass
class _State:
    runs: dict[str, DataRun]
    materializations: dict[str, AssetMaterialization]
    partitions: dict[str, CanonicalPartition]
    snapshots: dict[str, DatasetSnapshot]
    sources: dict[str, Source]
    streams: dict[str, SourceStream]
    raw_objects: dict[str, RawObject]
    extractions: dict[str, ExtractionEvent]
    releases: dict[str, AssetRelease]
    lineage_events: dict[str, object]
    receipts: dict[str, QueryReceipt]
    failed_commits: int = 0


class _GetRepository:
    def __init__(self, values: dict[str, object]) -> None:
        self._values = values

    def get(self, identity: str) -> object | None:
        return self._values.get(identity)


class _ExtractionRepository(_GetRepository):
    def list_for_raw_object(
        self,
        raw_object_id: str,
    ) -> Sequence[ExtractionEvent]:
        return tuple(
            cast(ExtractionEvent, item)
            for item in self._values.values()
            if cast(ExtractionEvent, item).raw_object_id == raw_object_id
        )


class _LineageRepository(_GetRepository):
    def append(self, event: LineageEvent) -> None:
        if event.id in self._values:
            raise DataPersistenceError("lineage identity conflict")
        self._values[event.id] = event

    def list_for_run(
        self,
        run_id: str,
        *,
        limit: int | None = None,
    ) -> Sequence[LineageEvent]:
        values = tuple(
            cast(LineageEvent, item)
            for item in self._values.values()
            if cast(LineageEvent, item).run_id == run_id
        )
        return values if limit is None else values[:limit]


class _ReceiptRepository(_GetRepository):
    def append(self, receipt: QueryReceipt) -> None:
        if receipt.id in self._values:
            raise DataPersistenceError("receipt identity conflict")
        self._values[receipt.id] = receipt

    def list_for_snapshot(
        self,
        snapshot_id: str,
        *,
        limit: int,
    ) -> Sequence[QueryReceipt]:
        return tuple(
            cast(QueryReceipt, item)
            for item in self._values.values()
            if cast(QueryReceipt, item).snapshot_id == snapshot_id
        )[:limit]


class _Uow:
    def __init__(self, state: _State) -> None:
        self._state = state

    def __enter__(self) -> Self:
        self._runs = dict(self._state.runs)
        self._materializations = dict(self._state.materializations)
        self._partitions = dict(self._state.partitions)
        self._snapshots = dict(self._state.snapshots)
        self._sources = dict(self._state.sources)
        self._streams = dict(self._state.streams)
        self._raw_objects = dict(self._state.raw_objects)
        self._extractions = dict(self._state.extractions)
        self._releases = dict(self._state.releases)
        self._lineage_events = dict(self._state.lineage_events)
        self._receipts = dict(self._state.receipts)
        self.data_runs = _GetRepository(cast(dict[str, object], self._runs))
        self.asset_materializations = _GetRepository(
            cast(dict[str, object], self._materializations)
        )
        self.canonical_partitions = _GetRepository(cast(dict[str, object], self._partitions))
        self.dataset_snapshots = _GetRepository(cast(dict[str, object], self._snapshots))
        self.sources = _GetRepository(cast(dict[str, object], self._sources))
        self.source_streams = _GetRepository(cast(dict[str, object], self._streams))
        self.raw_objects = _GetRepository(cast(dict[str, object], self._raw_objects))
        self.extraction_events = _ExtractionRepository(cast(dict[str, object], self._extractions))
        self.asset_releases = _GetRepository(cast(dict[str, object], self._releases))
        self.lineage_events = _LineageRepository(self._lineage_events)
        self.query_receipts = _ReceiptRepository(cast(dict[str, object], self._receipts))
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        if self._state.failed_commits:
            self._state.failed_commits -= 1
            raise DataPersistenceError("injected commit failure")
        self._state.runs = self._runs
        self._state.materializations = self._materializations
        self._state.partitions = self._partitions
        self._state.snapshots = self._snapshots
        self._state.sources = self._sources
        self._state.streams = self._streams
        self._state.raw_objects = self._raw_objects
        self._state.extractions = self._extractions
        self._state.releases = self._releases
        self._state.lineage_events = self._lineage_events
        self._state.receipts = self._receipts


def _state() -> _State:
    snapshot = _snapshot()
    release = _release(snapshot)
    return _State(
        runs={RUN_ID: _run()},
        materializations={MATERIALIZATION_ID: _materialization()},
        partitions={PARTITION_ID: _partition()},
        snapshots={SNAPSHOT_ID: snapshot},
        sources={SOURCE_ID: _source()},
        streams={SOURCE_STREAM_ID: _source_stream()},
        raw_objects={RAW_ID: _raw_object()},
        extractions={EXTRACTION_ID: _extraction()},
        releases={RELEASE_ID: release},
        lineage_events={},
        receipts={},
    )


def _uow_factory(state: _State) -> DataPlatformUnitOfWorkFactory:
    return cast(DataPlatformUnitOfWorkFactory, lambda: _Uow(state))


def _signer() -> Ed25519QueryReceiptSigner:
    return Ed25519QueryReceiptSigner(
        key_id="data-receipt-test-2026",
        private_key_bytes=bytes(range(32)),
    )


def _receipt_request(
    *,
    receipt_id: str = RECEIPT_ID,
    consumer_type: str = "research_run",
    purpose: Purpose = Purpose.RESEARCH,
    scope: DataScope | None = None,
) -> RecordQueryConsumptionRequest:
    return RecordQueryConsumptionRequest(
        receipt_id=receipt_id,
        release_id=RELEASE_ID,
        consumer_type=consumer_type,
        consumer_id="research:run-20260729",
        purpose=purpose,
        scope=scope or _scope(),
        decision_time=NOW + timedelta(days=1, seconds=6),
        semantics={
            "normalization": "raw",
            "point_in_time": "known_at_lte_decision_time",
        },
        selected_fields=("instrument_id", "trade_date", "close"),
        result_row_count=100,
        result_truncated=False,
        result_hash=HASH_D,
        quality_findings=(),
        completed_at=NOW + timedelta(days=1, seconds=7),
    )


def test_snapshot_lineage_closes_run_source_stream_extraction_and_raw() -> None:
    state = _state()
    ticks = iter(
        (
            NOW + timedelta(days=1, seconds=8),
            NOW + timedelta(days=1, seconds=9),
        )
    )
    recorder = SnapshotLineageRecorder(
        uow_factory=_uow_factory(state),
        clock=lambda: next(ticks),
    )

    inspected = recorder.inspect(SNAPSHOT_ID)
    recorded = recorder.record(SNAPSHOT_ID)
    replay = recorder.record(SNAPSHOT_ID)

    assert inspected == recorded.lineage
    assert recorded.lineage.run_ids == (RUN_ID,)
    assert recorded.lineage.source_ids == (SOURCE_ID,)
    assert recorded.lineage.source_stream_ids == (SOURCE_STREAM_ID,)
    assert recorded.lineage.extraction_event_ids == (EXTRACTION_ID,)
    assert recorded.lineage.raw_object_ids == (RAW_ID,)
    assert recorded.lineage.canonical_partition_ids == (PARTITION_ID,)
    assert replay.idempotent_replay is True
    kinds = {item.kind for item in (*recorded.event.inputs, *recorded.event.outputs)}
    assert {
        LineageDatasetKind.SOURCE_STREAM,
        LineageDatasetKind.RAW_OBJECT,
        LineageDatasetKind.CANONICAL_PARTITION,
        LineageDatasetKind.DATASET_SNAPSHOT,
    } <= kinds
    assert len(state.lineage_events) == 1


def test_snapshot_lineage_fails_closed_on_missing_extraction_or_source() -> None:
    missing_extraction = _state()
    missing_extraction.extractions = {}
    recorder = SnapshotLineageRecorder(
        uow_factory=_uow_factory(missing_extraction),
        clock=lambda: NOW + timedelta(days=1, seconds=8),
    )
    with pytest.raises(LineageResolutionError, match="ExtractionEvent"):
        recorder.record(SNAPSHOT_ID)

    drifted_source = _state()
    drifted_source.sources[SOURCE_ID] = replace(
        _source(),
        connector_revision=2,
    )
    recorder = SnapshotLineageRecorder(
        uow_factory=_uow_factory(drifted_source),
        clock=lambda: NOW + timedelta(days=1, seconds=8),
    )
    with pytest.raises(LineageResolutionError, match="Source/SourceStream"):
        recorder.record(SNAPSHOT_ID)


def test_derived_snapshot_lineage_traverses_upstream_to_original_raw() -> None:
    state = _state()
    upstream = state.snapshots[SNAPSHOT_ID]
    upstream_hash = upstream.manifest_hash
    assert upstream_hash is not None
    derived_run = replace(
        state.runs[RUN_ID],
        id=DERIVED_RUN_ID,
        idempotency_key="derived:2026-07-29",
        request_hash=HASH_D,
    )
    derived_materialization = replace(
        state.materializations[MATERIALIZATION_ID],
        id=DERIVED_MATERIALIZATION_ID,
        run_id=DERIVED_RUN_ID,
        input_hash=upstream_hash,
    )
    derived_partition = replace(
        state.partitions[PARTITION_ID],
        id=DERIVED_PARTITION_ID,
        asset_materialization_id=DERIVED_MATERIALIZATION_ID,
        run_id=DERIVED_RUN_ID,
        inputs=(
            CanonicalInputRef(
                kind=CanonicalInputKind.DATASET_SNAPSHOT,
                object_id=SNAPSHOT_ID,
                content_hash=upstream_hash,
            ),
        ),
        file_hash=HASH_C,
        input_hash=None,
        created_at=NOW + timedelta(days=1, seconds=10),
    )
    derived_snapshot = replace(
        upstream,
        id=DERIVED_SNAPSHOT_ID,
        asset_materialization_id=DERIVED_MATERIALIZATION_ID,
        created_by_run_id=DERIVED_RUN_ID,
        canonical_partition_ids=(DERIVED_PARTITION_ID,),
        input_snapshot_refs=(
            SnapshotInputRef(
                snapshot_id=SNAPSHOT_ID,
                data_asset_id=ASSET_ID,
                manifest_hash=upstream_hash,
            ),
        ),
        manifest_uri="https://objects.local/snapshots/derived-manifest.json",
        created_at=NOW + timedelta(days=1, seconds=11),
        manifest_hash=None,
    )
    state.runs[DERIVED_RUN_ID] = derived_run
    state.materializations[DERIVED_MATERIALIZATION_ID] = derived_materialization
    state.partitions[DERIVED_PARTITION_ID] = derived_partition
    state.snapshots[DERIVED_SNAPSHOT_ID] = derived_snapshot
    recorder = SnapshotLineageRecorder(
        uow_factory=_uow_factory(state),
        clock=lambda: NOW + timedelta(days=1, seconds=12),
    )

    result = recorder.record(DERIVED_SNAPSHOT_ID)

    assert result.lineage.target_run_id == DERIVED_RUN_ID
    assert result.lineage.run_ids == tuple(sorted((RUN_ID, DERIVED_RUN_ID)))
    assert result.lineage.input_snapshot_ids == (SNAPSHOT_ID,)
    assert result.lineage.raw_object_ids == (RAW_ID,)
    assert result.lineage.extraction_event_ids == (EXTRACTION_ID,)
    assert result.lineage.canonical_partition_ids == tuple(
        sorted((PARTITION_ID, DERIVED_PARTITION_ID))
    )


def test_lineage_database_failure_is_retryable() -> None:
    state = _state()
    state.failed_commits = 1
    recorder = SnapshotLineageRecorder(
        uow_factory=_uow_factory(state),
        clock=lambda: NOW + timedelta(days=1, seconds=8),
    )

    with pytest.raises(LineagePersistenceError, match="安全重试"):
        recorder.record(SNAPSHOT_ID)
    assert state.lineage_events == {}

    retried = recorder.record(SNAPSHOT_ID)
    assert retried.idempotent_replay is False
    assert len(state.lineage_events) == 1


def test_formal_query_receipt_is_persisted_signed_and_idempotent() -> None:
    state = _state()
    signer = _signer()
    recorder = QueryConsumptionRecorder(
        uow_factory=_uow_factory(state),
        signer=signer,
    )
    request = _receipt_request()

    first = recorder.record(request)
    replay = recorder.record(request)

    assert first.persistence is QueryReceiptPersistence.PERSISTED
    assert signer.verify(first.signed_receipt) is True
    assert replay.idempotent_replay is True
    assert replay.signed_receipt == first.signed_receipt
    assert len(state.receipts) == 1
    receipt = first.signed_receipt.receipt
    assert receipt.snapshot_id == SNAPSHOT_ID
    assert receipt.release_id == RELEASE_ID
    assert receipt.consumer_id == "research:run-20260729"
    assert receipt.quality_findings[0]["kind"] == "snapshot_quality_summary"


def test_ed25519_signature_rejects_tampering_and_hides_private_key() -> None:
    state = _state()
    signer = _signer()
    verifier = Ed25519QueryReceiptVerifier(
        key_id="data-receipt-test-2026",
        public_key_bytes=signer.public_key_bytes(),
    )
    result = QueryConsumptionRecorder(
        uow_factory=_uow_factory(state),
        signer=signer,
    ).record(_receipt_request())
    original = result.signed_receipt.signature.signature
    replacement = ("A" if original[0] != "A" else "B") + original[1:]
    tampered = SignedQueryReceipt(
        receipt=result.signed_receipt.receipt,
        signature=replace(
            result.signed_receipt.signature,
            signature=replacement,
        ),
    )

    assert verifier.verify(result.signed_receipt) is True
    assert verifier.verify(tampered) is False
    assert "private_key='***'" in repr(signer)
    assert bytes(range(32)).hex() not in repr(signer)


def test_interactive_preview_is_signed_but_not_persisted() -> None:
    state = _state()
    signer = _signer()
    result = QueryConsumptionRecorder(
        uow_factory=_uow_factory(state),
        signer=signer,
    ).record(
        _receipt_request(
            receipt_id=PREVIEW_RECEIPT_ID,
            consumer_type="data_preview",
        )
    )

    assert result.persistence is QueryReceiptPersistence.EPHEMERAL_PREVIEW
    assert signer.verify(result.signed_receipt) is True
    assert state.receipts == {}


def test_query_receipt_policy_rejects_wrong_channel_and_scope() -> None:
    state = _state()
    recorder = QueryConsumptionRecorder(
        uow_factory=_uow_factory(state),
        signer=_signer(),
    )
    with pytest.raises(QueryReceiptContextError, match="production Release"):
        recorder.record(_receipt_request(purpose=Purpose.TRADING))

    outside = DataScope(
        time_range=TimeRange(
            NOW - timedelta(days=1),
            NOW + timedelta(days=1),
        )
    )
    with pytest.raises(QueryReceiptContextError, match="coverage"):
        recorder.record(_receipt_request(scope=outside))


def test_query_receipt_database_failure_is_retryable() -> None:
    state = _state()
    state.failed_commits = 1
    recorder = QueryConsumptionRecorder(
        uow_factory=_uow_factory(state),
        signer=_signer(),
    )
    request = _receipt_request()

    with pytest.raises(QueryReceiptPersistenceError, match="安全重试"):
        recorder.record(request)
    assert state.receipts == {}

    retried = recorder.record(request)
    assert retried.persistence is QueryReceiptPersistence.PERSISTED
    assert retried.idempotent_replay is False
    assert len(state.receipts) == 1


def test_dm26b_has_no_legacy_or_dm26c_runtime_edge() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "app/application/data/commands/access_evidence.py"
    ).read_text()
    assert "legacy" not in source.lower()
    assert "SnapshotQueryPort" not in source
    assert "PointInTimeQueryPort" not in source
    assert "DuckDB" not in source
