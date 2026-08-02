from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Self, cast

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.application.data import (
    AssetExportFormat,
    AssetExportPolicyError,
    AssetExportRequest,
    AssetHealthProjector,
    AuditedAssetExporter,
    ContextualFitnessEvaluator,
    DataQueryResult,
    FitnessEvaluationRequest,
    ProductionDataBlockedError,
    QueryConsumptionRecorder,
    QueryExecutionError,
    QueryPolicyError,
    RepositorySnapshotResolver,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotResolutionError,
    SnapshotSelector,
    StrictProductionDataGate,
    UnifiedDataQueryService,
)
from app.application.data.contract_preflight import arrow_schema_hash
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    AssetHealthStatus,
    AssetKey,
    AssetKind,
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    AssetReleaseHead,
    AssetStatus,
    AssetVisibility,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    ConnectorCode,
    ContentHash,
    ContractVersion,
    CredentialRef,
    DataAsset,
    DataClassification,
    DataContract,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DefinitionCode,
    DefinitionStatus,
    FitnessDecision,
    PartitionKey,
    Purpose,
    QueryReceipt,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
    Source,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
    SourceStream,
    StreamKey,
    TimeRange,
    TriggerOrigin,
)
from app.domain.data.runs import (
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
)
from app.infrastructure.data import (
    DuckDBPointInTimeQueryPort,
    DuckDBSnapshotQueryPort,
    Ed25519QueryReceiptSigner,
    Ed25519QueryReceiptVerifier,
    LocalAssetExportStore,
    LocalCanonicalObjectLocator,
)

NOW = datetime(2026, 7, 29, tzinfo=UTC)
SNAPSHOT_AS_OF = datetime(2026, 7, 31, tzinfo=UTC)
RELEASED_AT = SNAPSHOT_AS_OF + timedelta(minutes=2)
DECISION_TIME = RELEASED_AT + timedelta(hours=1)
FUTURE_RELEASED_AT = RELEASED_AT + timedelta(days=1)
ASSET_ID = "11000000-0000-0000-0000-000000000001"
CONTRACT_ID = "12000000-0000-0000-0000-000000000001"
DEFINITION_ID = "13000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "14000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "15000000-0000-0000-0000-000000000001"
RUN_ID = "16000000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "17000000-0000-0000-0000-000000000001"
PARTITION_ID = "18000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "19000000-0000-0000-0000-000000000001"
TASK_ID = "1a000000-0000-0000-0000-000000000001"
RAW_ID = "1b000000-0000-0000-0000-000000000001"
SOURCE_ID = "1c000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "1d000000-0000-0000-0000-000000000001"
STREAM_DEFINITION_ID = "1e000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "1f000000-0000-0000-0000-000000000001"
RESEARCH_RELEASE_ID = "20000000-0000-0000-0000-000000000001"
FUTURE_RESEARCH_RELEASE_ID = "20000000-0000-0000-0000-000000000002"
PRODUCTION_RELEASE_ID = "21000000-0000-0000-0000-000000000001"
RECEIPT_ID = "22000000-0000-0000-0000-000000000001"
EXPORT_ID = "23000000-0000-0000-0000-000000000001"
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)
PARTITION_KEY = PartitionKey({"market": "CN", "trade_date": "2026-07"})


def _scope(
    *,
    start: datetime = NOW,
    end: datetime = SNAPSHOT_AS_OF,
    entity_ids: tuple[str, ...] = (),
) -> DataScope:
    return DataScope(
        time_range=TimeRange(start, end),
        partitions=(PARTITION_KEY,),
        entity_ids=entity_ids,
    )


def _asset() -> DataAsset:
    return DataAsset(
        id=ASSET_ID,
        asset_key=AssetKey("cn_daily_bars"),
        name="A 股日 K",
        description="测试资产",
        domain="market_data",
        owner="team:data",
        asset_kind=AssetKind.TIMESERIES,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=NOW - timedelta(days=30),
    )


def _contract() -> DataContract:
    fields = (
        {
            "name": "instrument_id",
            "type": "string",
            "unit": None,
            "nullable": False,
            "description": "永久证券标识",
        },
        {
            "name": "trade_date",
            "type": "date",
            "unit": None,
            "nullable": False,
            "description": "交易日期",
        },
        {
            "name": "close",
            "type": "float64",
            "unit": "CNY",
            "nullable": False,
            "description": "收盘价",
        },
        {
            "name": "known_at",
            "type": "datetime",
            "unit": None,
            "nullable": False,
            "description": "可知时间",
        },
        {
            "name": "ingested_at",
            "type": "datetime",
            "unit": None,
            "nullable": False,
            "description": "入库时间",
        },
    )
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=DefinitionStatus.ACTIVE,
        schema_definition={"fields": fields},
        primary_key=("instrument_id", "trade_date", "known_at"),
        entity_keys=("instrument_id",),
        grain={"description": "每证券交易日的可修订记录"},
        partition_spec={"fields": ["trade_date"]},
        sort_spec={"fields": ["instrument_id", "trade_date", "known_at"]},
        effective_time_field="trade_date",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={"close": "CNY"},
        normalization_semantics={"price": "raw"},
        contract_constraints={},
        freshness_policy={"max_lag": "P2D"},
        retention_policy={},
        storage_policy={"format": "parquet"},
        preview_policy={"max_rows": 2},
        access_policy={
            "purposes": (
                "research",
                "backtest",
                "risk",
                "performance",
                "trading",
            )
        },
        default_quality_policy_version_id=QUALITY_POLICY_ID,
        compatibility=None,
        created_by="system:test",
        published_at=NOW - timedelta(days=20),
        created_at=NOW - timedelta(days=20),
    )


def _table() -> pa.Table:
    schema = pa.schema(
        (
            pa.field("instrument_id", pa.string(), nullable=False),
            pa.field("trade_date", pa.date32(), nullable=False),
            pa.field("close", pa.float64(), nullable=False),
            pa.field("known_at", pa.timestamp("us", tz="UTC"), nullable=False),
            pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
        )
    )
    return pa.Table.from_arrays(
        (
            pa.array(("000001.SZ", "000001.SZ", "000002.SZ", "000001.SZ")),
            pa.array(
                (
                    date(2026, 7, 29),
                    date(2026, 7, 29),
                    date(2026, 7, 29),
                    date(2026, 7, 30),
                ),
                type=pa.date32(),
            ),
            pa.array((10.0, 11.0, 20.0, 12.0)),
            pa.array(
                (
                    NOW + timedelta(hours=10),
                    NOW + timedelta(hours=12),
                    NOW + timedelta(hours=11),
                    NOW + timedelta(days=1, hours=10),
                ),
                type=pa.timestamp("us", tz="UTC"),
            ),
            pa.array(
                (
                    NOW + timedelta(hours=10, minutes=1),
                    NOW + timedelta(hours=12, minutes=1),
                    NOW + timedelta(hours=11, minutes=1),
                    NOW + timedelta(days=1, hours=10, minutes=1),
                ),
                type=pa.timestamp("us", tz="UTC"),
            ),
        ),
        schema=schema,
    )


def _source(*, enabled: bool = True) -> Source:
    return Source(
        id=SOURCE_ID,
        connector_code=ConnectorCode("tushare"),
        connector_revision=1,
        source_key=SourceKey("tushare_primary"),
        name="TuShare 主来源",
        environment=SourceEnvironment.PRODUCTION,
        credential_ref=CredentialRef("vault://data/tushare"),
        config={},
        enabled=enabled,
        health_status=SourceHealthStatus.HEALTHY,
        last_checked_at=SNAPSHOT_AS_OF,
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
        last_schema_probe_at=SNAPSHOT_AS_OF,
        lock_version=1,
    )


def _run(contract: DataContract) -> DataRun:
    assert contract.definition_hash is not None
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
                version=1,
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
        status=RunStatus.SUCCEEDED,
        degraded=False,
        degradation_reasons=(),
        trigger_context={},
        summary={},
        error_code=None,
        error_message=None,
        requested_by="user:operator",
        created_at=NOW - timedelta(days=1),
        started_at=NOW - timedelta(days=1) + timedelta(seconds=1),
        finished_at=SNAPSHOT_AS_OF,
        lock_version=6,
    )


def _materialization(schema_hash: ContentHash, byte_size: int) -> AssetMaterialization:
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
        partition_manifest_hash=HASH_B,
        row_count=4,
        byte_count=byte_size,
        file_count=1,
        schema_hash=schema_hash,
        input_hash=HASH_A,
        final_check_summary={"blocked": False, "decision": "allow"},
        created_at=NOW - timedelta(days=1),
        finalized_at=SNAPSHOT_AS_OF,
        lock_version=4,
    )


def _partition(
    contract: DataContract,
    *,
    file_hash: ContentHash,
    schema_hash: ContentHash,
    byte_size: int,
) -> CanonicalPartition:
    assert contract.definition_hash is not None
    return CanonicalPartition(
        id=PARTITION_ID,
        asset_materialization_id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        run_partition_id=RUN_PARTITION_ID,
        created_by_task_run_id=TASK_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=1,
        data_contract_hash=contract.definition_hash,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=1,
        materialization_definition_hash=HASH_B,
        transform_code_hash=HASH_A,
        inputs=(
            CanonicalInputRef(
                kind=CanonicalInputKind.RAW_OBJECT,
                object_id=RAW_ID,
                content_hash=HASH_A,
            ),
        ),
        partition_key=PARTITION_KEY,
        coverage=_scope(),
        statistics={"row_count": 4},
        arrow_schema_hash=schema_hash,
        file_hash=file_hash,
        object_uri="https://objects.local/canonical/part.parquet",
        row_count=4,
        byte_size=byte_size,
        effective_time_range=_scope().time_range,
        known_time_range=TimeRange(NOW, SNAPSHOT_AS_OF),
        ingested_time_range=TimeRange(NOW, SNAPSHOT_AS_OF),
        source_provenance=(
            {
                "source_id": SOURCE_ID,
                "source_stream_id": SOURCE_STREAM_ID,
                "connector_code": "tushare",
                "connector_revision": 1,
            },
        ),
        quality_summary={"blocked": False, "decision": "allow"},
        created_at=SNAPSHOT_AS_OF,
    )


def _snapshot(
    contract: DataContract,
    partition: CanonicalPartition,
    *,
    degraded: bool = False,
) -> DatasetSnapshot:
    assert contract.definition_hash is not None
    return DatasetSnapshot(
        id=SNAPSHOT_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=1,
        data_contract_hash=contract.definition_hash,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=1,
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
        known_time_range=TimeRange(NOW, SNAPSHOT_AS_OF),
        ingested_time_range=TimeRange(NOW, SNAPSHOT_AS_OF),
        row_count=4,
        byte_count=partition.byte_size,
        file_count=1,
        schema_hash=partition.arrow_schema_hash,
        input_snapshot_refs=(),
        source_provenance=partition.source_provenance,
        watermark_before={"trade_date": "2026-07-28"},
        watermark_after={"trade_date": "2026-07-30"},
        quality_summary={"blocked": False, "decision": "allow"},
        degraded=degraded,
        degradation_reasons=("备用来源",) if degraded else (),
        fallback_details={"source": "backup"} if degraded else {},
        as_of=SNAPSHOT_AS_OF,
        creation_reason="materialization_committed",
        manifest_uri="https://objects.local/snapshots/manifest.json",
        created_at=SNAPSHOT_AS_OF + timedelta(minutes=1),
    )


def _release(
    *,
    release_id: str,
    channel: ReleaseChannel,
    generation: int,
    published_at: datetime,
    previous: AssetRelease | None = None,
) -> AssetRelease:
    return AssetRelease(
        id=release_id,
        data_asset_id=ASSET_ID,
        snapshot_id=SNAPSHOT_ID,
        channel=channel,
        generation=generation,
        previous_release_id=None if previous is None else previous.id,
        previous_generation=None if previous is None else previous.generation,
        publication_reason="quality_gate_passed",
        fitness_evidence={"blocked": False, "decision": "allowed"},
        requested_by="user:operator",
        approved_by="role:data-quality-approver",
        published_by="system:data-publisher",
        published_at=published_at,
    )


class _Assets:
    def __init__(self, asset: DataAsset) -> None:
        self.asset = asset

    def get(self, asset_id: str) -> DataAsset | None:
        return self.asset if asset_id == self.asset.id else None

    def get_by_key(self, asset_key: AssetKey) -> DataAsset | None:
        return self.asset if asset_key == self.asset.asset_key else None


class _Contracts:
    def __init__(self, contract: DataContract) -> None:
        self.contract = contract

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> DataContract | None:
        if asset_key == AssetKey("cn_daily_bars") and version == self.contract.version:
            return self.contract
        return None

    def get_active(self, asset_key: AssetKey) -> DataContract | None:
        return self.contract if asset_key == AssetKey("cn_daily_bars") else None


class _Get:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    def get(self, identity: str) -> object | None:
        return self.values.get(identity)


class _Runs(_Get):
    def list_for_asset(self, data_asset_id: str, *, limit: int) -> tuple[DataRun, ...]:
        return tuple(
            cast(DataRun, value)
            for value in self.values.values()
            if cast(DataRun, value).data_asset_id == data_asset_id
        )[:limit]


class _Definitions:
    def list_active_for_contract(self, data_contract_id: str) -> tuple[object, ...]:
        return (object(),) if data_contract_id == CONTRACT_ID else ()


class _Releases(_Get):
    def get_latest_at(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        matches = [
            cast(AssetRelease, value)
            for value in self.values.values()
            if cast(AssetRelease, value).data_asset_id == data_asset_id
            and cast(AssetRelease, value).channel is channel
            and cast(AssetRelease, value).published_at <= published_at
        ]
        return max(matches, key=lambda item: item.generation, default=None)

    def get_latest_for_snapshot(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        snapshot_id: str,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        matches = [
            cast(AssetRelease, value)
            for value in self.values.values()
            if cast(AssetRelease, value).data_asset_id == data_asset_id
            and cast(AssetRelease, value).channel is channel
            and cast(AssetRelease, value).snapshot_id == snapshot_id
            and cast(AssetRelease, value).published_at <= published_at
        ]
        return max(matches, key=lambda item: item.generation, default=None)


class _Receipts(_Get):
    def append(self, receipt: QueryReceipt) -> None:
        if receipt.id in self.values:
            raise AssertionError("duplicate receipt")
        self.values[receipt.id] = receipt


@dataclass
class _State:
    asset: DataAsset
    contract: DataContract
    run: DataRun
    materialization: AssetMaterialization
    partition: CanonicalPartition
    snapshot: DatasetSnapshot
    releases: dict[str, AssetRelease]
    heads: dict[tuple[str, ReleaseChannel], AssetReleaseHead]
    source: Source
    stream: SourceStream
    receipts: dict[str, object]


class _Heads:
    def __init__(self, values: dict[tuple[str, ReleaseChannel], AssetReleaseHead]) -> None:
        self.values = values

    def get(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
    ) -> AssetReleaseHead | None:
        return self.values.get((data_asset_id, channel))


class _Uow:
    def __init__(self, state: _State) -> None:
        self._state = state

    def __enter__(self) -> Self:
        self.data_assets = _Assets(self._state.asset)
        self.data_contracts = _Contracts(self._state.contract)
        self.materialization_definitions = _Definitions()
        self.data_runs = _Runs({RUN_ID: self._state.run})
        self.asset_materializations = _Get({MATERIALIZATION_ID: self._state.materialization})
        self.canonical_partitions = _Get({PARTITION_ID: self._state.partition})
        self.dataset_snapshots = _Get({SNAPSHOT_ID: self._state.snapshot})
        self.asset_releases = _Releases(cast(dict[str, object], self._state.releases))
        self.asset_release_heads = _Heads(self._state.heads)
        self.sources = _Get({SOURCE_ID: self._state.source})
        self.source_streams = _Get({SOURCE_STREAM_ID: self._state.stream})
        self.query_receipts = _Receipts(self._state.receipts)
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        return None


@dataclass
class _Kernel:
    root: Path
    parquet_path: Path
    state: _State
    resolver: RepositorySnapshotResolver
    snapshot_port: DuckDBSnapshotQueryPort
    pit_port: DuckDBPointInTimeQueryPort
    signer: Ed25519QueryReceiptSigner

    def query_service(
        self, *, completed_at: datetime = DECISION_TIME + timedelta(minutes=1)
    ) -> UnifiedDataQueryService:
        recorder = QueryConsumptionRecorder(
            uow_factory=_uow_factory(self.state),
            signer=self.signer,
        )
        return UnifiedDataQueryService(
            resolver=self.resolver,
            snapshot_query_port=self.snapshot_port,
            point_in_time_query_port=self.pit_port,
            consumption_recorder=recorder,
            clock=lambda: completed_at,
        )


def _uow_factory(state: _State) -> DataPlatformUnitOfWorkFactory:
    return cast(DataPlatformUnitOfWorkFactory, lambda: _Uow(state))


@pytest.fixture
def kernel(tmp_path: Path) -> _Kernel:
    root = tmp_path / "canonical"
    parquet_path = root / "canonical" / "part.parquet"
    parquet_path.parent.mkdir(parents=True)
    table = _table()
    pq.write_table(
        table,
        parquet_path,
        compression="zstd",
        use_dictionary=False,
        version="2.6",
    )
    body = parquet_path.read_bytes()
    file_hash = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")
    schema_hash = arrow_schema_hash(table.schema)
    contract = _contract()
    partition = _partition(
        contract,
        file_hash=file_hash,
        schema_hash=schema_hash,
        byte_size=len(body),
    )
    snapshot = _snapshot(contract, partition)
    research = _release(
        release_id=RESEARCH_RELEASE_ID,
        channel=ReleaseChannel.RESEARCH,
        generation=1,
        published_at=RELEASED_AT,
    )
    future_research = _release(
        release_id=FUTURE_RESEARCH_RELEASE_ID,
        channel=ReleaseChannel.RESEARCH,
        generation=2,
        published_at=FUTURE_RELEASED_AT,
        previous=research,
    )
    production = _release(
        release_id=PRODUCTION_RELEASE_ID,
        channel=ReleaseChannel.PRODUCTION,
        generation=1,
        published_at=RELEASED_AT,
    )
    state = _State(
        asset=_asset(),
        contract=contract,
        run=_run(contract),
        materialization=_materialization(schema_hash, len(body)),
        partition=partition,
        snapshot=snapshot,
        releases={
            research.id: research,
            future_research.id: future_research,
            production.id: production,
        },
        heads={
            (ASSET_ID, ReleaseChannel.RESEARCH): AssetReleaseHead.initialize(research).advance(
                future_research
            ),
            (ASSET_ID, ReleaseChannel.PRODUCTION): AssetReleaseHead.initialize(production),
        },
        source=_source(),
        stream=_source_stream(),
        receipts={},
    )
    locator = LocalCanonicalObjectLocator(root)
    signer = Ed25519QueryReceiptSigner(
        key_id="data-query-test-2026",
        private_key_bytes=bytes(range(32)),
    )
    return _Kernel(
        root=root,
        parquet_path=parquet_path,
        state=state,
        resolver=RepositorySnapshotResolver(
            uow_factory=_uow_factory(state),
            clock=lambda: DECISION_TIME,
        ),
        snapshot_port=DuckDBSnapshotQueryPort(locator=locator),
        pit_port=DuckDBPointInTimeQueryPort(locator=locator),
        signer=signer,
    )


def _query_request(
    *,
    mode: SnapshotQueryMode = SnapshotQueryMode.SNAPSHOT,
    receipt_id: str = RECEIPT_ID,
    channel: ReleaseChannel = ReleaseChannel.RESEARCH,
    purpose: Purpose = Purpose.RESEARCH,
    scope: DataScope | None = None,
    fields: tuple[str, ...] = (
        "instrument_id",
        "trade_date",
        "close",
        "known_at",
    ),
    limit: int = 10,
    max_scan_bytes: int = 1024 * 1024 * 1024,
) -> SnapshotQueryRequest:
    return SnapshotQueryRequest(
        receipt_id=receipt_id,
        selector=SnapshotSelector(
            asset_key=AssetKey("cn_daily_bars"),
            channel=channel,
        ),
        mode=mode,
        consumer_type="research_run",
        consumer_id="research:run-20260731",
        purpose=purpose,
        scope=scope or _scope(entity_ids=("000001.SZ",)),
        decision_time=DECISION_TIME,
        semantics={"price": "raw"},
        selected_fields=fields,
        limit=limit,
        max_scan_bytes=max_scan_bytes,
    )


def test_resolver_freezes_latest_release_visible_at_decision_time(
    kernel: _Kernel,
) -> None:
    resolved = kernel.resolver.resolve(
        SnapshotSelector(
            asset_key=AssetKey("cn_daily_bars"),
            channel=ReleaseChannel.RESEARCH,
        ),
        decision_time=DECISION_TIME,
    )
    explicit = kernel.resolver.resolve(
        SnapshotSelector(
            asset_key=AssetKey("cn_daily_bars"),
            channel=ReleaseChannel.RESEARCH,
            snapshot_id=SNAPSHOT_ID,
        ),
        decision_time=DECISION_TIME,
    )

    assert resolved.release.id == RESEARCH_RELEASE_ID
    assert explicit.release.id == RESEARCH_RELEASE_ID
    assert (
        kernel.state.heads[(ASSET_ID, ReleaseChannel.RESEARCH)].asset_release_id
        == FUTURE_RESEARCH_RELEASE_ID
    )


def test_resolver_rejects_future_release_and_partition_drift(kernel: _Kernel) -> None:
    with pytest.raises(SnapshotResolutionError, match="decision_time"):
        kernel.resolver.resolve(
            SnapshotSelector(
                asset_key=AssetKey("cn_daily_bars"),
                release_id=FUTURE_RESEARCH_RELEASE_ID,
            ),
            decision_time=DECISION_TIME,
        )

    kernel.state.materialization = replace(
        kernel.state.materialization,
        row_count=5,
    )
    with pytest.raises(SnapshotResolutionError, match="分区统计"):
        kernel.resolver.resolve(
            SnapshotSelector(
                asset_key=AssetKey("cn_daily_bars"),
                channel=ReleaseChannel.RESEARCH,
            ),
            decision_time=DECISION_TIME,
        )


def test_duckdb_snapshot_query_is_bounded_and_records_fixed_receipt(
    kernel: _Kernel,
) -> None:
    result = kernel.query_service().query(_query_request(limit=2))

    assert result.table.num_rows == 2
    assert result.signed_receipt.receipt.result_truncated is True
    assert result.version.release_id == RESEARCH_RELEASE_ID
    assert result.version.snapshot_id == SNAPSHOT_ID
    assert result.signed_receipt.receipt.release_id == RESEARCH_RELEASE_ID
    assert result.signed_receipt.receipt.scope.entity_ids == ("000001.SZ",)
    assert set(kernel.state.receipts) == {RECEIPT_ID}
    assert kernel.signer.verify(result.signed_receipt) is True


def test_point_in_time_query_collapses_to_latest_known_revision(
    kernel: _Kernel,
) -> None:
    result = kernel.query_service().query(_query_request(mode=SnapshotQueryMode.POINT_IN_TIME))

    assert result.table.num_rows == 2
    assert result.table.column("close").to_pylist() == [11.0, 12.0]
    assert result.signed_receipt.receipt.result_truncated is False
    assert result.signed_receipt.receipt.semantics["query_mode"] == "point_in_time"


def test_query_rejects_unknown_fields_scan_overrun_and_wrong_channel(
    kernel: _Kernel,
) -> None:
    with pytest.raises(QueryPolicyError, match="DataContract"):
        kernel.query_service().query(_query_request(fields=("provider_payload",)))

    with pytest.raises(QueryPolicyError, match="扫描"):
        kernel.query_service().query(
            _query_request(max_scan_bytes=kernel.state.partition.byte_size - 1)
        )

    with pytest.raises(QueryPolicyError, match="production"):
        kernel.query_service().query(_query_request(purpose=Purpose.TRADING))


def test_query_detects_partition_file_tampering(kernel: _Kernel) -> None:
    kernel.parquet_path.write_bytes(kernel.parquet_path.read_bytes() + b"tampered")

    with pytest.raises(QueryExecutionError, match="byte_size"):
        kernel.query_service().query(_query_request())


def test_contextual_fitness_and_production_gate(kernel: _Kernel) -> None:
    evaluator = ContextualFitnessEvaluator(
        resolver=kernel.resolver,
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    evaluation = evaluator.evaluate(
        FitnessEvaluationRequest(
            asset_key=AssetKey("cn_daily_bars"),
            purpose=Purpose.TRADING,
            required_scope=_scope(entity_ids=("000001.SZ",)),
            decision_time=DECISION_TIME,
            requested_semantics={"price": "raw"},
        )
    )

    assert evaluation.decision is FitnessDecision.ALLOWED
    assert evaluation.release_id == PRODUCTION_RELEASE_ID
    assert evaluation.evaluation_hash is not None
    assert StrictProductionDataGate().require(evaluation) == evaluation

    blocked = evaluator.evaluate(
        FitnessEvaluationRequest(
            asset_key=AssetKey("cn_daily_bars"),
            purpose=Purpose.TRADING,
            required_scope=_scope(entity_ids=("000001.SZ",)),
            decision_time=DECISION_TIME,
            requested_semantics={"price": "qfq"},
        )
    )
    assert blocked.decision is FitnessDecision.BLOCKED
    assert {item.code for item in blocked.findings} == {"semantics_not_supported"}


def test_research_degraded_is_review_but_production_is_blocked(
    kernel: _Kernel,
) -> None:
    kernel.state.snapshot = _snapshot(
        kernel.state.contract,
        kernel.state.partition,
        degraded=True,
    )
    evaluator = ContextualFitnessEvaluator(
        resolver=kernel.resolver,
        clock=lambda: DECISION_TIME + timedelta(minutes=1),
    )
    research = evaluator.evaluate(
        FitnessEvaluationRequest(
            asset_key=AssetKey("cn_daily_bars"),
            purpose=Purpose.RESEARCH,
            required_scope=_scope(),
            decision_time=DECISION_TIME,
            requested_semantics={"price": "raw"},
        )
    )
    production = evaluator.evaluate(
        FitnessEvaluationRequest(
            asset_key=AssetKey("cn_daily_bars"),
            purpose=Purpose.RISK,
            required_scope=_scope(),
            decision_time=DECISION_TIME,
            requested_semantics={"price": "raw"},
        )
    )

    assert research.decision is FitnessDecision.REVIEW
    assert production.decision is FitnessDecision.BLOCKED
    with pytest.raises(ProductionDataBlockedError):
        StrictProductionDataGate().require(research)
    with pytest.raises(ProductionDataBlockedError):
        StrictProductionDataGate().require(production)


def test_asset_health_has_exactly_seven_facets_and_aggregates_failure(
    kernel: _Kernel,
) -> None:
    projector = AssetHealthProjector(uow_factory=_uow_factory(kernel.state))
    healthy = projector.project(
        asset_key=AssetKey("cn_daily_bars"),
        release_channel=ReleaseChannel.PRODUCTION,
        required_scope=_scope(),
        evaluated_at=DECISION_TIME,
    )

    assert healthy.status is AssetHealthStatus.HEALTHY
    assert {facet.code for facet in healthy.facets} == {
        "contract",
        "source",
        "freshness",
        "coverage",
        "quality",
        "release",
        "pipeline",
    }

    kernel.state.source = replace(
        _source(),
        health_status=SourceHealthStatus.UNHEALTHY,
    )
    unhealthy = projector.project(
        asset_key=AssetKey("cn_daily_bars"),
        release_channel=ReleaseChannel.PRODUCTION,
        required_scope=_scope(),
        evaluated_at=DECISION_TIME,
    )
    assert unhealthy.status is AssetHealthStatus.UNHEALTHY
    assert (
        next(facet for facet in unhealthy.facets if facet.code == "source").status
        is AssetHealthStatus.UNHEALTHY
    )


def test_audited_export_binds_signature_and_is_immutable(
    kernel: _Kernel,
    tmp_path: Path,
) -> None:
    query_result = kernel.query_service().query(_query_request())
    verifier = Ed25519QueryReceiptVerifier(
        key_id="data-query-test-2026",
        public_key_bytes=kernel.signer.public_key_bytes(),
    )
    exporter = AuditedAssetExporter(
        store=LocalAssetExportStore(tmp_path / "exports"),
        signature_verifier=verifier,
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )
    request = AssetExportRequest(
        export_id=EXPORT_ID,
        query_result=query_result,
        format=AssetExportFormat.PARQUET,
        requested_by="user:researcher",
        reason="approved_research_export",
        expires_at=DECISION_TIME + timedelta(days=1),
    )

    first = exporter.export(request)
    replay = exporter.export(request)

    assert first.reused is False
    assert replay.reused is True
    assert first.artifact_hash == replay.artifact_hash
    assert first.receipt_hash == query_result.signed_receipt.receipt.receipt_hash
    assert (tmp_path / "exports" / "exports" / SNAPSHOT_ID / EXPORT_ID / "data.parquet").is_file()
    assert (tmp_path / "exports" / "exports" / SNAPSHOT_ID / EXPORT_ID / "manifest.json").is_file()

    tampered = replace(
        query_result,
        table=query_result.table.slice(0, 1),
    )
    with pytest.raises(AssetExportPolicyError, match="不一致"):
        exporter.export(replace(request, query_result=cast(DataQueryResult, tampered)))


def test_static_boundary_has_no_legacy_query_or_arbitrary_sql() -> None:
    api_root = Path(__file__).resolve().parents[1]
    sources = "\n".join(
        (api_root / path).read_text()
        for path in (
            "app/application/data/querying.py",
            "app/application/data/fitness.py",
            "app/application/data/exports.py",
            "app/infrastructure/data/duckdb_query_port.py",
            "app/infrastructure/data/export_store.py",
        )
    )

    assert "app.application.data_products" not in sources
    assert "app.models" not in sources
    assert "DataProductSpec" not in sources
    assert "legacy_hot_projection" not in sources
    assert "request.sql" not in sources
    assert "execute(request" not in sources
