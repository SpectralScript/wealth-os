from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from test_migrations import run_alembic

from app.application.data import (
    CalendarRangePartitionPlanner,
    CanonicalDisposition,
    CanonicalParquetStageRequest,
    DataConcurrencyError,
    RecordSourceReplicaCoverageRequest,
    SingleScopePartitionPlanner,
    SnapshotSelector,
    SourceReplicaCoverageLookup,
    SourceReplicaCoverageService,
    SourceReplicaReplayError,
    SourceReplicaReplayResolver,
    SourceReplicaStorageError,
)
from app.application.data.fixed_partition_planning import plan_fixed_partition_demand
from app.domain.data import (
    AssetDefinition,
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    CapabilityCode,
    ContentHash,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DataLayer,
    DataScope,
    DefinitionCode,
    DefinitionStatus,
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationKind,
    MaterializationResourcePolicy,
    PartitionKey,
    PartitionPlannerRegistryKey,
    ReleaseChannel,
    RunPartitionStatus,
    SelectionMode,
    SourceReplicaCoverageEvidence,
    SourceReplicaCoverageExpectation,
    SourceReplicaCoverageStatus,
    SourceReplicaDefinition,
    SourceReplicaDefinitionRegistry,
    SourceReplicaPartitionGranularity,
    SourceReplicaProjectionMode,
    SourceReplicaRefreshMode,
    SourceReplicaShape,
    SourceReplicaStorageProfile,
    TimeRange,
    TransformRegistryKey,
    stable_hash,
)
from app.infrastructure.data import LocalCanonicalObjectStore

NOW = datetime(2026, 8, 13, 8, tzinfo=UTC)
ASSET_ID = "91000000-0000-0000-0000-000000000001"
CONTRACT_ID = "92000000-0000-0000-0000-000000000001"
RUN_ID = "93000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "94000000-0000-0000-0000-000000000001"
SOURCE_ID = "95000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "96000000-0000-0000-0000-000000000001"
PARTITION_ID = "97000000-0000-0000-0000-000000000001"


def profile(**overrides: object) -> SourceReplicaStorageProfile:
    values: dict[str, object] = {
        "shape": SourceReplicaShape.APPEND_TIMESERIES,
        "partition_granularity": SourceReplicaPartitionGranularity.MONTH,
        "partition_time_field": "trade_date",
        "sort_fields": ("trade_date", "source_code"),
        "refresh_mode": SourceReplicaRefreshMode.CLOSED_IMMUTABLE,
        "projection_mode": SourceReplicaProjectionMode.NONE,
        "target_file_size_bytes": 128 * 1024 * 1024,
        "mutable_window_days": None,
        "negative_ttl_seconds": 3600,
        "retain_revisions": False,
    }
    values.update(overrides)
    return SourceReplicaStorageProfile(**values)  # type: ignore[arg-type]


def asset(**overrides: object) -> DataAsset:
    values: dict[str, object] = {
        "id": ASSET_ID,
        "asset_key": AssetKey("source_example_daily"),
        "name": "示例来源日频副本",
        "description": "不绑定具体供应商实现的 L1 基础测试资产。",
        "domain": "source_replica",
        "owner": "team:quant-data",
        "asset_kind": AssetKind.TIMESERIES,
        "classification": DataClassification.INTERNAL,
        "visibility": AssetVisibility.ORGANIZATION,
        "status": AssetStatus.ACTIVE,
        "created_at": NOW,
        "data_layer": DataLayer.SOURCE_REPLICA,
        "asset_subtype": "append_timeseries",
    }
    values.update(overrides)
    return DataAsset(**values)  # type: ignore[arg-type]


def contract(storage_profile: SourceReplicaStorageProfile | None = None) -> DataContract:
    selected = storage_profile or profile()
    fields = [
        {
            "name": "source_code",
            "type": "string",
            "unit": None,
            "nullable": False,
            "description": "来源证券代码。",
        },
        {
            "name": "trade_date",
            "type": "date",
            "unit": None,
            "nullable": False,
            "description": "来源交易日。",
        },
        {
            "name": "effective_at",
            "type": "timestamp",
            "unit": None,
            "nullable": False,
            "description": "来源事实生效时间。",
        },
        {
            "name": "known_at",
            "type": "timestamp",
            "unit": None,
            "nullable": False,
            "description": "来源事实可知时间。",
        },
        {
            "name": "ingested_at",
            "type": "timestamp",
            "unit": None,
            "nullable": False,
            "description": "来源事实入库时间。",
        },
    ]
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": fields},
        primary_key=("source_code", "trade_date"),
        entity_keys=("source_code",),
        grain={"description": "每个来源代码每个交易日一行"},
        partition_spec=selected.contract_partition_spec(),
        sort_spec={"fields": list(selected.sort_fields)},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="Asia/Shanghai",
        frequency="1d",
        currency_semantics={},
        normalization_semantics={"mode": "source_native"},
        contract_constraints={"unique": ["source_code", "trade_date"]},
        freshness_policy=selected.contract_freshness_policy(),
        retention_policy={"canonical": "indefinite"},
        storage_policy=selected.contract_storage_policy(),
        preview_policy={"max_rows": 100},
        access_policy={"purposes": ["research"]},
        default_quality_policy_version_id=None,
        compatibility=None,
        created_by="system:test",
        published_at=None,
        created_at=NOW,
    )


def source_replica_definition() -> SourceReplicaDefinition:
    storage_profile = profile()
    data_contract = contract(storage_profile)
    assert data_contract.schema_hash is not None
    input_definition = MaterializationInput(
        input_name="source_rows",
        sequence=1,
        input_kind=MaterializationInputKind.SOURCE_STREAM,
        stream_capability_code=CapabilityCode("example_daily"),
        upstream_asset_key=None,
        required=True,
        join_role=MaterializationJoinRole.PRIMARY,
        request_mapping={"trade_date": "trade_date"},
        selection_policy={"mode": "selected_source"},
        required_schema_hash=stable_hash({"source": "example_daily"}),
        allow_empty=True,
        completeness_rule={"pagination": "complete"},
    )
    materialization = MaterializationDefinition(
        id="99000000-0000-0000-0000-000000000001",
        data_contract_id=data_contract.id,
        code=DefinitionCode("source_example_daily_ingestion"),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=MaterializationKind.INGESTION,
        transform_ref=TransformRegistryKey("source_example_daily_transform"),
        transform_version=1,
        code_hash=stable_hash({"transform": 1}),
        parameter_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        default_parameters={},
        output_schema_hash=data_contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=256,
            timeout_seconds=300,
            max_rows=1_000_000,
            max_output_bytes=512 * 1024 * 1024,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey("source_month_range_planner"),
        asset_check_codes=(),
        deterministic=True,
        inputs=(input_definition,),
        created_by="system:test",
        created_at=NOW,
        activated_at=None,
    )
    definition = AssetDefinition(
        asset=asset(),
        contract=data_contract,
        materializations=(materialization,),
        checks=(),
    )
    return SourceReplicaDefinition(definition, storage_profile)


def test_source_replica_layer_and_storage_profile_are_explicit_and_round_trip() -> None:
    data_asset = asset()
    storage_profile = profile()
    data_contract = contract(storage_profile)

    assert data_asset.data_layer is DataLayer.SOURCE_REPLICA
    assert data_asset.asset_subtype == "append_timeseries"
    assert SourceReplicaStorageProfile.from_contract(data_contract) == storage_profile
    assert data_contract.storage_policy["format"] == "parquet"
    assert data_contract.storage_policy["compression"] == "zstd"
    assert data_contract.storage_policy["manifest"] == "canonical_v1"
    with pytest.raises(ValueError, match="canonical manifest"):
        SourceReplicaStorageProfile.from_contract(
            replace(
                data_contract,
                storage_policy={
                    key: value
                    for key, value in data_contract.storage_policy.items()
                    if key != "manifest"
                },
                definition_hash=None,
            )
        )


def test_source_replica_registry_accepts_only_source_stream_l1_definitions() -> None:
    definition = source_replica_definition()
    registry = SourceReplicaDefinitionRegistry((definition,))

    assert registry.get(definition.asset_key) is definition
    assert registry.asset_definitions() == (definition.asset_definition,)
    with pytest.raises(ValueError, match="asset_key"):
        SourceReplicaDefinitionRegistry((definition, definition))
    with pytest.raises(ValueError, match="source_replica"):
        SourceReplicaDefinition(
            replace(
                definition.asset_definition,
                asset=asset(data_layer=DataLayer.STANDARD),
                definition_hash=None,
            ),
            definition.storage_profile,
        )
    with pytest.raises(ValueError, match="primary_key"):
        SourceReplicaDefinition(
            replace(
                definition.asset_definition,
                contract=replace(
                    definition.asset_definition.contract,
                    primary_key=(),
                    definition_hash=None,
                ),
                definition_hash=None,
            ),
            definition.storage_profile,
        )

    materialization = definition.asset_definition.materializations[0]
    duplicate_source = replace(
        materialization.inputs[0],
        input_name="source_rows_enrichment",
        sequence=2,
        required=False,
        join_role=MaterializationJoinRole.ENRICHMENT,
    )
    with pytest.raises(ValueError, match="只能绑定一个 SourceStream"):
        SourceReplicaDefinition(
            replace(
                definition.asset_definition,
                materializations=(
                    replace(
                        materialization,
                        inputs=(*materialization.inputs, duplicate_source),
                        definition_hash=None,
                    ),
                ),
                definition_hash=None,
            ),
            definition.storage_profile,
        )


def test_source_replica_profile_rejects_incompatible_storage_modes() -> None:
    with pytest.raises(ValueError, match="mutable_window_days"):
        profile(refresh_mode=SourceReplicaRefreshMode.MUTABLE_WINDOW)
    with pytest.raises(ValueError, match="retain_revisions"):
        profile(shape=SourceReplicaShape.REVISIONED_FACTS)
    with pytest.raises(ValueError, match="partition_time_field"):
        profile(
            partition_granularity=SourceReplicaPartitionGranularity.NONE,
            partition_time_field="trade_date",
        )


def test_canonical_parquet_embeds_layer_and_storage_contract_metadata(
    tmp_path: Path,
) -> None:
    storage_policy_hash = stable_hash(contract().storage_policy)
    batch = pa.RecordBatch.from_pylist([{"source_code": "000001.SZ", "trade_date": "2026-08-13"}])
    store = LocalCanonicalObjectStore(tmp_path)
    staged = store.stage_parquet(
        CanonicalParquetStageRequest(
            partition_id=PARTITION_ID,
            disposition=CanonicalDisposition.CANONICAL,
            batches=(batch,),
            contract_id=CONTRACT_ID,
            contract_version=1,
            contract_schema_hash=stable_hash({"schema": 1}),
            contract_definition_hash=stable_hash({"contract": 1}),
            partition_key_hash=stable_hash({"trade_month": "2026-08"}),
            max_bytes=8 * 1024 * 1024,
            data_layer=DataLayer.SOURCE_REPLICA,
            storage_policy_hash=storage_policy_hash,
        )
    )

    metadata = pq.read_schema(tmp_path / staged.staging_key).metadata
    assert metadata is not None
    assert metadata[b"wealth_quant.data_layer"] == b"source_replica"
    assert metadata[b"wealth_quant.storage_policy_hash"] == str(storage_policy_hash).encode()
    store.abort(staged.staging_key)


def test_source_replica_replay_locks_snapshot_and_storage_profile() -> None:
    data_contract = contract()
    resolved = SimpleNamespace(
        asset=asset(),
        contract=data_contract,
        partitions=(
            SimpleNamespace(
                id=PARTITION_ID,
                object_uri="https://objects.local/canonical/example.parquet",
            ),
        ),
    )
    resolver = SimpleNamespace(resolve=lambda *_args, **_kwargs: resolved)
    selector = SnapshotSelector(
        asset_key=resolved.asset.asset_key,
        channel=ReleaseChannel.RESEARCH,
    )

    plan = SourceReplicaReplayResolver(resolver).resolve(  # type: ignore[arg-type]
        selector,
        decision_time=NOW,
    )

    assert plan.storage_profile == profile()
    assert plan.partition_ids == (PARTITION_ID,)
    assert plan.object_uris == ("https://objects.local/canonical/example.parquet",)

    resolved.asset = asset(data_layer=DataLayer.STANDARD)
    with pytest.raises(SourceReplicaReplayError, match="不是 source_replica"):
        SourceReplicaReplayResolver(resolver).resolve(  # type: ignore[arg-type]
            selector,
            decision_time=NOW,
        )
    with pytest.raises(ValueError, match="typed projection"):
        profile(
            projection_mode=SourceReplicaProjectionMode.CURRENT,
            shape=SourceReplicaShape.APPEND_TIMESERIES,
        )


def test_month_and_year_planners_create_complete_calendar_partitions() -> None:
    scope = DataScope(
        time_range=TimeRange(
            datetime(2025, 12, 20, tzinfo=UTC),
            datetime(2026, 2, 10, tzinfo=UTC),
        ),
        partitions=(PartitionKey({"market": "CN"}),),
        entity_ids=("000001.SZ",),
    )
    monthly = CalendarRangePartitionPlanner(
        partition_field="trade_month",
        granularity=SourceReplicaPartitionGranularity.MONTH,
        timezone="Asia/Shanghai",
    ).plan(scope=scope, selection_mode=SelectionMode.RANGE, incremental_after=None)
    yearly = CalendarRangePartitionPlanner(
        partition_field="trade_year",
        granularity=SourceReplicaPartitionGranularity.YEAR,
        timezone="Asia/Shanghai",
    ).plan(scope=scope, selection_mode=SelectionMode.RANGE, incremental_after=None)

    assert [dict(item.partition_key.dimensions)["trade_month"] for item in monthly] == [
        "2025-12",
        "2026-01",
        "2026-02",
    ]
    assert [dict(item.partition_key.dimensions)["trade_year"] for item in yearly] == [
        "2025",
        "2026",
    ]
    assert monthly[0].scope.time_range.start == datetime(2025, 11, 30, 16, tzinfo=UTC)
    assert monthly[-1].scope.time_range.end == datetime(2026, 2, 28, 16, tzinfo=UTC)


def test_single_scope_planner_avoids_fragmenting_small_snapshots() -> None:
    scope = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        entity_ids=("SSE",),
    )
    planned = SingleScopePartitionPlanner(partition_field="snapshot").plan(
        scope=scope,
        selection_mode=SelectionMode.RANGE,
        incremental_after=None,
    )

    assert len(planned) == 1
    assert planned[0].scope.time_range == TimeRange(
        datetime(1900, 1, 1, tzinfo=UTC),
        datetime(2200, 1, 1, tzinfo=UTC),
    )
    assert planned[0].scope.entity_ids == scope.entity_ids
    assert planned[0].scope.partitions == (planned[0].partition_key,)
    assert dict(planned[0].partition_key.dimensions) == {"snapshot": "all"}


def test_coverage_evidence_distinguishes_data_and_successful_empty_results() -> None:
    common: dict[str, object] = {
        "id": "98000000-0000-0000-0000-000000000001",
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "source_id": SOURCE_ID,
        "source_stream_id": SOURCE_STREAM_ID,
        "run_id": RUN_ID,
        "run_partition_id": RUN_PARTITION_ID,
        "scope": DataScope(time_range=TimeRange(NOW, NOW + timedelta(days=1))),
        "materialization_fingerprint": ContentHash("sha256:" + "a" * 64),
        "observed_watermark": NOW,
        "fresh_until": NOW + timedelta(days=1),
        "recorded_at": NOW,
    }
    complete = SourceReplicaCoverageEvidence(
        **common,
        status=SourceReplicaCoverageStatus.COMPLETE,
        canonical_partition_id=PARTITION_ID,
        row_count=10,
    )
    empty = SourceReplicaCoverageEvidence(
        **{**common, "id": "98000000-0000-0000-0000-000000000002"},
        status=SourceReplicaCoverageStatus.COMPLETE_EMPTY,
        canonical_partition_id=None,
        row_count=0,
    )

    assert complete.is_reusable(at=NOW)
    assert empty.is_reusable(at=NOW)
    assert not empty.is_reusable(at=empty.fresh_until)
    with pytest.raises(ValueError, match="complete_empty"):
        replace(empty, row_count=1)
    with pytest.raises(ValueError, match="canonical_partition_id"):
        replace(complete, canonical_partition_id=None)


def test_fixed_partition_demand_prefers_latest_reusable_evidence() -> None:
    scope = DataScope(
        time_range=TimeRange(
            datetime(2026, 8, 1, tzinfo=UTC),
            datetime(2026, 9, 1, tzinfo=UTC),
        ),
        partitions=(PartitionKey({"month": "2026-08"}),),
    )
    common: dict[str, object] = {
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "source_id": SOURCE_ID,
        "source_stream_id": SOURCE_STREAM_ID,
        "run_id": RUN_ID,
        "scope": scope,
        "materialization_fingerprint": ContentHash("sha256:" + "a" * 64),
        "status": SourceReplicaCoverageStatus.COMPLETE_EMPTY,
        "canonical_partition_id": None,
        "row_count": 0,
        "observed_watermark": NOW,
        "fresh_until": NOW + timedelta(days=2),
    }
    older = SourceReplicaCoverageEvidence(
        id="98000000-0000-0000-0000-000000000003",
        run_partition_id="94000000-0000-0000-0000-000000000003",
        recorded_at=NOW,
        **common,
    )
    newer = SourceReplicaCoverageEvidence(
        id="98000000-0000-0000-0000-000000000004",
        run_partition_id="94000000-0000-0000-0000-000000000004",
        recorded_at=NOW + timedelta(hours=1),
        **common,
    )

    plan = plan_fixed_partition_demand(
        scope,
        granularity="month",
        candidates=(newer, older),
        at=NOW + timedelta(hours=2),
    )

    assert plan.reusable_evidence == (newer,)


class _CoverageRepository:
    def __init__(self) -> None:
        self.values: dict[str, SourceReplicaCoverageEvidence] = {}

    def append(self, evidence: SourceReplicaCoverageEvidence) -> None:
        self.values[evidence.id] = evidence

    def get(self, evidence_id: str) -> SourceReplicaCoverageEvidence | None:
        return self.values.get(evidence_id)

    def find_reusable(self, **kwargs: object) -> SourceReplicaCoverageEvidence | None:
        at = kwargs["at"]
        assert isinstance(at, datetime)
        return next(
            (item for item in self.values.values() if item.is_reusable(at=at)),
            None,
        )

    def list_reusable_partitions(
        self, **kwargs: object
    ) -> tuple[SourceReplicaCoverageEvidence, ...]:
        at = kwargs["at"]
        expectations = kwargs["expectations"]
        assert isinstance(at, datetime)
        expected = {(item.scope_hash, item.materialization_fingerprint) for item in expectations}
        return tuple(
            item
            for item in self.values.values()
            if (item.scope_hash, item.materialization_fingerprint) in expected
            and item.is_reusable(
                at=at,
                materialization_fingerprint=item.materialization_fingerprint,
            )
        )


class _SourceReplicaUow:
    def __init__(self, *, data_asset: DataAsset) -> None:
        data_contract = contract()
        scope = DataScope(
            time_range=TimeRange(
                datetime(2026, 8, 1, tzinfo=UTC),
                datetime(2026, 9, 1, tzinfo=UTC),
            ),
            partitions=(PartitionKey({"month": "2026-08"}),),
        )
        run = SimpleNamespace(
            id=RUN_ID,
            data_asset_id=data_asset.id,
            data_contract_id=data_contract.id,
        )
        partition = SimpleNamespace(
            id=RUN_PARTITION_ID,
            run_id=run.id,
            data_contract_id=data_contract.id,
            status=RunPartitionStatus.SUCCEEDED,
            source_id=SOURCE_ID,
            source_stream_id=SOURCE_STREAM_ID,
            scope=scope,
        )
        self.run_partitions = SimpleNamespace(
            get=lambda value: partition if value == partition.id else None
        )
        self.data_runs = SimpleNamespace(get=lambda value: run if value == run.id else None)
        self.data_assets = SimpleNamespace(
            get=lambda value: data_asset if value == data_asset.id else None
        )
        self.data_contracts = SimpleNamespace(
            list_revisions=lambda value: (data_contract,) if value == data_asset.asset_key else ()
        )
        self.canonical_partitions = SimpleNamespace(get=lambda _value: None)
        self.source_replica_coverage = _CoverageRepository()
        self.commits = 0

    def __enter__(self) -> _SourceReplicaUow:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        self.commits += 1


def test_coverage_service_records_idempotent_empty_evidence_and_enforces_layer() -> None:
    unit_of_work = _SourceReplicaUow(data_asset=asset())
    service = SourceReplicaCoverageService(lambda: unit_of_work)  # type: ignore[arg-type]
    request = RecordSourceReplicaCoverageRequest(
        run_partition_id=RUN_PARTITION_ID,
        materialization_fingerprint=ContentHash("sha256:" + "b" * 64),
        status=SourceReplicaCoverageStatus.COMPLETE_EMPTY,
        canonical_partition_id=None,
        row_count=0,
        observed_watermark=NOW,
        fresh_until=NOW + timedelta(hours=1),
        recorded_at=NOW,
    )

    first = service.record(request)
    second = service.record(request)
    reusable = service.find_reusable(
        SourceReplicaCoverageLookup(
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            source_stream_id=SOURCE_STREAM_ID,
            scope=first.scope,
            materialization_fingerprint=request.materialization_fingerprint,
            at=NOW,
        )
    )

    assert first == second == reusable
    assert unit_of_work.commits == 1
    expectation = SourceReplicaCoverageExpectation(
        scope=first.scope,
        materialization_fingerprint=request.materialization_fingerprint,
    )
    plan = service.plan_missing(
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        source_stream_id=SOURCE_STREAM_ID,
        scope=first.scope,
        expectations=(expectation,),
        at=NOW,
    )
    assert plan.reusable_evidence == (first,)
    assert plan.missing_scopes == ()

    revised = replace(
        expectation,
        materialization_fingerprint=ContentHash("sha256:" + "c" * 64),
    )
    revised_plan = service.plan_missing(
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        source_stream_id=SOURCE_STREAM_ID,
        scope=first.scope,
        expectations=(revised,),
        at=NOW,
    )
    assert revised_plan.reusable_evidence == ()
    assert revised_plan.missing_scopes == (first.scope,)
    with pytest.raises(SourceReplicaStorageError, match="negative TTL"):
        service.record(replace(request, fresh_until=NOW + timedelta(hours=2)))

    standard_uow = _SourceReplicaUow(data_asset=asset(data_layer=DataLayer.STANDARD))
    with pytest.raises(SourceReplicaStorageError, match="source_replica"):
        SourceReplicaCoverageService(lambda: standard_uow).record(request)  # type: ignore[arg-type]


def test_l1_coverage_record_converges_after_concurrent_unique_insert() -> None:
    unit_of_work = _SourceReplicaUow(data_asset=asset())
    unit_of_work.commit = lambda: (_ for _ in ()).throw(DataConcurrencyError("race"))  # type: ignore[method-assign]
    service = SourceReplicaCoverageService(lambda: unit_of_work)  # type: ignore[arg-type]

    evidence = service.record(
        RecordSourceReplicaCoverageRequest(
            run_partition_id=RUN_PARTITION_ID,
            materialization_fingerprint=ContentHash("sha256:" + "f" * 64),
            status=SourceReplicaCoverageStatus.COMPLETE_EMPTY,
            canonical_partition_id=None,
            row_count=0,
            observed_watermark=NOW,
            fresh_until=NOW + timedelta(hours=1),
            recorded_at=NOW,
        )
    )

    assert unit_of_work.source_replica_coverage.get(evidence.id) == evidence


def test_l1_migration_adds_layer_coverage_indexes_and_immutable_guards(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "l1-foundation.sqlite"
    run_alembic(database_path, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        asset_columns = {
            str(row[1]) for row in connection.execute("PRAGMA table_info(data_assets)")
        }
        coverage_columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(source_replica_coverage_evidence)")
        }
        indexes = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        triggers = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }

    assert revision == ("20260814_0124",)
    assert {"data_layer", "asset_subtype"} <= asset_columns
    assert {
        "scope",
        "scope_hash",
        "materialization_fingerprint",
        "status",
        "canonical_partition_id",
        "fresh_until",
    } <= coverage_columns
    assert {
        "ix_data_assets_data_layer",
        "ix_source_replica_coverage_reusable",
        "ix_source_replica_coverage_asset_recorded",
    } <= indexes
    assert {
        "trg_source_replica_coverage_no_update",
        "trg_source_replica_coverage_no_delete",
    } <= triggers
