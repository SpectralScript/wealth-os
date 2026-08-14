from __future__ import annotations

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

import pytest

from app.application.data import (
    AssetDefinitionCompiler,
    DefinitionDependencyCycleError,
    DefinitionRegistry,
    DuplicateDefinitionKeyError,
    IncompatibleDefinitionSchemaError,
    MissingDefinitionReferenceError,
    NonDeterministicDefinitionError,
)
from app.domain.data import (
    AssetCheckCode,
    AssetCheckDefinition,
    AssetCheckEvaluatorRef,
    AssetCheckExecutionPhase,
    AssetCheckTargetKind,
    AssetDefinition,
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    CapabilityCode,
    ContentHash,
    ContractCompatibility,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DefinitionCode,
    DefinitionStatus,
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationKind,
    MaterializationResourcePolicy,
    PartitionPlannerRegistryKey,
    QualityDimension,
    QualitySeverity,
    TransformRegistryKey,
    canonical_json,
)

CREATED_AT = datetime(2026, 7, 29, tzinfo=UTC)
STREAM_SCHEMA_HASH = ContentHash(f"sha256:{'a' * 64}")
CODE_HASH = ContentHash(f"sha256:{'b' * 64}")
INCOMPATIBLE_SCHEMA_HASH = ContentHash(f"sha256:{'f' * 64}")
SCHEMA_FIELDS: list[dict[str, object]] = [
    {
        "name": "entity_id",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "实体标识。",
    },
    {
        "name": "effective_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "业务生效时间。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "系统可知时间。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "平台写入时间。",
    },
]


def _uuid(label: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"wealth-quant-definition-test:{label}"))


def _asset_definition(
    asset_key: str,
    *,
    upstream_asset_key: str | None = None,
    required_schema_hash: ContentHash | None = None,
    materialization_code: str | None = None,
    name: str | None = None,
    include_check: bool = False,
    contract_version: int = 1,
    materialization_version: int = 1,
    check_version: int = 1,
) -> AssetDefinition:
    asset_id = _uuid(f"{asset_key}:asset")
    contract_id = _uuid(
        f"{asset_key}:contract"
        if contract_version == 1
        else f"{asset_key}:contract:{contract_version}"
    )
    asset = DataAsset(
        id=asset_id,
        asset_key=AssetKey(asset_key),
        name=name or asset_key,
        description="用于验证定义编译器的最小资产。",
        domain="compiler_fixture",
        owner="team:data-platform",
        asset_kind=AssetKind.DERIVED if upstream_asset_key else AssetKind.REFERENCE,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.PRIVATE,
        status=AssetStatus.ACTIVE,
        created_at=CREATED_AT,
    )
    contract = DataContract(
        id=contract_id,
        data_asset_id=asset_id,
        version=ContractVersion(contract_version),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": SCHEMA_FIELDS},
        primary_key=("entity_id",),
        entity_keys=("entity_id",),
        grain={"description": "每个实体一行"},
        partition_spec={"fields": ["effective_at"], "transform": "day"},
        sort_spec={"fields": ["entity_id"]},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="event",
        currency_semantics={"mode": "not_applicable"},
        normalization_semantics={},
        contract_constraints={"unique": ["entity_id"]},
        freshness_policy={},
        retention_policy={"canonical": "indefinite"},
        storage_policy={"format": "parquet"},
        preview_policy={"max_rows": 20},
        access_policy={"purposes": ["research"]},
        default_quality_policy_version_id=None,
        compatibility=(None if contract_version == 1 else ContractCompatibility.BACKWARD),
        created_by="system:definition-compiler",
        published_at=None,
        created_at=CREATED_AT,
    )
    assert contract.schema_hash is not None

    if upstream_asset_key is None:
        input_definition = MaterializationInput(
            input_name="source_rows",
            sequence=1,
            input_kind=MaterializationInputKind.SOURCE_STREAM,
            stream_capability_code=CapabilityCode("compiler_fixture_rows"),
            upstream_asset_key=None,
            required=True,
            join_role=MaterializationJoinRole.PRIMARY,
            request_mapping={},
            selection_policy={},
            required_schema_hash=STREAM_SCHEMA_HASH,
            allow_empty=False,
            completeness_rule={"mode": "all_rows"},
        )
        kind = MaterializationKind.INGESTION
    else:
        assert required_schema_hash is not None
        input_definition = MaterializationInput(
            input_name="upstream_snapshot",
            sequence=1,
            input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
            stream_capability_code=None,
            upstream_asset_key=AssetKey(upstream_asset_key),
            required=True,
            join_role=MaterializationJoinRole.PRIMARY,
            request_mapping={},
            selection_policy={"scope_alignment": "exact"},
            required_schema_hash=required_schema_hash,
            allow_empty=False,
            completeness_rule={"mode": "all_partitions"},
        )
        kind = MaterializationKind.TRANSFORMATION

    materialization = MaterializationDefinition(
        id=_uuid(
            f"{asset_key}:materialization"
            if materialization_version == 1
            else f"{asset_key}:materialization:{materialization_version}"
        ),
        data_contract_id=contract_id,
        code=DefinitionCode(materialization_code or f"build_{asset_key}"),
        version=materialization_version,
        status=DefinitionStatus.DRAFT,
        materialization_kind=kind,
        transform_ref=TransformRegistryKey(f"transform_{asset_key}"),
        transform_version=1,
        code_hash=CODE_HASH,
        parameter_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        default_parameters={},
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=256,
            timeout_seconds=60,
            max_rows=10_000,
            max_output_bytes=16_777_216,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey("single_partition_planner"),
        asset_check_codes=(AssetCheckCode(f"check_{asset_key}"),) if include_check else (),
        deterministic=True,
        inputs=(input_definition,),
        created_by="system:definition-compiler",
        created_at=CREATED_AT,
        activated_at=None,
    )
    checks = (
        (
            AssetCheckDefinition(
                id=_uuid(
                    f"{asset_key}:check"
                    if check_version == 1
                    else f"{asset_key}:check:{check_version}"
                ),
                code=AssetCheckCode(f"check_{asset_key}"),
                version=check_version,
                status=DefinitionStatus.DRAFT,
                target_kind=AssetCheckTargetKind.ASSET,
                target_ref={"data_asset_id": asset_id},
                quality_dimension=QualityDimension.COMPLETENESS,
                evaluator_ref=AssetCheckEvaluatorRef("non_empty_asset"),
                parameters={"minimum_rows": 1},
                default_severity=QualitySeverity.ERROR,
                execution_phase=AssetCheckExecutionPhase.PRE_RELEASE,
                evidence_schema={"type": "object", "required": ["row_count"]},
                created_by="system:definition-compiler",
                created_at=CREATED_AT,
                activated_at=None,
            ),
        )
        if include_check
        else ()
    )
    return AssetDefinition(
        asset=asset,
        contract=contract,
        materializations=(materialization,),
        checks=checks,
    )


def _register(
    registry: DefinitionRegistry,
    definition: AssetDefinition,
) -> None:
    registry.register(definition.asset.asset_key, lambda: definition)


def test_compiler_produces_stable_topological_artifact_and_hash() -> None:
    upstream = _asset_definition("example_entities", include_check=True)
    assert upstream.contract.schema_hash is not None
    downstream = _asset_definition(
        "example_features",
        upstream_asset_key="example_entities",
        required_schema_hash=upstream.contract.schema_hash,
    )
    first_registry = DefinitionRegistry()
    _register(first_registry, downstream)
    _register(first_registry, upstream)
    second_registry = DefinitionRegistry()
    _register(second_registry, upstream)
    _register(second_registry, downstream)

    compiler = AssetDefinitionCompiler()
    first = compiler.compile(first_registry)
    second = compiler.compile(second_registry)

    assert [item.asset_key.value for item in first.assets] == [
        "example_entities",
        "example_features",
    ]
    assert first.assets[1].direct_dependencies == (AssetKey("example_entities"),)
    assert first.assets[1].definition_hash == downstream.definition_hash
    assert first.assets[0].definition.checks[0].code == AssetCheckCode("check_example_entities")
    assert first.catalog_hash == second.catalog_hash
    assert (
        first.catalog_hash.value
        == "sha256:080961663646047095b42641903af0fd48a5fb01e477546c5af2d9da68ed64cd"
    )
    assert canonical_json(first) == canonical_json(second)
    assert first.get(AssetKey("example_features")) == first.assets[1]


def test_registry_rejects_duplicate_asset_key() -> None:
    definition = _asset_definition("example_entities")
    registry = DefinitionRegistry()
    _register(registry, definition)

    with pytest.raises(DuplicateDefinitionKeyError, match="重复 asset_key"):
        _register(registry, definition)


def test_registry_supports_typed_provider_decorator() -> None:
    definition = _asset_definition("decorated_asset")
    registry = DefinitionRegistry()

    @registry.provider(AssetKey("decorated_asset"))
    def provide_definition() -> AssetDefinition:
        return definition

    assert provide_definition() is definition
    assert AssetDefinitionCompiler().compile(registry).assets[0].definition is definition


def test_compiler_rejects_duplicate_global_definition_key() -> None:
    first = _asset_definition(
        "example_entities",
        materialization_code="shared_materialization",
    )
    second = _asset_definition(
        "example_prices",
        materialization_code="shared_materialization",
    )
    registry = DefinitionRegistry()
    _register(registry, first)
    _register(registry, second)

    with pytest.raises(DuplicateDefinitionKeyError, match="code/version"):
        AssetDefinitionCompiler().compile(registry)


def test_compiler_rejects_missing_upstream_reference() -> None:
    definition = _asset_definition(
        "example_features",
        upstream_asset_key="missing_entities",
        required_schema_hash=STREAM_SCHEMA_HASH,
    )
    registry = DefinitionRegistry()
    _register(registry, definition)

    with pytest.raises(MissingDefinitionReferenceError, match="missing_entities"):
        AssetDefinitionCompiler().compile(registry)


def test_compiler_rejects_incompatible_upstream_schema() -> None:
    upstream = _asset_definition("example_entities")
    downstream = _asset_definition(
        "example_features",
        upstream_asset_key="example_entities",
        required_schema_hash=INCOMPATIBLE_SCHEMA_HASH,
    )
    registry = DefinitionRegistry()
    _register(registry, upstream)
    _register(registry, downstream)

    with pytest.raises(IncompatibleDefinitionSchemaError, match="要求"):
        AssetDefinitionCompiler().compile(registry)


def test_compiler_rejects_dependency_cycle() -> None:
    schema_hash = _asset_definition("schema_probe").contract.schema_hash
    assert schema_hash is not None
    first = _asset_definition(
        "cycle_first",
        upstream_asset_key="cycle_second",
        required_schema_hash=schema_hash,
    )
    second = _asset_definition(
        "cycle_second",
        upstream_asset_key="cycle_first",
        required_schema_hash=schema_hash,
    )
    registry = DefinitionRegistry()
    _register(registry, first)
    _register(registry, second)

    with pytest.raises(DefinitionDependencyCycleError, match="存在环"):
        AssetDefinitionCompiler().compile(registry)


def test_compiler_rejects_non_deterministic_provider() -> None:
    registry = DefinitionRegistry()
    call_count = 0

    def unstable_provider() -> AssetDefinition:
        nonlocal call_count
        call_count += 1
        return _asset_definition(
            "unstable_asset",
            name=f"不稳定资产 {call_count}",
        )

    registry.register(AssetKey("unstable_asset"), unstable_provider)

    with pytest.raises(NonDeterministicDefinitionError, match="非确定性"):
        AssetDefinitionCompiler().compile(registry)
