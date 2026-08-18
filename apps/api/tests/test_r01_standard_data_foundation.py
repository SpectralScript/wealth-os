from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from test_migrations import run_alembic
from test_r01_source_replica_foundation import contract as l1_contract
from test_r01_source_replica_foundation import source_replica_definition

from app.application.data import (
    DataConcurrencyError,
    RecordStandardDataCoverageRequest,
    SnapshotSelector,
    StandardDataCoverageLookup,
    StandardDataCoverageService,
    StandardDataDemandPlanner,
    StandardDataReplayError,
    StandardDataReplayResolver,
    StandardDataStorageError,
)
from app.application.data.fixed_partition_planning import (
    fixed_partition_key,
    plan_fixed_partition_scopes,
    plan_fixed_partitions,
)
from app.domain.data import (
    AssetDefinition,
    AssetKey,
    ContentHash,
    DataLayer,
    DataScope,
    DefinitionCode,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationKind,
    PartitionKey,
    ReleaseChannel,
    RunPartitionStatus,
    SnapshotInputRef,
    SourceReplicaDefinitionRegistry,
    StandardDataCoverageEvidence,
    StandardDataCoverageExpectation,
    StandardDataCoverageStatus,
    StandardDataDefinition,
    StandardDataDefinitionRegistry,
    StandardDataPartitionGranularity,
    StandardDataProjectionMode,
    StandardDataProvenanceMode,
    StandardDataRefreshMode,
    StandardDataShape,
    StandardDataStorageProfile,
    TimeRange,
    TransformRegistryKey,
    standard_input_snapshot_hash,
    standard_materialization_fingerprint,
)

NOW = datetime(2026, 8, 13, 8, tzinfo=UTC)
ASSET_ID = "81000000-0000-0000-0000-000000000001"
CONTRACT_ID = "82000000-0000-0000-0000-000000000001"
DEFINITION_ID = "83000000-0000-0000-0000-000000000001"
RUN_ID = "84000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "85000000-0000-0000-0000-000000000001"
SNAPSHOT_ID = "86000000-0000-0000-0000-000000000001"
MANIFEST_HASH = ContentHash("sha256:" + "a" * 64)


def test_fixed_partition_planner_aligns_request_to_complete_months() -> None:
    planned = plan_fixed_partitions(
        TimeRange(
            datetime(2026, 4, 10, tzinfo=UTC),
            datetime(2026, 7, 10, tzinfo=UTC),
        ),
        "month",
    )

    assert tuple(item.key for item in planned) == (
        "month=2026-04",
        "month=2026-05",
        "month=2026-06",
        "month=2026-07",
    )
    assert planned[0].time_range.start == datetime(2026, 4, 1, tzinfo=UTC)
    assert planned[-1].time_range.end == datetime(2026, 8, 1, tzinfo=UTC)


def test_fixed_partition_planner_uses_business_timezone_at_year_boundary() -> None:
    planned = plan_fixed_partitions(
        TimeRange(
            datetime(2025, 12, 31, 16, tzinfo=UTC),
            datetime(2026, 1, 31, 16, tzinfo=UTC),
        ),
        "year",
        partition_timezone="Asia/Shanghai",
    )

    assert tuple(item.key for item in planned) == ("year=2026",)
    assert planned[0].time_range.start == datetime(
        2026, 1, 1, tzinfo=ZoneInfo("Asia/Shanghai")
    )
    assert planned[0].time_range.end == datetime(
        2027, 1, 1, tzinfo=ZoneInfo("Asia/Shanghai")
    )


def test_fixed_partition_planner_merges_object_and_time_dimensions() -> None:
    requested = DataScope(
        time_range=TimeRange(
            datetime(2026, 4, 10, tzinfo=UTC),
            datetime(2026, 5, 10, tzinfo=UTC),
        ),
        partitions=(PartitionKey({"market": "CN", "board": "main"}),),
    )

    planned = plan_fixed_partition_scopes(requested, "month")

    assert tuple(fixed_partition_key(scope) for scope in planned) == (
        "board=main/market=CN/month=2026-04",
        "board=main/market=CN/month=2026-05",
    )
    assert all(len(scope.partitions) == 1 for scope in planned)
    assert all(len(scope.partitions[0].dimensions) == 3 for scope in planned)


def test_fixed_partition_planner_rejects_more_than_three_dimensions() -> None:
    requested = DataScope(
        time_range=TimeRange(
            datetime(2026, 4, 10, tzinfo=UTC),
            datetime(2026, 5, 10, tzinfo=UTC),
        ),
        partitions=(PartitionKey({"market": "CN", "board": "main", "currency": "CNY"}),),
    )

    with pytest.raises(ValueError, match="1 到 3 个维度"):
        plan_fixed_partition_scopes(requested, "month")


def profile(**overrides: object) -> StandardDataStorageProfile:
    values: dict[str, object] = {
        "shape": StandardDataShape.APPEND_TIMESERIES,
        "partition_granularity": StandardDataPartitionGranularity.MONTH,
        "partition_time_field": "trade_date",
        "sort_fields": ("trade_date", "source_code"),
        "refresh_mode": StandardDataRefreshMode.CLOSED_IMMUTABLE,
        "projection_mode": StandardDataProjectionMode.NONE,
        "provenance_mode": StandardDataProvenanceMode.ROW,
        "target_file_size_bytes": 128 * 1024 * 1024,
        "mutable_window_days": None,
        "negative_ttl_seconds": 3600,
        "retain_revisions": False,
    }
    values.update(overrides)
    return StandardDataStorageProfile(**values)  # type: ignore[arg-type]


def standard_definition() -> tuple[StandardDataDefinition, object]:
    upstream = source_replica_definition()
    selected = profile()
    target_asset = replace(
        upstream.asset_definition.asset,
        id=ASSET_ID,
        asset_key=AssetKey("standard_example_daily"),
        name="示例标准日频数据",
        data_layer=DataLayer.STANDARD,
        asset_subtype=selected.shape.value,
    )
    target_contract = replace(
        l1_contract(),
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        partition_spec=selected.contract_partition_spec(),
        sort_spec={"fields": list(selected.sort_fields)},
        freshness_policy=selected.contract_freshness_policy(),
        storage_policy=selected.contract_storage_policy(),
        normalization_semantics={"mode": "wealth_os_standard"},
        definition_hash=None,
    )
    base_materialization = upstream.asset_definition.materializations[0]
    assert upstream.asset_definition.contract.schema_hash is not None
    snapshot_input = replace(
        base_materialization.inputs[0],
        input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
        stream_capability_code=None,
        upstream_asset_key=upstream.asset_key,
        request_mapping={},
        required_schema_hash=upstream.asset_definition.contract.schema_hash,
    )
    assert target_contract.schema_hash is not None
    materialization = replace(
        base_materialization,
        id=DEFINITION_ID,
        data_contract_id=CONTRACT_ID,
        code=DefinitionCode("standard_example_daily_transform"),
        materialization_kind=MaterializationKind.TRANSFORMATION,
        transform_ref=TransformRegistryKey("standard_example_daily_transform"),
        output_schema_hash=target_contract.schema_hash,
        inputs=(snapshot_input,),
        definition_hash=None,
    )
    definition = StandardDataDefinition(
        AssetDefinition(
            asset=target_asset,
            contract=target_contract,
            materializations=(materialization,),
            checks=(),
        ),
        selected,
    )
    return definition, upstream


def input_ref(*, manifest_hash: ContentHash = MANIFEST_HASH) -> SnapshotInputRef:
    upstream = source_replica_definition()
    return SnapshotInputRef(
        snapshot_id=SNAPSHOT_ID,
        data_asset_id=upstream.asset_definition.asset.id,
        manifest_hash=manifest_hash,
    )


def test_l2_profile_round_trip_and_registry_enforce_direct_l1_dependencies() -> None:
    definition, upstream = standard_definition()
    registry = StandardDataDefinitionRegistry(
        (definition,),
        source_replica_registry=SourceReplicaDefinitionRegistry((upstream,)),
    )

    assert (
        StandardDataStorageProfile.from_contract(definition.asset_definition.contract) == profile()
    )
    assert registry.get(definition.asset_key) is definition
    assert StandardDataDefinitionRegistry().list_all() == ()
    with pytest.raises(ValueError, match="已注册的 L1"):
        StandardDataDefinitionRegistry((definition,))

    materialization = definition.asset_definition.materializations[0]
    fallback_input = replace(
        materialization.inputs[0],
        selection_policy={"mode": "fallback"},
    )
    fallback_materialization = replace(
        materialization,
        inputs=(fallback_input,),
        definition_hash=None,
    )
    with pytest.raises(ValueError, match="fallback"):
        StandardDataDefinition(
            replace(
                definition.asset_definition,
                materializations=(fallback_materialization,),
                definition_hash=None,
            ),
            definition.storage_profile,
        )

    duplicate_upstream = replace(
        materialization.inputs[0],
        input_name="upstream_enrichment",
        sequence=2,
        required=False,
        join_role=MaterializationJoinRole.ENRICHMENT,
    )
    with pytest.raises(ValueError, match="每个上游 L1 DataAsset 只能绑定一次"):
        StandardDataDefinition(
            replace(
                definition.asset_definition,
                materializations=(
                    replace(
                        materialization,
                        inputs=(*materialization.inputs, duplicate_upstream),
                        definition_hash=None,
                    ),
                ),
                definition_hash=None,
            ),
            definition.storage_profile,
        )


def test_l2_fingerprint_is_deterministic_and_changes_with_upstream_content() -> None:
    definition, _upstream = standard_definition()
    materialization = definition.asset_definition.materializations[0]
    contract = definition.asset_definition.contract
    scope = DataScope(time_range=TimeRange(NOW, NOW + timedelta(days=1)))
    first = standard_materialization_fingerprint(
        definition=materialization,
        contract=contract,
        scope=scope,
        input_snapshot_refs=(input_ref(),),
        parameters={},
    )
    second = standard_materialization_fingerprint(
        definition=materialization,
        contract=contract,
        scope=scope,
        input_snapshot_refs=(input_ref(),),
        parameters={},
    )
    revised = standard_materialization_fingerprint(
        definition=materialization,
        contract=contract,
        scope=scope,
        input_snapshot_refs=(input_ref(manifest_hash=ContentHash("sha256:" + "b" * 64)),),
        parameters={},
    )

    assert first == second
    assert revised != first


def test_l2_demand_planner_only_materializes_missing_fixed_partitions() -> None:
    definition, _upstream = standard_definition()
    materialization = definition.asset_definition.materializations[0]
    contract = definition.asset_definition.contract
    requested = DataScope(
        time_range=TimeRange(NOW + timedelta(days=1), NOW + timedelta(days=6)),
        entity_ids=("000001.SZ", "600000.SH"),
    )
    covered_scope = plan_fixed_partition_scopes(requested, "month")[0]
    ref = input_ref()
    evidence = StandardDataCoverageEvidence(
        id="87000000-0000-0000-0000-000000000001",
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        run_id=RUN_ID,
        run_partition_id=RUN_PARTITION_ID,
        scope=covered_scope,
        input_snapshot_refs=(ref,),
        input_snapshot_hash=standard_input_snapshot_hash((ref,)),
        materialization_fingerprint=standard_materialization_fingerprint(
            definition=materialization,
            contract=contract,
            scope=covered_scope,
            input_snapshot_refs=(ref,),
            parameters={},
        ),
        status=StandardDataCoverageStatus.COMPLETE_EMPTY,
        canonical_partition_id=None,
        row_count=0,
        observed_watermark=None,
        fresh_until=NOW + timedelta(days=20),
        recorded_at=NOW,
    )
    plan = StandardDataDemandPlanner().plan(
        requested,
        granularity="month",
        candidates=(evidence,),
        expectations=tuple(
            StandardDataCoverageExpectation(
                scope=scope,
                input_snapshot_refs=(ref,),
                materialization_fingerprint=standard_materialization_fingerprint(
                    definition=materialization,
                    contract=contract,
                    scope=scope,
                    input_snapshot_refs=(ref,),
                    parameters={},
                ),
            )
            for scope in plan_fixed_partition_scopes(requested, "month")
        ),
        at=NOW + timedelta(hours=1),
    )

    assert plan.reusable_evidence == (evidence,)
    assert tuple(
        (scope.entity_ids, scope.time_range.start, scope.time_range.end)
        for scope in plan.missing_scopes
    ) == (
        (
            ("600000.SH",),
            datetime(2026, 8, 1, tzinfo=UTC),
            datetime(2026, 9, 1, tzinfo=UTC),
        ),
    )


def test_l2_demand_planner_rejects_stale_upstream_or_transform_identity() -> None:
    definition, _upstream = standard_definition()
    materialization = definition.asset_definition.materializations[0]
    contract = definition.asset_definition.contract
    requested = DataScope(time_range=TimeRange(NOW, NOW + timedelta(days=1)))
    scope = plan_fixed_partition_scopes(requested, "month")[0]
    old_ref = input_ref()
    evidence = StandardDataCoverageEvidence(
        id="87000000-0000-0000-0000-000000000002",
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        run_id=RUN_ID,
        run_partition_id=RUN_PARTITION_ID,
        scope=scope,
        input_snapshot_refs=(old_ref,),
        input_snapshot_hash=standard_input_snapshot_hash((old_ref,)),
        materialization_fingerprint=ContentHash("sha256:" + "c" * 64),
        status=StandardDataCoverageStatus.COMPLETE_EMPTY,
        canonical_partition_id=None,
        row_count=0,
        observed_watermark=None,
        fresh_until=NOW + timedelta(days=20),
        recorded_at=NOW,
    )
    new_ref = input_ref(manifest_hash=ContentHash("sha256:" + "d" * 64))
    expectation = StandardDataCoverageExpectation(
        scope=scope,
        input_snapshot_refs=(new_ref,),
        materialization_fingerprint=standard_materialization_fingerprint(
            definition=materialization,
            contract=contract,
            scope=scope,
            input_snapshot_refs=(new_ref,),
            parameters={},
        ),
    )

    plan = StandardDataDemandPlanner().plan(
        requested,
        granularity="month",
        candidates=(evidence,),
        expectations=(expectation,),
        at=NOW + timedelta(hours=1),
    )

    assert plan.reusable_evidence == ()
    assert plan.missing_scopes == (scope,)


def test_fixed_partition_planner_limits_cross_product_size() -> None:
    requested = DataScope(
        time_range=TimeRange(
            datetime(2020, 1, 1, tzinfo=UTC),
            datetime(2021, 1, 1, tzinfo=UTC),
        ),
        entity_ids=tuple(f"asset-{index:04d}" for index in range(3)),
    )

    with pytest.raises(ValueError, match="最多展开 1000 个原子分区"):
        plan_fixed_partition_scopes(requested, "day")


def test_l2_replay_locks_input_snapshots_and_physical_objects() -> None:
    definition, _upstream = standard_definition()
    ref = input_ref()
    resolved = SimpleNamespace(
        asset=definition.asset_definition.asset,
        contract=definition.asset_definition.contract,
        snapshot=SimpleNamespace(input_snapshot_refs=(ref,)),
        partitions=(
            SimpleNamespace(
                id="87000000-0000-0000-0000-000000000001",
                object_uri="https://objects.local/canonical/standard.parquet",
            ),
        ),
    )
    resolver = SimpleNamespace(resolve=lambda *_args, **_kwargs: resolved)
    selector = SnapshotSelector(
        asset_key=resolved.asset.asset_key,
        channel=ReleaseChannel.RESEARCH,
    )

    plan = StandardDataReplayResolver(resolver).resolve(  # type: ignore[arg-type]
        selector,
        decision_time=NOW,
    )

    assert plan.input_snapshot_refs == (ref,)
    assert plan.input_snapshot_hash == standard_input_snapshot_hash((ref,))
    assert plan.object_uris == ("https://objects.local/canonical/standard.parquet",)
    resolved.asset = replace(resolved.asset, data_layer=DataLayer.DERIVED)
    with pytest.raises(StandardDataReplayError, match="不是 standard"):
        StandardDataReplayResolver(resolver).resolve(  # type: ignore[arg-type]
            selector,
            decision_time=NOW,
        )


class _CoverageRepository:
    def __init__(self) -> None:
        self.values: dict[str, StandardDataCoverageEvidence] = {}

    def append(self, evidence: StandardDataCoverageEvidence) -> None:
        self.values[evidence.id] = evidence

    def get(self, evidence_id: str) -> StandardDataCoverageEvidence | None:
        return self.values.get(evidence_id)

    def find_reusable(self, **kwargs: object) -> StandardDataCoverageEvidence | None:
        return next(
            (
                item
                for item in self.values.values()
                if item.input_snapshot_hash == kwargs["input_snapshot_hash"]
                and item.materialization_fingerprint == kwargs["materialization_fingerprint"]
                and item.is_reusable(
                    at=kwargs["at"],  # type: ignore[arg-type]
                    input_snapshot_refs=item.input_snapshot_refs,
                )
            ),
            None,
        )

    def list_reusable_partitions(
        self, **kwargs: object
    ) -> tuple[StandardDataCoverageEvidence, ...]:
        at = kwargs["at"]
        expectations = kwargs["expectations"]
        assert isinstance(at, datetime)
        expected = {
            (
                item.scope_hash,
                item.input_snapshot_hash,
                item.materialization_fingerprint,
            )
            for item in expectations
        }
        return tuple(
            item
            for item in self.values.values()
            if (
                item.scope_hash,
                item.input_snapshot_hash,
                item.materialization_fingerprint,
            )
            in expected
            and item.fresh_until > at
        )


class _StandardUow:
    def __init__(self) -> None:
        definition, upstream = standard_definition()
        self.definition = definition
        self.upstream = upstream
        target = definition.asset_definition.asset
        contract = definition.asset_definition.contract
        materialization = definition.asset_definition.materializations[0]
        ref = input_ref()
        scope = DataScope(
            time_range=TimeRange(
                datetime(2026, 8, 1, tzinfo=UTC),
                datetime(2026, 9, 1, tzinfo=UTC),
            ),
            partitions=(PartitionKey({"month": "2026-08"}),),
        )
        run = SimpleNamespace(
            id=RUN_ID,
            data_asset_id=target.id,
            data_contract_id=contract.id,
            frozen_input_refs=(f"snapshot:{ref.snapshot_id}",),
        )
        partition = SimpleNamespace(
            id=RUN_PARTITION_ID,
            run_id=run.id,
            data_contract_id=contract.id,
            status=RunPartitionStatus.SUCCEEDED,
            selected_materialization_definition_id=materialization.id,
            scope=scope,
        )
        snapshot = SimpleNamespace(
            id=ref.snapshot_id,
            data_asset_id=ref.data_asset_id,
            manifest_hash=ref.manifest_hash,
            schema_hash=upstream.asset_definition.contract.schema_hash,
        )
        self.run_partitions = SimpleNamespace(
            get=lambda value: partition if value == partition.id else None
        )
        self.data_runs = SimpleNamespace(get=lambda value: run if value == run.id else None)
        self.data_assets = SimpleNamespace(
            get=lambda value: (
                target
                if value == target.id
                else upstream.asset_definition.asset
                if value == upstream.asset_definition.asset.id
                else None
            )
        )
        self.data_contracts = SimpleNamespace(list_revisions=lambda _key: (contract,))
        self.materialization_definitions = SimpleNamespace(
            get=lambda value: materialization if value == materialization.id else None
        )
        self.dataset_snapshots = SimpleNamespace(
            get=lambda value: snapshot if value == snapshot.id else None
        )
        self.asset_releases = SimpleNamespace(get=lambda _value: None)
        self.canonical_partitions = SimpleNamespace(get=lambda _value: None)
        self.standard_data_coverage = _CoverageRepository()
        self.commits = 0

    def __enter__(self) -> _StandardUow:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        self.commits += 1


def test_l2_coverage_service_records_empty_results_and_reuses_exact_inputs() -> None:
    unit_of_work = _StandardUow()
    service = StandardDataCoverageService(lambda: unit_of_work)  # type: ignore[arg-type]
    request = RecordStandardDataCoverageRequest(
        run_partition_id=RUN_PARTITION_ID,
        input_snapshot_refs=(input_ref(),),
        parameters={},
        status=StandardDataCoverageStatus.COMPLETE_EMPTY,
        canonical_partition_id=None,
        row_count=0,
        observed_watermark=NOW,
        fresh_until=NOW + timedelta(hours=1),
        recorded_at=NOW,
    )

    first = service.record(request)
    second = service.record(request)
    reusable = service.find_reusable(
        StandardDataCoverageLookup(
            data_asset_id=ASSET_ID,
            data_contract_id=CONTRACT_ID,
            scope=first.scope,
            input_snapshot_refs=(input_ref(),),
            materialization_fingerprint=first.materialization_fingerprint,
            at=NOW,
        )
    )

    assert first == second == reusable
    assert first.input_snapshot_hash == standard_input_snapshot_hash((input_ref(),))
    assert unit_of_work.commits == 1
    expectation = StandardDataCoverageExpectation(
        scope=first.scope,
        input_snapshot_refs=first.input_snapshot_refs,
        materialization_fingerprint=first.materialization_fingerprint,
    )
    plan = service.plan_missing(
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        scope=first.scope,
        expectations=(expectation,),
        at=NOW,
    )
    assert plan.reusable_evidence == (first,)
    assert plan.missing_scopes == ()

    revised_expectation = replace(
        expectation,
        materialization_fingerprint=ContentHash("sha256:" + "e" * 64),
    )
    revised_plan = service.plan_missing(
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        scope=first.scope,
        expectations=(revised_expectation,),
        at=NOW,
    )
    assert revised_plan.reusable_evidence == ()
    assert revised_plan.missing_scopes == (first.scope,)
    with pytest.raises(StandardDataStorageError, match="negative TTL"):
        service.record(replace(request, fresh_until=NOW + timedelta(hours=2)))


def test_l2_coverage_record_converges_after_concurrent_unique_insert() -> None:
    unit_of_work = _StandardUow()
    unit_of_work.commit = lambda: (_ for _ in ()).throw(DataConcurrencyError("race"))  # type: ignore[method-assign]
    service = StandardDataCoverageService(lambda: unit_of_work)  # type: ignore[arg-type]

    evidence = service.record(
        RecordStandardDataCoverageRequest(
            run_partition_id=RUN_PARTITION_ID,
            input_snapshot_refs=(input_ref(),),
            parameters={},
            status=StandardDataCoverageStatus.COMPLETE_EMPTY,
            canonical_partition_id=None,
            row_count=0,
            observed_watermark=NOW,
            fresh_until=NOW + timedelta(hours=1),
            recorded_at=NOW,
        )
    )

    assert unit_of_work.standard_data_coverage.get(evidence.id) == evidence


def test_l2_migration_adds_reuse_indexes_and_immutable_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "l2-foundation.sqlite"
    run_alembic(database_path, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(standard_data_coverage_evidence)")
        }
        indexes = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        triggers = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }

    assert revision == ("20260818_0125",)
    assert {
        "scope_hash",
        "scope_identity_hash",
        "range_start",
        "range_end",
        "input_snapshot_refs",
        "input_snapshot_hash",
        "materialization_fingerprint",
        "status",
        "fresh_until",
    } <= columns
    assert {
        "ix_standard_data_coverage_reusable",
        "ix_standard_data_coverage_asset_recorded",
    } <= indexes
    assert {
        "trg_standard_data_coverage_no_update",
        "trg_standard_data_coverage_no_delete",
    } <= triggers
