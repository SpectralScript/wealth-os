from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Self, cast

import pyarrow as pa
import pytest
import sqlalchemy as sa
from test_data_platform_architecture import imported_modules
from test_data_platform_canonical_commit import (
    ASSET_ID,
    CONTRACT_ID,
    DEFINITION_ID,
    MATERIALIZATION_ID,
    NOW,
    PARTITION_ID,
    POLICY_ID,
    RUN_ID,
    RUN_PARTITION_ID,
    SOURCE_ID,
    STREAM_ID,
    TASK_ID,
    MemoryUnitOfWorkFactory,
    batch,
    contract,
    request,
)
from test_data_platform_canonical_commit import (
    state as canonical_state,
)
from test_data_platform_connector_protocol import (
    EXPECTED_SCHEMA,
    FixtureConnector,
)
from test_data_platform_connector_protocol import (
    request as connector_request,
)
from test_data_platform_g1_milestone import (
    _assigned_string,
    _created_tables,
    run_alembic,
)
from test_data_platform_raw_ingestion import (
    _FakeUnitOfWork,
)
from test_data_platform_raw_ingestion import (
    _State as RawState,
)
from test_data_platform_repositories import REPOSITORY_BINDINGS
from test_data_platform_snapshot_release_kernel import (
    _State as ReleaseState,
)
from test_data_platform_snapshot_release_kernel import (
    _Uow as ReleaseUnitOfWork,
)

import app.application.data as data_application
import app.infrastructure.data as data_infrastructure
from app.application.data import (
    AssetCheckRunner,
    AssetReleasePublisher,
    CanonicalCommitResult,
    CanonicalCommitService,
    ConnectorRequest,
    CreateDatasetSnapshotRequest,
    CreateDatasetSnapshotResult,
    DataPlatformUnitOfWorkFactory,
    DataQueryResult,
    DatasetSnapshotCreator,
    MaterializationAssetRef,
    MaterializationContext,
    MaterializationContractRef,
    MaterializationDefinitionRef,
    MaterializationExecutionRequest,
    MaterializationExecutionResult,
    MaterializationOutput,
    MaterializationRunner,
    PublishAssetReleaseRequest,
    PublishAssetReleaseResult,
    QueryConsumptionRecorder,
    RawEnvelope,
    RawEnvelopeStatus,
    RawExtractionWrite,
    RawIngestionResult,
    RawInputBinding,
    RawObjectIngestionService,
    RawObjectInputRef,
    RegisteredTransform,
    RepositorySnapshotResolver,
    RunClock,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotSelector,
    TransformRegistry,
    UnifiedDataQueryService,
    build_default_asset_check_registry,
)
from app.domain.data import (
    AssetKey,
    AssetKind,
    AssetRelease,
    AssetStatus,
    AssetVisibility,
    CanonicalInputKind,
    CanonicalInputRef,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DataRun,
    DataScope,
    DatasetSnapshot,
    ExtractionCompleteness,
    FitnessDecision,
    FitnessEvaluation,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    MaterializationDefinition,
    Purpose,
    QueryReceipt,
    RawRetentionClass,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
    stable_hash,
)
from app.infrastructure.data import (
    DataPlatformBase,
    DuckDBPointInTimeQueryPort,
    DuckDBSnapshotQueryPort,
    Ed25519QueryReceiptSigner,
    LocalCanonicalObjectLocator,
    LocalCanonicalObjectStore,
    LocalRawObjectStore,
    LocalSnapshotManifestStore,
)

API_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = API_ROOT / "app"
G3_FOUNDATION_REVISION = "20260729_0108"
G3_HEAD_REVISION = "20260729_0110"
CURRENT_HEAD_REVISION = "20260730_0111"
G3_TABLES_BY_REVISION = {
    "20260729_0109": {
        "data_watermarks",
        "source_quota_accounts",
        "source_quota_ledger_entries",
    },
    "20260729_0110": {"raw_object_write_intents"},
}
G3_TABLES = frozenset().union(*G3_TABLES_BY_REVISION.values())
G3_REPOSITORY_BINDINGS = {
    "data_watermarks",
    "source_quota_accounts",
    "source_quota_ledger",
    "raw_object_write_intents",
}
G3_APPLICATION_SURFACE = {
    "RunPartitionPlanner",
    "RawObjectIngestionService",
    "ConnectorContractRunner",
    "MaterializationRunner",
    "CanonicalCommitService",
    "DatasetSnapshotCreator",
    "AssetReleasePublisher",
    "SnapshotLineageRecorder",
    "QueryConsumptionRecorder",
    "RepositorySnapshotResolver",
    "UnifiedDataQueryService",
    "AuditedAssetExporter",
    "AssetHealthProjector",
    "ContextualFitnessEvaluator",
    "StrictProductionDataGate",
}
G3_INFRASTRUCTURE_SURFACE = {
    "TushareDailyConnector",
    "AkshareHistConnector",
    "LocalRawObjectStore",
    "LocalCanonicalObjectStore",
    "LocalSnapshotManifestStore",
    "DuckDBSnapshotQueryPort",
    "DuckDBPointInTimeQueryPort",
}
DATA_START = datetime(2026, 7, 29, tzinfo=UTC)
DATA_END = DATA_START + timedelta(days=1)
SNAPSHOT_AT = DATA_END + timedelta(minutes=1)
RELEASED_AT = DATA_END + timedelta(minutes=2)
DECISION_TIME = DATA_END + timedelta(minutes=3)
SNAPSHOT_ID = "a1000000-0000-0000-0000-000000000001"
RELEASE_ID = "a2000000-0000-0000-0000-000000000001"
RECEIPT_ID = "a3000000-0000-0000-0000-000000000001"
EXECUTION_ID = "a4000000-0000-0000-0000-000000000001"
EXTRACTION_EVENT_ID = "a5000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "a6000000-0000-0000-0000-000000000001"


class InjectedWorkerExit(BaseException):
    """模拟进程在 durable commit 返回后立即退出。"""


@dataclass
class CrashAfterCommit:
    target: int
    commits: int = 0
    fired: bool = False

    def reached(self) -> None:
        self.commits += 1
        if not self.fired and self.commits == self.target:
            self.fired = True
            raise InjectedWorkerExit


class CrashUnitOfWork:
    def __init__(
        self,
        inner_factory: Callable[[], object],
        crash: CrashAfterCommit,
    ) -> None:
        self._inner_factory = inner_factory
        self._crash = crash
        self._inner: object | None = None
        self._entered: object | None = None
        self._crashed_after_commit = False

    def __enter__(self) -> Self:
        self._inner = self._inner_factory()
        self._entered = cast(Any, self._inner).__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> object:
        assert self._inner is not None
        exit_method = cast(Any, self._inner).__exit__
        if self._crashed_after_commit and exc_type is InjectedWorkerExit:
            return exit_method(None, None, None)
        return exit_method(exc_type, exc_value, traceback)

    def __getattr__(self, name: str) -> object:
        entered = self._entered
        if entered is None:
            raise AttributeError(name)
        return getattr(entered, name)

    def commit(self) -> None:
        entered = self._entered
        if entered is None:
            raise RuntimeError("Unit of Work 尚未进入。")
        cast(Any, entered).commit()
        try:
            self._crash.reached()
        except InjectedWorkerExit:
            self._crashed_after_commit = True
            raise


def crash_uow_factory(
    inner_factory: Callable[[], object],
    *,
    target: int,
) -> tuple[DataPlatformUnitOfWorkFactory, CrashAfterCommit]:
    crash = CrashAfterCommit(target)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: CrashUnitOfWork(inner_factory, crash),
    )
    return factory, crash


class CrashRawStore:
    def __init__(self, inner: LocalRawObjectStore) -> None:
        self._inner = inner
        self._crash = CrashAfterCommit(1)

    def stage(self, request: object) -> object:
        return self._inner.stage(request)  # type: ignore[arg-type]

    def commit(self, staged: object) -> object:
        committed = self._inner.commit(staged)  # type: ignore[arg-type]
        self._crash.reached()
        return committed

    def abort(self, staging_key: str) -> None:
        self._inner.abort(staging_key)

    def delete(self, object_key: str) -> None:
        self._inner.delete(object_key)


class CrashCanonicalStore:
    def __init__(self, inner: LocalCanonicalObjectStore, *, target: int) -> None:
        self._inner = inner
        self._crash = CrashAfterCommit(target)

    def stage_parquet(self, request: object) -> object:
        return self._inner.stage_parquet(request)  # type: ignore[arg-type]

    def stage_manifest(self, request: object) -> object:
        return self._inner.stage_manifest(request)  # type: ignore[arg-type]

    def commit(self, staged: object) -> object:
        committed = self._inner.commit(staged)  # type: ignore[arg-type]
        self._crash.reached()
        return committed

    def abort(self, staging_key: str) -> None:
        self._inner.abort(staging_key)


class CrashSnapshotStore:
    def __init__(self, inner: LocalSnapshotManifestStore) -> None:
        self._inner = inner
        self._crash = CrashAfterCommit(1)

    def stage(self, request: object) -> object:
        return self._inner.stage(request)  # type: ignore[arg-type]

    def commit(self, staged: object) -> object:
        committed = self._inner.commit(staged)  # type: ignore[arg-type]
        self._crash.reached()
        return committed

    def abort(self, staging_key: str) -> None:
        self._inner.abort(staging_key)


class StoredRawInputLoader:
    def __init__(
        self,
        *,
        root: Path,
        raw_object_id: str,
        object_uri: str,
    ) -> None:
        self._root = root
        self._raw_object_id = raw_object_id
        self._object_uri = object_uri

    def read_raw_object(self, ref: RawObjectInputRef) -> Sequence[bytes]:
        assert ref.raw_object_id == self._raw_object_id
        relative = self._object_uri.removeprefix("https://objects.local/")
        body = (self._root / relative).read_bytes()
        midpoint = len(body) // 2
        return (body[:midpoint], body[midpoint:])

    def read_snapshot(self, _ref: object) -> Sequence[pa.RecordBatch]:
        raise AssertionError("G3 fixture transform 不读取上游 Snapshot。")


class StaticDefinitionResolver:
    def __init__(self, definition: MaterializationDefinition) -> None:
        self._definition = definition

    def get(self, definition_id: str) -> MaterializationDefinition | None:
        return self._definition if definition_id == self._definition.id else None


class GenericGetRepository:
    def __init__(self, values: Mapping[str, object]) -> None:
        self._values = values

    def get(self, identity: str) -> object | None:
        return self._values.get(identity)


class AssetRepository:
    def __init__(self, asset: DataAsset) -> None:
        self._asset = asset

    def get(self, asset_id: str) -> DataAsset | None:
        return self._asset if asset_id == self._asset.id else None

    def get_by_key(self, asset_key: AssetKey) -> DataAsset | None:
        return self._asset if asset_key == self._asset.asset_key else None


class ContractRepository:
    def __init__(self, selected: DataContract) -> None:
        self._contract = selected

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> DataContract | None:
        if asset_key == AssetKey("cn_a_daily_bars") and version == self._contract.version:
            return self._contract
        return None

    def get_active(self, asset_key: AssetKey) -> DataContract | None:
        return self._contract if asset_key == AssetKey("cn_a_daily_bars") else None


class ReleaseRepository(GenericGetRepository):
    def get_latest_at(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        candidates = [
            cast(AssetRelease, item)
            for item in self._values.values()
            if cast(AssetRelease, item).data_asset_id == data_asset_id
            and cast(AssetRelease, item).channel is channel
            and cast(AssetRelease, item).published_at <= published_at
        ]
        return max(candidates, key=lambda item: item.generation, default=None)

    def get_latest_for_snapshot(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        snapshot_id: str,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        candidates = [
            cast(AssetRelease, item)
            for item in self._values.values()
            if cast(AssetRelease, item).data_asset_id == data_asset_id
            and cast(AssetRelease, item).channel is channel
            and cast(AssetRelease, item).snapshot_id == snapshot_id
            and cast(AssetRelease, item).published_at <= published_at
        ]
        return max(candidates, key=lambda item: item.generation, default=None)


class HeadRepository:
    def __init__(self, values: Mapping[tuple[str, ReleaseChannel], object]) -> None:
        self._values = values

    def get(self, data_asset_id: str, channel: ReleaseChannel) -> object | None:
        return self._values.get((data_asset_id, channel))


class ReceiptRepository(GenericGetRepository):
    def append(self, receipt: QueryReceipt) -> None:
        values = cast(dict[str, object], self._values)
        if receipt.id in values:
            raise AssertionError("QueryReceipt identity 重复。")
        values[receipt.id] = receipt


@dataclass
class QueryState:
    asset: DataAsset
    contract: DataContract
    run: DataRun
    release_state: ReleaseState
    receipts: dict[str, object]


class QueryUnitOfWork:
    def __init__(self, state: QueryState) -> None:
        self._state = state
        self._working_receipts: dict[str, object] = {}

    def __enter__(self) -> Self:
        release_state = self._state.release_state
        self._working_receipts = dict(self._state.receipts)
        self.data_assets = AssetRepository(self._state.asset)
        self.data_contracts = ContractRepository(self._state.contract)
        self.data_runs = GenericGetRepository({self._state.run.id: self._state.run})
        self.asset_materializations = GenericGetRepository(
            cast(Mapping[str, object], release_state.materializations)
        )
        self.canonical_partitions = GenericGetRepository(
            cast(Mapping[str, object], release_state.partitions)
        )
        self.dataset_snapshots = GenericGetRepository(
            cast(Mapping[str, object], release_state.snapshots)
        )
        self.asset_releases = ReleaseRepository(
            cast(Mapping[str, object], release_state.releases)
        )
        self.asset_release_heads = HeadRepository(
            cast(Mapping[tuple[str, ReleaseChannel], object], release_state.heads)
        )
        self.query_receipts = ReceiptRepository(self._working_receipts)
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        self._state.receipts = self._working_receipts


@dataclass(frozen=True)
class PipelineResult:
    envelope: RawEnvelope
    raw_object_id: str
    transform: MaterializationExecutionResult
    canonical: CanonicalCommitResult
    snapshot: DatasetSnapshot
    release_id: str
    query_rows: int
    receipt_id: str


class FixtureDataPlane:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.raw_root = root / "objects"
        self.raw_store = LocalRawObjectStore(self.raw_root)
        self.raw_state = RawState()
        self.canonical_factory = MemoryUnitOfWorkFactory(canonical_state())
        base_definition = self.canonical_factory.state.definitions[DEFINITION_ID]
        selected_input = replace(
            base_definition.inputs[0],
            required_schema_hash=EXPECTED_SCHEMA,
        )
        self.definition = replace(
            base_definition,
            inputs=(selected_input,),
            definition_hash=None,
        )
        self.canonical_factory.state.definitions[DEFINITION_ID] = self.definition
        self.release_state: ReleaseState | None = None
        self.query_state: QueryState | None = None
        self.signer = Ed25519QueryReceiptSigner(
            key_id="g3-fixture-query-key",
            private_key_bytes=bytes(range(32)),
        )
        self.injected_exits: list[str] = []

    @staticmethod
    def _scope() -> DataScope:
        base = request(batch()).coverage
        return DataScope(
            time_range=TimeRange(DATA_START, DATA_END),
            partitions=base.partitions,
        )

    def extract(self) -> tuple[RawEnvelope, bytes]:
        request_value: ConnectorRequest = connector_request("complete")
        envelope = FixtureConnector().fetch(request_value)
        body = b"".join(envelope.body)
        assert envelope.status is RawEnvelopeStatus.COMPLETE
        assert envelope.schema_fingerprint == EXPECTED_SCHEMA
        assert json.loads(body) == {"data": [{"x": 1}]}
        return envelope, body

    def _raw_command(self, envelope: RawEnvelope, body: bytes) -> RawExtractionWrite:
        return RawExtractionWrite(
            idempotency_key="g3:fixture:raw:1",
            extraction_event_id=EXTRACTION_EVENT_ID,
            run_id=RUN_ID,
            task_run_id=TASK_ID,
            run_partition_id=RUN_PARTITION_ID,
            event_sequence=1,
            source_id=SOURCE_ID,
            source_stream_id=STREAM_ID,
            request_fingerprint=envelope.request_fingerprint,
            request_summary=envelope.request_summary,
            source_request_id=envelope.source_request_id,
            page_cursor=envelope.pagination.request_cursor,
            requested_at=envelope.requested_at,
            responded_at=envelope.responded_at,
            source_event_at=envelope.source_event_at,
            protocol_status=envelope.protocol_status,
            completeness=ExtractionCompleteness.COMPLETE,
            row_count=envelope.row_count,
            quota_evidence={"request_units": envelope.quota.request_units},
            rate_limit_evidence={"remaining": envelope.rate_limit.remaining},
            connector_code=envelope.connector_code,
            connector_revision=envelope.connector_revision,
            body=(body[:8], body[8:]),
            media_type=envelope.media_type,
            content_encoding=envelope.content_encoding,
            retention_class=RawRetentionClass.STANDARD,
            schema_fingerprint=EXPECTED_SCHEMA,
        )

    def ingest(
        self,
        envelope: RawEnvelope,
        body: bytes,
        *,
        crash_db_commit: int | None = None,
        crash_object_commit: bool = False,
    ) -> RawIngestionResult:
        def inner_factory() -> object:
            return _FakeUnitOfWork(self.raw_state)

        uow_factory: DataPlatformUnitOfWorkFactory = cast(
            DataPlatformUnitOfWorkFactory,
            inner_factory,
        )
        if crash_db_commit is not None:
            uow_factory, _ = crash_uow_factory(
                inner_factory,
                target=crash_db_commit,
            )
        store: object = self.raw_store
        if crash_object_commit:
            store = CrashRawStore(self.raw_store)
        service = RawObjectIngestionService(
            uow_factory=uow_factory,
            object_store=store,  # type: ignore[arg-type]
            clock=lambda: NOW,
            recovery_delay=timedelta(minutes=5),
        )
        return service.ingest(self._raw_command(envelope, body))

    def transform(self, raw_result: RawIngestionResult) -> MaterializationExecutionResult:
        raw_object = raw_result.raw_object
        definition_hash = self.definition.definition_hash
        schema_hash = contract().schema_hash
        assert definition_hash is not None
        assert schema_hash is not None

        def fixture_transform(context: MaterializationContext) -> MaterializationOutput:
            document = json.loads(context.raw_inputs["daily_raw"].payloads[0])
            assert document == {"data": [{"x": 1}]}
            return MaterializationOutput(
                batches=(batch(),),
                coverage=context.scope,
                lineage=context.lineage,
                metrics={"source_rows": 1},
            )

        registry = TransformRegistry()
        registry.register(
            RegisteredTransform(
                ref=self.definition.transform_ref,
                version=self.definition.transform_version,
                code_hash=self.definition.code_hash,
                transform=fixture_transform,
            )
        )
        registry.seal()
        runner = MaterializationRunner(
            definitions=StaticDefinitionResolver(self.definition),
            inputs=StoredRawInputLoader(
                root=self.raw_root,
                raw_object_id=raw_object.id,
                object_uri=raw_object.uri,
            ),
            transforms=registry,
        )
        return runner.execute(
            MaterializationExecutionRequest(
                execution_id=EXECUTION_ID,
                asset=MaterializationAssetRef(
                    data_asset_id=ASSET_ID,
                    asset_key=AssetKey("cn_a_daily_bars"),
                ),
                contract=MaterializationContractRef(
                    data_contract_id=CONTRACT_ID,
                    version=ContractVersion(1),
                    schema_hash=schema_hash,
                ),
                definition=MaterializationDefinitionRef(
                    materialization_definition_id=DEFINITION_ID,
                    code=self.definition.code,
                    version=self.definition.version,
                    definition_hash=definition_hash,
                ),
                scope=self._scope(),
                clock=RunClock(NOW, NOW + timedelta(minutes=1)),
                raw_inputs=(
                    RawInputBinding(
                        "daily_raw",
                        (
                            RawObjectInputRef(
                                raw_object_id=raw_object.id,
                                content_hash=raw_object.sha256,
                                schema_fingerprint=EXPECTED_SCHEMA,
                                byte_size=raw_object.byte_size,
                                row_count=1,
                                media_type=raw_object.media_type,
                                content_encoding=raw_object.content_encoding,
                            ),
                        ),
                    ),
                ),
                verify_determinism=True,
            )
        )

    def canonicalize(
        self,
        raw_result: RawIngestionResult,
        transformed: MaterializationExecutionResult,
        *,
        crash_store_commit: int | None = None,
        crash_db_commit: bool = False,
    ) -> CanonicalCommitResult:
        raw_object = raw_result.raw_object
        definition_hash = self.definition.definition_hash
        assert definition_hash is not None
        command = request(
            transformed.batches[0],
            raw_id=raw_object.id,
            raw_hash=raw_object.sha256,
        )
        command = replace(
            command,
            definition=MaterializationDefinitionRef(
                materialization_definition_id=DEFINITION_ID,
                code=self.definition.code,
                version=self.definition.version,
                definition_hash=definition_hash,
            ),
            coverage=self._scope(),
            effective_time_range=TimeRange(DATA_START, DATA_END),
            known_time_range=TimeRange(DATA_START, DATA_END),
            ingested_time_range=TimeRange(DATA_START, DATA_END),
            source_provenance=(
                {
                    "source_id": SOURCE_ID,
                    "source_stream_id": STREAM_ID,
                    "raw_object_id": raw_object.id,
                    "connector_code": "fixture_http",
                    "connector_revision": 1,
                },
            ),
        )
        inner_factory: Callable[[], object] = self.canonical_factory
        selected_factory: object = self.canonical_factory
        if crash_db_commit:
            selected_factory, _ = crash_uow_factory(inner_factory, target=1)
        store: object = LocalCanonicalObjectStore(self.raw_root)
        if crash_store_commit is not None:
            store = CrashCanonicalStore(
                cast(LocalCanonicalObjectStore, store),
                target=crash_store_commit,
            )
        return CanonicalCommitService(
            uow_factory=selected_factory,  # type: ignore[arg-type]
            object_store=store,  # type: ignore[arg-type]
            check_runner=AssetCheckRunner(build_default_asset_check_registry()),
            clock=lambda: NOW,
        ).commit(command)

    def _run(self) -> DataRun:
        definition_hash = self.definition.definition_hash
        assert definition_hash is not None
        return DataRun(
            id=RUN_ID,
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            source_selection_policy_id=SOURCE_POLICY_ID,
            quality_policy_version_id=POLICY_ID,
            automation_policy_id=None,
            automation_policy_revision=None,
            firing_key=None,
            trigger_origin=TriggerOrigin.MANUAL,
            selection_mode=SelectionMode.INCREMENTAL,
            run_target=RunTarget.END_TO_END,
            scope=self._scope(),
            frozen_materializations=(
                FrozenMaterializationDefinition(
                    id=DEFINITION_ID,
                    code=self.definition.code,
                    version=self.definition.version,
                    definition_hash=definition_hash,
                ),
            ),
            frozen_source_bindings=(
                FrozenSourceBinding(
                    policy_entry_priority=1,
                    materialization_definition_id=DEFINITION_ID,
                    source_id=SOURCE_ID,
                    source_lock_version=1,
                    source_stream_id=STREAM_ID,
                    source_stream_lock_version=1,
                ),
            ),
            frozen_input_refs=(),
            idempotency_namespace="g3:fixture",
            idempotency_key="end-to-end:2026-07-29",
            request_hash=stable_hash({"g3": "fixture"}),
            parent_run_id=None,
            status=RunStatus.PUBLISHING,
            degraded=False,
            degradation_reasons=(),
            trigger_context={},
            summary={},
            error_code=None,
            error_message=None,
            requested_by="system:g3-milestone",
            created_at=NOW - timedelta(minutes=1),
            started_at=NOW,
            finished_at=None,
            lock_version=6,
        )

    def _release_uow_factory(self) -> DataPlatformUnitOfWorkFactory:
        assert self.release_state is not None
        return cast(
            DataPlatformUnitOfWorkFactory,
            lambda: ReleaseUnitOfWork(self.release_state),
        )

    def create_snapshot(
        self,
        canonical: CanonicalCommitResult,
        *,
        crash_store_commit: bool = False,
        crash_db_commit: bool = False,
    ) -> CreateDatasetSnapshotResult:
        if self.release_state is None:
            run = self._run()
            self.release_state = ReleaseState(
                runs={run.id: run},
                materializations={canonical.materialization.id: canonical.materialization},
                partitions={canonical.partition.id: canonical.partition},
                snapshots={},
                releases={},
                heads={},
            )
        base_factory = self._release_uow_factory()
        selected_factory = base_factory
        if crash_db_commit:
            selected_factory, _ = crash_uow_factory(
                cast(Callable[[], object], base_factory),
                target=1,
            )
        store: object = LocalSnapshotManifestStore(self.raw_root)
        if crash_store_commit:
            store = CrashSnapshotStore(cast(LocalSnapshotManifestStore, store))
        return DatasetSnapshotCreator(
            uow_factory=selected_factory,
            manifest_store=store,  # type: ignore[arg-type]
            clock=lambda: SNAPSHOT_AT,
        ).create(
            CreateDatasetSnapshotRequest(
                snapshot_id=SNAPSHOT_ID,
                asset_materialization_id=MATERIALIZATION_ID,
                watermark_before={"trade_date": "2026-07-28"},
                watermark_after={"trade_date": "2026-07-29"},
                as_of=DATA_END,
                creation_reason="g3_fixture_materialization_committed",
            )
        )

    def publish(
        self,
        *,
        crash_db_commit: bool = False,
    ) -> PublishAssetReleaseResult:
        base_factory = self._release_uow_factory()
        selected_factory = base_factory
        if crash_db_commit:
            selected_factory, _ = crash_uow_factory(
                cast(Callable[[], object], base_factory),
                target=1,
            )
        assert self.release_state is not None
        snapshot = self.release_state.snapshots[SNAPSHOT_ID]
        assert snapshot.manifest_hash is not None
        evaluation = FitnessEvaluation(
            data_asset_id=snapshot.data_asset_id,
            purpose=Purpose.TRADING,
            required_scope=snapshot.coverage,
            decision_time=DATA_END,
            requested_semantics={"price_basis": "raw"},
            decision=FitnessDecision.ALLOWED,
            findings=(),
            snapshot_id=snapshot.id,
            release_id=None,
            release_channel=ReleaseChannel.PRODUCTION,
            release_generation=None,
            manifest_hash=snapshot.manifest_hash,
            degraded=False,
            evaluated_at=SNAPSHOT_AT,
        )
        return AssetReleasePublisher(
            uow_factory=selected_factory,
            clock=lambda: RELEASED_AT,
        ).publish(
            PublishAssetReleaseRequest(
                release_id=RELEASE_ID,
                snapshot_id=SNAPSHOT_ID,
                channel=ReleaseChannel.PRODUCTION,
                expected_generation=0,
                expected_lock_version=0,
                publication_reason="g3_fixture_quality_gate_passed",
                requested_by="system:g3-milestone",
                approved_by="role:data-quality-approver",
                published_by="system:data-publisher",
                request_evidence={"gate": "G3"},
                fitness_evaluation=evaluation,
                production_confirmed=True,
            )
        )

    def _query_uow_factory(self) -> DataPlatformUnitOfWorkFactory:
        assert self.query_state is not None
        return cast(
            DataPlatformUnitOfWorkFactory,
            lambda: QueryUnitOfWork(self.query_state),
        )

    def query(self, *, crash_db_commit: bool = False) -> DataQueryResult:
        assert self.release_state is not None
        if self.query_state is None:
            self.query_state = QueryState(
                asset=DataAsset(
                    id=ASSET_ID,
                    asset_key=AssetKey("cn_a_daily_bars"),
                    name="G3 fixture 日 K",
                    description="G3 数据面里程碑纯 fixture 资产。",
                    domain="market_data",
                    owner="team:data-platform",
                    asset_kind=AssetKind.TIMESERIES,
                    classification=DataClassification.INTERNAL,
                    visibility=AssetVisibility.ORGANIZATION,
                    status=AssetStatus.ACTIVE,
                    created_at=NOW - timedelta(days=1),
                ),
                contract=contract(),
                run=self._run(),
                release_state=self.release_state,
                receipts={},
            )
        base_factory = self._query_uow_factory()
        selected_factory = base_factory
        if crash_db_commit:
            selected_factory, _ = crash_uow_factory(
                cast(Callable[[], object], base_factory),
                target=1,
            )
        resolver = RepositorySnapshotResolver(
            uow_factory=selected_factory,
            clock=lambda: DECISION_TIME,
        )
        locator = LocalCanonicalObjectLocator(self.raw_root)
        service = UnifiedDataQueryService(
            resolver=resolver,
            snapshot_query_port=DuckDBSnapshotQueryPort(locator=locator),
            point_in_time_query_port=DuckDBPointInTimeQueryPort(locator=locator),
            consumption_recorder=QueryConsumptionRecorder(
                uow_factory=selected_factory,
                signer=self.signer,
            ),
            clock=lambda: DECISION_TIME + timedelta(seconds=1),
        )
        return service.query(
            SnapshotQueryRequest(
                receipt_id=RECEIPT_ID,
                selector=SnapshotSelector(
                    asset_key=AssetKey("cn_a_daily_bars"),
                    channel=ReleaseChannel.PRODUCTION,
                ),
                mode=SnapshotQueryMode.SNAPSHOT,
                consumer_type="strategy_run",
                consumer_id="strategy:g3-fixture",
                purpose=Purpose.TRADING,
                scope=self._scope(),
                decision_time=DECISION_TIME,
                semantics={"price": "raw"},
                selected_fields=(
                    "instrument_id",
                    "trade_date",
                    "close",
                    "known_at",
                ),
                limit=10,
                max_scan_bytes=64 * 1024 * 1024,
            )
        )

    def run(self, *, crash_boundary: str | None = None) -> PipelineResult:
        envelope, body = self.extract()
        raw_db_targets = {
            "raw_intent_db": 1,
            "raw_object_mark_db": 2,
            "raw_finalize_db": 3,
        }
        try:
            raw_result = self.ingest(
                envelope,
                body,
                crash_db_commit=raw_db_targets.get(crash_boundary),
                crash_object_commit=crash_boundary == "raw_object_store",
            )
        except InjectedWorkerExit:
            assert crash_boundary is not None
            self.injected_exits.append(crash_boundary)
            raw_result = self.ingest(envelope, body)
        transformed = self.transform(raw_result)
        canonical_store_targets = {
            "canonical_parquet_store": 1,
            "canonical_manifest_store": 2,
        }
        try:
            canonical = self.canonicalize(
                raw_result,
                transformed,
                crash_store_commit=canonical_store_targets.get(crash_boundary),
                crash_db_commit=crash_boundary == "canonical_db",
            )
        except InjectedWorkerExit:
            assert crash_boundary is not None
            self.injected_exits.append(crash_boundary)
            canonical = self.canonicalize(raw_result, transformed)
        try:
            snapshot_result = self.create_snapshot(
                canonical,
                crash_store_commit=crash_boundary == "snapshot_manifest_store",
                crash_db_commit=crash_boundary == "snapshot_db",
            )
        except InjectedWorkerExit:
            assert crash_boundary is not None
            self.injected_exits.append(crash_boundary)
            snapshot_result = self.create_snapshot(canonical)
        try:
            release_result = self.publish(
                crash_db_commit=crash_boundary == "release_db",
            )
        except InjectedWorkerExit:
            assert crash_boundary is not None
            self.injected_exits.append(crash_boundary)
            release_result = self.publish()
        try:
            query_result = self.query(
                crash_db_commit=crash_boundary == "query_receipt_db",
            )
        except InjectedWorkerExit:
            assert crash_boundary is not None
            self.injected_exits.append(crash_boundary)
            query_result = self.query()
        return PipelineResult(
            envelope=envelope,
            raw_object_id=raw_result.raw_object.id,
            transform=transformed,
            canonical=canonical,
            snapshot=snapshot_result.snapshot,
            release_id=release_result.release.id,
            query_rows=query_result.table.num_rows,
            receipt_id=query_result.signed_receipt.receipt.id,
        )


def test_g3_stage_surface_repository_coverage_and_static_boundaries() -> None:
    assert G3_APPLICATION_SURFACE <= set(data_application.__all__)
    assert all(hasattr(data_application, name) for name in G3_APPLICATION_SURFACE)
    assert G3_INFRASTRUCTURE_SURFACE <= set(data_infrastructure.__all__)
    assert all(hasattr(data_infrastructure, name) for name in G3_INFRASTRUCTURE_SURFACE)
    assert len(REPOSITORY_BINDINGS) == 36
    assert G3_REPOSITORY_BINDINGS <= set(REPOSITORY_BINDINGS)

    forbidden_edges: list[str] = []
    target_api_composition = {
        APP_ROOT / "api/v1/data_platform.py",
        APP_ROOT / "api/dependencies/data_platform.py",
    }
    for root in (APP_ROOT / "api", APP_ROOT / "workers"):
        for path in sorted(root.rglob("*.py")):
            if (
                path.is_relative_to(APP_ROOT / "workers/data")
                or path in target_api_composition
            ):
                continue
            modules = imported_modules(
                path,
                path.read_text(encoding="utf-8"),
            )
            forbidden_edges.extend(
                f"{path.relative_to(API_ROOT)} -> {module}"
                for module in sorted(modules)
                if module == "app.application.data"
                or module.startswith("app.application.data.")
                or module == "app.infrastructure.data"
                or module.startswith("app.infrastructure.data.")
            )
    assert forbidden_edges == []

    incomplete_markers: list[str] = []
    for root in (
        APP_ROOT / "application/data",
        APP_ROOT / "infrastructure/data",
        APP_ROOT / "workers/data",
    ):
        for path in sorted(root.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            for marker in ("TODO", "FIXME", "NotImplementedError"):
                if marker in source:
                    incomplete_markers.append(f"{path.relative_to(API_ROOT)}: {marker}")
    assert incomplete_markers == []


def test_g3_has_exact_migration_ownership_and_metadata_tables() -> None:
    previous = G3_FOUNDATION_REVISION
    for revision, expected_tables in G3_TABLES_BY_REVISION.items():
        paths = list((API_ROOT / "alembic/versions").glob(f"{revision}_*.py"))
        assert len(paths) == 1
        path = paths[0]
        assert _assigned_string(path, "revision") == revision
        assert _assigned_string(path, "down_revision") == previous
        assert _created_tables(path) == expected_tables
        previous = revision
    assert previous == G3_HEAD_REVISION
    assert G3_TABLES <= {
        table.name for table in DataPlatformBase.metadata.tables.values()
    }


def test_sqlite_g3_schema_round_trip_matches_metadata(tmp_path: Path) -> None:
    database_path = tmp_path / "g3-milestone.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        inspector = sa.inspect(engine)
        assert G3_TABLES <= set(inspector.get_table_names())
        metadata_by_name = {
            table.name: table for table in DataPlatformBase.metadata.tables.values()
        }
        for table_name in G3_TABLES:
            actual = tuple(
                item["name"] for item in inspector.get_columns(table_name)
            )
            expected = tuple(metadata_by_name[table_name].columns.keys())
            assert actual == expected
        with engine.connect() as connection:
            revision = connection.scalar(
                sa.text("SELECT version_num FROM alembic_version")
            )
        assert revision == CURRENT_HEAD_REVISION
    finally:
        engine.dispose()

    downgrade = run_alembic(
        database_url,
        "downgrade",
        G3_FOUNDATION_REVISION,
    )
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        assert not G3_TABLES & set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()

    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        assert G3_TABLES <= set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_pure_fixture_extract_to_query_vertical_slice(tmp_path: Path) -> None:
    pipeline = FixtureDataPlane(tmp_path)
    result = pipeline.run()

    assert result.envelope.status is RawEnvelopeStatus.COMPLETE
    assert result.transform.metrics.determinism_verified is True
    assert result.transform.metrics.output_row_count == 2
    assert result.canonical.decision.blocked is False
    assert result.canonical.partition.inputs == (
        CanonicalInputRef(
            kind=CanonicalInputKind.RAW_OBJECT,
            object_id=result.raw_object_id,
            content_hash=result.canonical.partition.inputs[0].content_hash,
        ),
    )
    assert result.snapshot.canonical_partition_ids == (PARTITION_ID,)
    assert result.release_id == RELEASE_ID
    assert result.query_rows == 2
    assert result.receipt_id == RECEIPT_ID
    assert pipeline.injected_exits == []
    assert pipeline.query_state is not None
    receipt = pipeline.query_state.receipts[RECEIPT_ID]
    assert isinstance(receipt, QueryReceipt)
    assert receipt.snapshot_id == SNAPSHOT_ID
    assert receipt.release_id == RELEASE_ID
    assert not tuple((pipeline.raw_root / ".staging").iterdir())


@pytest.mark.parametrize(
    "boundary",
    (
        "raw_intent_db",
        "raw_object_store",
        "raw_object_mark_db",
        "raw_finalize_db",
        "canonical_parquet_store",
        "canonical_manifest_store",
        "canonical_db",
        "snapshot_manifest_store",
        "snapshot_db",
        "release_db",
        "query_receipt_db",
    ),
)
def test_worker_exit_after_every_durable_commit_resumes_exactly_once(
    tmp_path: Path,
    boundary: str,
) -> None:
    pipeline = FixtureDataPlane(tmp_path / boundary)
    result = pipeline.run(crash_boundary=boundary)

    assert pipeline.injected_exits == [boundary]
    assert result.query_rows == 2
    assert len(pipeline.raw_state.raw) == 1
    assert len(pipeline.raw_state.events) == 1
    assert len(pipeline.canonical_factory.state.partitions) == 1
    assert len(pipeline.canonical_factory.state.check_results) == 2
    assert pipeline.release_state is not None
    assert len(pipeline.release_state.snapshots) == 1
    assert len(pipeline.release_state.releases) == 1
    assert pipeline.query_state is not None
    assert len(pipeline.query_state.receipts) == 1
    assert not tuple((pipeline.raw_root / ".staging").iterdir())
