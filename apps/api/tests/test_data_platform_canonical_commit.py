from __future__ import annotations

import ast
from collections.abc import Mapping
from copy import copy
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import TracebackType
from typing import Self

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.application.data.commands.canonical_commit import (
    AssetMaterializationFinalizer,
    CanonicalCommitRequest,
    CanonicalCommitService,
    CanonicalDisposition,
    CanonicalPersistenceError,
    FinalizeAssetMaterializationRequest,
)
from app.application.data.contract_preflight import (
    ContractPreflightError,
    expected_arrow_schema,
)
from app.application.data.materialization_runner import MaterializationDefinitionRef
from app.application.data.quality_runner import (
    AssetCheckEvaluation,
    AssetCheckEvaluatorRegistry,
    AssetCheckRunner,
    AssetCheckViolation,
    RegisteredAssetCheckEvaluator,
    build_default_asset_check_registry,
    row_count_evaluator,
)
from app.application.data.unit_of_work import DataPersistenceError
from app.domain.data import (
    AssetCheckCode,
    AssetCheckDefinition,
    AssetCheckEvaluatorRef,
    AssetCheckExecutionPhase,
    AssetCheckResult,
    AssetCheckResultStatus,
    AssetCheckTargetKind,
    AssetKey,
    AssetMaterialization,
    AssetMaterializationStatus,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    CapabilityCode,
    ContentHash,
    ContractVersion,
    DataContract,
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
    QualityDimension,
    QualityGate,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QualitySeverity,
    QualityWaiverPolicy,
    ReleaseChannel,
    TimeRange,
    TransformRegistryKey,
    stable_hash,
)
from app.infrastructure.data.canonical_object_store import (
    LocalCanonicalObjectStore,
)

NOW = datetime(2026, 7, 29, 21, tzinfo=UTC)
ASSET_ID = "91000000-0000-0000-0000-000000000001"
CONTRACT_ID = "92000000-0000-0000-0000-000000000001"
POLICY_ID = "93000000-0000-0000-0000-000000000001"
DEFINITION_ID = "94000000-0000-0000-0000-000000000001"
ROW_COUNT_CHECK_ID = "95000000-0000-0000-0000-000000000001"
UNIQUE_CHECK_ID = "95000000-0000-0000-0000-000000000002"
MATERIALIZATION_ID = "96000000-0000-0000-0000-000000000001"
PARTITION_ID = "97000000-0000-0000-0000-000000000001"
RUN_ID = "98000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "99000000-0000-0000-0000-000000000001"
TASK_ID = "9a000000-0000-0000-0000-000000000001"
RAW_ID = "9b000000-0000-0000-0000-000000000001"
SOURCE_ID = "9c000000-0000-0000-0000-000000000001"
STREAM_ID = "9d000000-0000-0000-0000-000000000001"
RAW_SCHEMA_HASH = stable_hash({"raw": "daily_fixture"})
RAW_HASH = stable_hash({"fixture": 1})
CODE_HASH = stable_hash({"transform": "canonical_fixture", "version": 1})
API_ROOT = Path(__file__).resolve().parents[1]

SCHEMA_FIELDS: list[dict[str, object]] = [
    {
        "name": "instrument_id",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "永久证券标识。",
    },
    {
        "name": "trade_date",
        "type": "date",
        "unit": None,
        "nullable": False,
        "description": "交易日期。",
    },
    {
        "name": "close",
        "type": "decimal(18,4)",
        "unit": "CNY",
        "nullable": False,
        "description": "未复权收盘价。",
    },
    {
        "name": "volume",
        "type": "int64",
        "unit": "share",
        "nullable": False,
        "description": "成交量。",
    },
    {
        "name": "known_at",
        "type": "datetime",
        "unit": None,
        "nullable": False,
        "description": "事实可知时间。",
    },
    {
        "name": "ingested_at",
        "type": "datetime",
        "unit": None,
        "nullable": False,
        "description": "平台入库时间。",
    },
]


def contract() -> DataContract:
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=DefinitionStatus.ACTIVE,
        schema_definition={"fields": SCHEMA_FIELDS},
        primary_key=("instrument_id", "trade_date"),
        entity_keys=("instrument_id",),
        grain={"description": "每证券每交易日一行"},
        partition_spec={"fields": ["trade_date"]},
        sort_spec={"fields": ["instrument_id", "trade_date"]},
        effective_time_field="trade_date",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={"close": "CNY"},
        normalization_semantics={"price": "raw"},
        contract_constraints={},
        freshness_policy={},
        retention_policy={},
        storage_policy={"format": "parquet"},
        preview_policy={},
        access_policy={"purposes": ["research", "trading"]},
        default_quality_policy_version_id=POLICY_ID,
        compatibility=None,
        created_by="system:test",
        published_at=NOW,
        created_at=NOW,
    )


def check_definition(
    *,
    check_id: str,
    code: str,
    evaluator_ref: str,
    dimension: QualityDimension,
    parameters: Mapping[str, object],
) -> AssetCheckDefinition:
    return AssetCheckDefinition(
        id=check_id,
        code=AssetCheckCode(code),
        version=1,
        status=DefinitionStatus.ACTIVE,
        target_kind=AssetCheckTargetKind.ASSET,
        target_ref={"data_asset_id": ASSET_ID},
        quality_dimension=dimension,
        evaluator_ref=AssetCheckEvaluatorRef(evaluator_ref),
        parameters=parameters,
        default_severity=QualitySeverity.ERROR,
        execution_phase=AssetCheckExecutionPhase.POST_TRANSFORM,
        evidence_schema={},
        created_by="system:test",
        created_at=NOW,
        activated_at=NOW,
    )


def checks() -> tuple[AssetCheckDefinition, AssetCheckDefinition]:
    return (
        check_definition(
            check_id=ROW_COUNT_CHECK_ID,
            code="partition_row_count",
            evaluator_ref="row_count",
            dimension=QualityDimension.COMPLETENESS,
            parameters={"min_rows": 1, "max_rows": 10},
        ),
        check_definition(
            check_id=UNIQUE_CHECK_ID,
            code="primary_key_unique",
            evaluator_ref="unique_key",
            dimension=QualityDimension.UNIQUENESS,
            parameters={"fields": ["instrument_id", "trade_date"]},
        ),
    )


def policy() -> QualityPolicyVersion:
    selected = checks()
    gate = QualityGate(
        max_warning_count=0,
        max_warning_ratio=0,
        max_error_count=0,
        max_error_ratio=0,
        required_dimensions=(
            QualityDimension.COMPLETENESS,
            QualityDimension.UNIQUENESS,
        ),
        block_on_critical=True,
    )
    return QualityPolicyVersion(
        id=POLICY_ID,
        data_contract_id=CONTRACT_ID,
        version=1,
        status=DefinitionStatus.ACTIVE,
        check_specs=tuple(
            QualityPolicyCheckSpec(
                sequence=index,
                asset_check_definition_id=item.id,
                asset_check_code=item.code,
                asset_check_version=item.version,
                required=True,
            )
            for index, item in enumerate(selected, start=1)
        ),
        research_gate=gate,
        production_gate=gate,
        waiver_policy=QualityWaiverPolicy(
            enabled=False,
            allowed_approver_roles=(),
            allowed_purposes=(),
            max_duration_seconds=0,
            approval_required=False,
            distinct_approver_required=False,
        ),
        created_by="system:test",
        created_at=NOW,
        activated_at=NOW,
    )


def materialization_definition() -> MaterializationDefinition:
    selected_checks = checks()
    return MaterializationDefinition(
        id=DEFINITION_ID,
        data_contract_id=CONTRACT_ID,
        code=DefinitionCode("daily_fixture"),
        version=1,
        status=DefinitionStatus.ACTIVE,
        materialization_kind=MaterializationKind.INGESTION,
        transform_ref=TransformRegistryKey("daily_fixture"),
        transform_version=1,
        code_hash=CODE_HASH,
        parameter_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
        },
        default_parameters={},
        output_schema_hash=contract().schema_hash,  # type: ignore[arg-type]
        resource_policy=MaterializationResourcePolicy(
            memory_mb=64,
            timeout_seconds=30,
            max_rows=100,
            max_output_bytes=1_000_000,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey("daily_range"),
        asset_check_codes=tuple(item.code for item in selected_checks),
        deterministic=True,
        inputs=(
            MaterializationInput(
                input_name="daily_raw",
                sequence=1,
                input_kind=MaterializationInputKind.SOURCE_STREAM,
                stream_capability_code=CapabilityCode("equity_daily_bar"),
                upstream_asset_key=None,
                required=True,
                join_role=MaterializationJoinRole.PRIMARY,
                request_mapping={},
                selection_policy={},
                required_schema_hash=RAW_SCHEMA_HASH,
                allow_empty=False,
                completeness_rule={"mode": "complete"},
            ),
        ),
        created_by="system:test",
        created_at=NOW,
        activated_at=NOW,
    )


def asset_materialization(
    *,
    materialization_id: str = MATERIALIZATION_ID,
    run_id: str = RUN_ID,
) -> AssetMaterialization:
    return AssetMaterialization(
        id=materialization_id,
        run_id=run_id,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        quality_policy_version_id=POLICY_ID,
        materialization_definition_id=DEFINITION_ID,
        status=AssetMaterializationStatus.WRITING,
        coverage=None,
        partition_manifest_uri=None,
        partition_manifest_hash=None,
        row_count=0,
        byte_count=0,
        file_count=0,
        schema_hash=None,
        input_hash=None,
        final_check_summary={},
        created_at=NOW,
        finalized_at=None,
        lock_version=2,
    )


def batch(*, duplicate: bool = False) -> pa.RecordBatch:
    selected_contract = contract()
    schema = expected_arrow_schema(selected_contract)
    instruments = ["instrument-1", "instrument-1" if duplicate else "instrument-2"]
    trade_dates = [date(2026, 7, 29), date(2026, 7, 29)]
    return pa.RecordBatch.from_arrays(
        [
            pa.array(instruments, type=pa.string()),
            pa.array(trade_dates, type=pa.date32()),
            pa.array(
                [Decimal("10.2000"), Decimal("11.3000")],
                type=pa.decimal128(18, 4),
            ),
            pa.array([100, 200], type=pa.int64()),
            pa.array([NOW, NOW], type=pa.timestamp("us", tz="UTC")),
            pa.array([NOW, NOW], type=pa.timestamp("us", tz="UTC")),
        ],
        schema=schema,
    )


@dataclass
class MemoryState:
    contracts: dict[tuple[AssetKey, ContractVersion], DataContract]
    policies: dict[tuple[str, int], QualityPolicyVersion]
    definitions: dict[str, MaterializationDefinition]
    check_definitions: dict[tuple[AssetCheckCode, int], AssetCheckDefinition]
    materializations: dict[str, AssetMaterialization]
    partitions: dict[str, CanonicalPartition]
    check_results: dict[str, AssetCheckResult]
    snapshots: dict[str, object]


class ContractRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> DataContract | None:
        return self.state.contracts.get((asset_key, version))


class PolicyRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def get_revision(
        self,
        data_contract_id: str,
        version: int,
    ) -> QualityPolicyVersion | None:
        return self.state.policies.get((data_contract_id, version))


class DefinitionRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def get(self, definition_id: str) -> MaterializationDefinition | None:
        return self.state.definitions.get(definition_id)


class CheckDefinitionRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def get_revision(
        self,
        code: AssetCheckCode,
        version: int,
    ) -> AssetCheckDefinition | None:
        return self.state.check_definitions.get((code, version))


class MaterializationRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def get(self, materialization_id: str) -> AssetMaterialization | None:
        return self.state.materializations.get(materialization_id)

    def update_state(
        self,
        materialization: AssetMaterialization,
        *,
        expected_lock_version: int,
    ) -> bool:
        current = self.state.materializations.get(materialization.id)
        if current is None or current.lock_version != expected_lock_version:
            return False
        self.state.materializations[materialization.id] = materialization
        return True


class PartitionRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def append(self, partition: CanonicalPartition) -> None:
        if partition.id in self.state.partitions:
            raise DataPersistenceError("partition 重复。")
        self.state.partitions[partition.id] = partition

    def get(self, partition_id: str) -> CanonicalPartition | None:
        return self.state.partitions.get(partition_id)

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> tuple[CanonicalPartition, ...]:
        return tuple(
            item
            for item in self.state.partitions.values()
            if item.asset_materialization_id == asset_materialization_id
        )


class CheckResultRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def append(self, result: AssetCheckResult) -> None:
        if result.id in self.state.check_results:
            raise DataPersistenceError("check result 重复。")
        self.state.check_results[result.id] = result

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> tuple[AssetCheckResult, ...]:
        return tuple(
            item
            for item in self.state.check_results.values()
            if item.asset_materialization_id == asset_materialization_id
        )


class MemoryUnitOfWork:
    def __init__(self, factory: MemoryUnitOfWorkFactory) -> None:
        self.factory = factory
        source = factory.state
        self.working = MemoryState(
            contracts=copy(source.contracts),
            policies=copy(source.policies),
            definitions=copy(source.definitions),
            check_definitions=copy(source.check_definitions),
            materializations=copy(source.materializations),
            partitions=copy(source.partitions),
            check_results=copy(source.check_results),
            snapshots=copy(source.snapshots),
        )
        self.data_contracts = ContractRepository(self.working)
        self.quality_policy_versions = PolicyRepository(self.working)
        self.materialization_definitions = DefinitionRepository(self.working)
        self.asset_check_definitions = CheckDefinitionRepository(self.working)
        self.asset_materializations = MaterializationRepository(self.working)
        self.canonical_partitions = PartitionRepository(self.working)
        self.asset_check_results = CheckResultRepository(self.working)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def commit(self) -> None:
        if self.factory.fail_next_commit:
            self.factory.fail_next_commit = False
            raise DataPersistenceError("fixture commit failure")
        self.factory.state = self.working


class MemoryUnitOfWorkFactory:
    def __init__(self, state: MemoryState) -> None:
        self.state = state
        self.fail_next_commit = False

    def __call__(self) -> MemoryUnitOfWork:
        return MemoryUnitOfWork(self)


def state() -> MemoryState:
    selected_contract = contract()
    selected_policy = policy()
    selected_definition = materialization_definition()
    selected_checks = checks()
    return MemoryState(
        contracts={
            (AssetKey("cn_a_daily_bars"), ContractVersion(1)): selected_contract
        },
        policies={(CONTRACT_ID, 1): selected_policy},
        definitions={DEFINITION_ID: selected_definition},
        check_definitions={
            (item.code, item.version): item for item in selected_checks
        },
        materializations={MATERIALIZATION_ID: asset_materialization()},
        partitions={},
        check_results={},
        snapshots={},
    )


def request(
    selected_batch: pa.RecordBatch,
    *,
    partition_id: str = PARTITION_ID,
    materialization_id: str = MATERIALIZATION_ID,
    run_id: str = RUN_ID,
    raw_id: str = RAW_ID,
    raw_hash: ContentHash = RAW_HASH,
) -> CanonicalCommitRequest:
    selected_contract = contract()
    selected_policy = policy()
    selected_definition = materialization_definition()
    assert selected_contract.schema_hash is not None
    assert selected_contract.definition_hash is not None
    assert selected_policy.definition_hash is not None
    assert selected_definition.definition_hash is not None
    selected_scope = DataScope(
        TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
    )
    return CanonicalCommitRequest(
        partition_id=partition_id,
        asset_materialization_id=materialization_id,
        run_id=run_id,
        run_partition_id=RUN_PARTITION_ID,
        task_run_id=TASK_ID,
        data_asset_id=ASSET_ID,
        asset_key=AssetKey("cn_a_daily_bars"),
        data_contract_id=CONTRACT_ID,
        contract_version=ContractVersion(1),
        contract_schema_hash=selected_contract.schema_hash,
        contract_definition_hash=selected_contract.definition_hash,
        quality_policy_version_id=POLICY_ID,
        quality_policy_version=1,
        quality_policy_hash=selected_policy.definition_hash,
        definition=MaterializationDefinitionRef(
            materialization_definition_id=DEFINITION_ID,
            code=selected_definition.code,
            version=selected_definition.version,
            definition_hash=selected_definition.definition_hash,
        ),
        batches=(selected_batch,),
        inputs=(
            CanonicalInputRef(
                kind=CanonicalInputKind.RAW_OBJECT,
                object_id=raw_id,
                content_hash=raw_hash,
            ),
        ),
        partition_key=PartitionKey(
            {"market": "CN", "trade_date": "2026-07-29"}
        ),
        coverage=selected_scope,
        effective_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        known_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        ingested_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        source_provenance=(
            {
                "source_id": SOURCE_ID,
                "source_stream_id": STREAM_ID,
                "raw_object_id": raw_id,
            },
        ),
        release_channel=ReleaseChannel.PRODUCTION,
    )


def service(
    factory: MemoryUnitOfWorkFactory,
    root: Path,
    *,
    registry: AssetCheckEvaluatorRegistry | None = None,
) -> CanonicalCommitService:
    return CanonicalCommitService(
        uow_factory=factory,  # type: ignore[arg-type]
        object_store=LocalCanonicalObjectStore(root),
        check_runner=AssetCheckRunner(
            registry or build_default_asset_check_registry()
        ),
        clock=lambda: NOW,
    )


def object_path(root: Path, uri: str) -> Path:
    return root / uri.removeprefix("https://objects.local/")


def test_contract_preflight_fails_before_any_parquet_or_manifest_write(
    tmp_path: Path,
) -> None:
    factory = MemoryUnitOfWorkFactory(state())
    valid = batch()
    invalid = pa.RecordBatch.from_arrays(
        [*valid.columns, pa.array(["unexpected", "unexpected"])],
        names=[*valid.schema.names, "source_field"],
    )

    with pytest.raises(ContractPreflightError, match="字段数量"):
        service(factory, tmp_path).commit(request(invalid))

    assert list(tmp_path.rglob("*.parquet")) == []
    assert list(tmp_path.rglob("*.json")) == []
    assert factory.state.partitions == {}
    assert factory.state.check_results == {}
    assert factory.state.materializations[MATERIALIZATION_ID].status is (
        AssetMaterializationStatus.WRITING
    )


def test_non_nullable_data_violation_fails_before_storage(tmp_path: Path) -> None:
    valid = batch()
    invalid_close = pa.array(
        [Decimal("10.2000"), None],
        type=pa.decimal128(18, 4),
    )
    invalid = pa.RecordBatch.from_arrays(
        [
            valid.column(index)
            if valid.schema[index].name != "close"
            else invalid_close
            for index in range(valid.num_columns)
        ],
        schema=valid.schema,
    )
    factory = MemoryUnitOfWorkFactory(state())

    with pytest.raises(ContractPreflightError, match="非 nullable 字段 close"):
        service(factory, tmp_path).commit(request(invalid))

    assert not any(path.is_file() for path in tmp_path.rglob("*"))
    assert factory.state.partitions == {}


def test_passing_checks_commit_content_addressed_parquet_and_immutable_facts(
    tmp_path: Path,
) -> None:
    factory = MemoryUnitOfWorkFactory(state())
    command = request(batch())
    first = service(factory, tmp_path).commit(command)

    assert first.disposition is CanonicalDisposition.CANONICAL
    assert first.decision.blocked is False
    assert first.materialization.status is AssetMaterializationStatus.COMMITTED
    assert first.materialization.schema_hash == first.partition.arrow_schema_hash
    assert first.partition.object_uri.startswith(
        "https://objects.local/canonical/partitions/sha256/"
    )
    assert first.partition.data_contract_hash == contract().definition_hash
    assert len(first.check_results) == 2
    assert all(
        result.status is AssetCheckResultStatus.PASSED
        for result in first.check_results
    )
    parquet_path = object_path(tmp_path, first.partition.object_uri)
    manifest_path = object_path(
        tmp_path,
        first.materialization.partition_manifest_uri or "",
    )
    assert parquet_path.is_file()
    assert manifest_path.is_file()
    table = pq.read_table(parquet_path)
    assert table.num_rows == 2
    assert table.schema.metadata is not None
    assert (
        table.schema.metadata[b"wealth_quant.contract_schema_hash"]
        == command.contract_schema_hash.value.encode()
    )
    assert factory.state.partitions[PARTITION_ID] == first.partition
    assert factory.state.snapshots == {}

    replay = service(factory, tmp_path).commit(command)
    assert replay.idempotent_replay is True
    assert replay.partition == first.partition
    assert len(list(tmp_path.rglob("*.parquet"))) == 1


def test_quality_failure_is_quarantined_and_repair_creates_new_partition(
    tmp_path: Path,
) -> None:
    initial_state = state()
    factory = MemoryUnitOfWorkFactory(initial_state)
    commit_service = service(factory, tmp_path)
    failed = commit_service.commit(request(batch(duplicate=True)))

    assert failed.disposition is CanonicalDisposition.QUARANTINE
    assert failed.decision.blocked is True
    assert failed.materialization.status is AssetMaterializationStatus.QUARANTINED
    assert "/quarantine/partitions/" in failed.partition.object_uri
    failed_file = object_path(tmp_path, failed.partition.object_uri)
    failed_bytes = failed_file.read_bytes()
    assert any(
        result.status is AssetCheckResultStatus.FAILED
        for result in failed.check_results
    )
    assert factory.state.snapshots == {}

    repair_materialization_id = "96000000-0000-0000-0000-000000000002"
    repair_partition_id = "97000000-0000-0000-0000-000000000002"
    repair_run_id = "98000000-0000-0000-0000-000000000002"
    repair_raw_id = "9b000000-0000-0000-0000-000000000002"
    factory.state.materializations[repair_materialization_id] = asset_materialization(
        materialization_id=repair_materialization_id,
        run_id=repair_run_id,
    )
    repaired = commit_service.commit(
        request(
            batch(),
            partition_id=repair_partition_id,
            materialization_id=repair_materialization_id,
            run_id=repair_run_id,
            raw_id=repair_raw_id,
            raw_hash=stable_hash({"fixture": 2}),
        )
    )

    assert repaired.disposition is CanonicalDisposition.CANONICAL
    assert repaired.partition.id != failed.partition.id
    assert repaired.partition.file_hash != failed.partition.file_hash
    assert failed_file.read_bytes() == failed_bytes
    assert len(factory.state.partitions) == 2
    assert factory.state.snapshots == {}


def test_evaluator_registry_accepts_reviewed_custom_check_and_is_sealed() -> None:
    registry = build_default_asset_check_registry()
    with pytest.raises(Exception, match="已封存"):
        registry.register(
            RegisteredAssetCheckEvaluator(
                ref=AssetCheckEvaluatorRef("custom_business_rule"),
                evaluator=lambda context: AssetCheckEvaluation(metrics={}),
            )
        )

    custom = AssetCheckEvaluatorRegistry()

    def evaluator(_context: object) -> AssetCheckEvaluation:
        return AssetCheckEvaluation(
            metrics={"violation_count": 1},
            violations=(
                AssetCheckViolation(
                    code="business_rule_failed",
                    message="专属业务恒等式不成立。",
                    location={"partition": "fixture"},
                    observed_value=1,
                    expected_value=0,
                ),
            ),
        )

    custom.register(
        RegisteredAssetCheckEvaluator(
            ref=AssetCheckEvaluatorRef("custom_business_rule"),
            evaluator=evaluator,  # type: ignore[arg-type]
        )
    )
    custom.seal()
    definition = check_definition(
        check_id="95000000-0000-0000-0000-000000000003",
        code="custom_business_rule",
        evaluator_ref="custom_business_rule",
        dimension=QualityDimension.BUSINESS_RULE,
        parameters={},
    )
    spec = QualityPolicyCheckSpec(
        sequence=1,
        asset_check_definition_id=definition.id,
        asset_check_code=definition.code,
        asset_check_version=1,
        required=True,
    )
    selected_scope = DataScope(TimeRange(NOW, NOW + timedelta(days=1)))
    evaluated = AssetCheckRunner(custom).evaluate(
        contract=contract(),
        batches=(batch(),),
        partition_key=PartitionKey({"market": "CN"}),
        coverage=selected_scope,
        checks=((spec, definition),),
    )

    assert evaluated[0].status is AssetCheckResultStatus.FAILED
    assert evaluated[0].findings[0].code == "business_rule_failed"


def test_evaluator_exception_becomes_error_result_and_quarantine(
    tmp_path: Path,
) -> None:
    registry = AssetCheckEvaluatorRegistry()
    registry.register(
        RegisteredAssetCheckEvaluator(
            ref=AssetCheckEvaluatorRef("row_count"),
            evaluator=row_count_evaluator,
        )
    )

    def exploding_evaluator(_context: object) -> AssetCheckEvaluation:
        raise RuntimeError("upstream-secret-must-not-escape")

    registry.register(
        RegisteredAssetCheckEvaluator(
            ref=AssetCheckEvaluatorRef("unique_key"),
            evaluator=exploding_evaluator,  # type: ignore[arg-type]
        )
    )
    registry.seal()
    factory = MemoryUnitOfWorkFactory(state())

    result = service(factory, tmp_path, registry=registry).commit(request(batch()))

    assert result.disposition is CanonicalDisposition.QUARANTINE
    errored = tuple(
        item
        for item in result.check_results
        if item.status is AssetCheckResultStatus.ERROR
    )
    assert len(errored) == 1
    assert errored[0].result_message == "AssetCheck evaluator 执行失败。"
    assert "upstream-secret" not in repr(result)


def test_database_failure_leaves_no_visible_fact_and_same_request_recovers(
    tmp_path: Path,
) -> None:
    factory = MemoryUnitOfWorkFactory(state())
    factory.fail_next_commit = True
    command = request(batch())
    commit_service = service(factory, tmp_path)

    with pytest.raises(CanonicalPersistenceError, match="安全重试"):
        commit_service.commit(command)
    assert factory.state.partitions == {}
    assert factory.state.check_results == {}
    assert factory.state.materializations[MATERIALIZATION_ID].status is (
        AssetMaterializationStatus.WRITING
    )
    orphan_paths = sorted(
        path for path in tmp_path.rglob("*") if path.is_file()
    )
    assert len(orphan_paths) == 2

    recovered = commit_service.commit(command)
    assert recovered.materialization.status is AssetMaterializationStatus.COMMITTED
    assert len(factory.state.partitions) == 1
    assert sorted(path for path in tmp_path.rglob("*") if path.is_file()) == orphan_paths


def test_multi_partition_materialization_is_finalized_once_after_all_commits(
    tmp_path: Path,
) -> None:
    factory = MemoryUnitOfWorkFactory(state())
    commit_service = service(factory, tmp_path)
    first = replace(request(batch()), finalize_materialization=False)
    second = replace(
        request(
            batch(),
            partition_id="97000000-0000-0000-0000-000000000002",
            raw_id="9b000000-0000-0000-0000-000000000002",
            raw_hash=stable_hash({"fixture": 2}),
        ),
        finalize_materialization=False,
    )

    commit_service.commit(first)
    commit_service.commit(second)

    assert factory.state.materializations[MATERIALIZATION_ID].status is (
        AssetMaterializationStatus.WRITING
    )
    finalizer = AssetMaterializationFinalizer(
        uow_factory=factory,  # type: ignore[arg-type]
        object_store=LocalCanonicalObjectStore(tmp_path),
        clock=lambda: NOW + timedelta(minutes=1),
    )
    finalized = finalizer.finalize(
        FinalizeAssetMaterializationRequest(
            asset_materialization_id=MATERIALIZATION_ID,
            expected_partition_count=2,
        )
    )
    replay = finalizer.finalize(
        FinalizeAssetMaterializationRequest(
            asset_materialization_id=MATERIALIZATION_ID,
            expected_partition_count=2,
        )
    )

    assert finalized.materialization.status is AssetMaterializationStatus.COMMITTED
    assert finalized.materialization.file_count == 2
    assert finalized.materialization.row_count == 4
    assert finalized.materialization.final_check_summary["partition_count"] == 2
    assert replay.idempotent_replay is True
    assert replay.materialization == finalized.materialization


def test_dm25_modules_have_no_legacy_or_snapshot_write_path() -> None:
    module_paths = (
        API_ROOT / "app/application/data/contract_preflight.py",
        API_ROOT / "app/application/data/quality_runner.py",
        API_ROOT / "app/application/data/commands/canonical_commit.py",
        API_ROOT / "app/infrastructure/data/canonical_object_store.py",
    )
    forbidden_prefixes = (
        "app.datahub",
        "app.models",
        "app.services",
        "sqlalchemy",
    )
    for module_path in module_paths:
        source = module_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported.update(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        assert not any(
            module == prefix or module.startswith(f"{prefix}.")
            for module in imported
            for prefix in forbidden_prefixes
        )
        assert "dataset_snapshots.append" not in source
        assert "Session(" not in source
