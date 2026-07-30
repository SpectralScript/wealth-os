from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.data import MaterializationDefinitionRepository
from app.domain.data import (
    AssetCheckCode,
    AssetKey,
    CapabilityCode,
    ContentHash,
    ContractVersion,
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
    TransformRegistryKey,
    validate_materialization_contract,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataAssetModel,
    DataContractModel,
    DataPlatformBase,
    MaterializationDefinitionModel,
    MaterializationInputModel,
    MaterializationRevisionMutationError,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = (
    API_ROOT / "alembic/versions/20260729_0097_materialization_definitions.py"
)

ASSET_ID = "61000000-0000-0000-0000-000000000001"
UPSTREAM_ASSET_ID = "61000000-0000-0000-0000-000000000002"
CONTRACT_ID = "62000000-0000-0000-0000-000000000001"
DEFINITION_ID = "63000000-0000-0000-0000-000000000001"
CREATED_AT = datetime(2026, 7, 29, 11, tzinfo=UTC)
SCHEMA_FIELDS: list[dict[str, object]] = [
    {
        "name": "instrument_id",
        "type": "uuid",
        "unit": None,
        "nullable": False,
        "description": "永久证券标识。",
    },
    {
        "name": "effective_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "事实生效时间。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "事实已知时间。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "平台入库时间。",
    },
]
PARAMETER_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "page_size": {
            "type": "integer",
            "minimum": 1,
            "maximum": 10_000,
        },
        "include_suspended": {"type": "boolean"},
    },
    "required": ["page_size"],
}


def data_contract() -> DataContract:
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": SCHEMA_FIELDS},
        primary_key=("instrument_id", "effective_at"),
        entity_keys=("instrument_id",),
        grain={"description": "每个证券每个业务时点一行"},
        partition_spec={"fields": ["effective_at"]},
        sort_spec={"fields": ["instrument_id", "effective_at"]},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={"mode": "not_applicable"},
        normalization_semantics={},
        contract_constraints={},
        freshness_policy={},
        retention_policy={"canonical": "indefinite"},
        storage_policy={"format": "parquet"},
        preview_policy={"max_rows": 100},
        access_policy={"purposes": ["research"]},
        default_quality_policy_version_id=None,
        compatibility=None,
        created_by="system:catalog",
        published_at=None,
        created_at=CREATED_AT,
    )


def source_input(**overrides: object) -> MaterializationInput:
    values: dict[str, object] = {
        "input_name": "bars",
        "sequence": 1,
        "input_kind": MaterializationInputKind.SOURCE_STREAM,
        "stream_capability_code": CapabilityCode("equity_daily_bar"),
        "upstream_asset_key": None,
        "required": True,
        "join_role": MaterializationJoinRole.PRIMARY,
        "request_mapping": {
            "start": {"from_scope": "effective_start"},
            "end": {"from_scope": "effective_end"},
        },
        "selection_policy": {"coverage": "requested_scope"},
        "required_schema_hash": ContentHash(f"sha256:{'a' * 64}"),
        "allow_empty": False,
        "completeness_rule": {"mode": "all_pages"},
    }
    values.update(overrides)
    return MaterializationInput(**values)  # type: ignore[arg-type]


def upstream_input(**overrides: object) -> MaterializationInput:
    values: dict[str, object] = {
        "input_name": "identities",
        "sequence": 2,
        "input_kind": MaterializationInputKind.ASSET_SNAPSHOT,
        "stream_capability_code": None,
        "upstream_asset_key": AssetKey("cn_a_instruments"),
        "required": True,
        "join_role": MaterializationJoinRole.LOOKUP,
        "request_mapping": {},
        "selection_policy": {"scope_alignment": "entity_keys"},
        "required_schema_hash": ContentHash(f"sha256:{'b' * 64}"),
        "allow_empty": False,
        "completeness_rule": {"mode": "all_entities"},
    }
    values.update(overrides)
    return MaterializationInput(**values)  # type: ignore[arg-type]


def materialization_definition(**overrides: object) -> MaterializationDefinition:
    contract = data_contract()
    assert contract.schema_hash is not None
    values: dict[str, object] = {
        "id": DEFINITION_ID,
        "data_contract_id": CONTRACT_ID,
        "code": DefinitionCode("tushare_daily_bars"),
        "version": 1,
        "status": DefinitionStatus.DRAFT,
        "materialization_kind": MaterializationKind.INGESTION,
        "transform_ref": TransformRegistryKey("tushare_daily_bars_transform"),
        "transform_version": 2,
        "code_hash": ContentHash(f"sha256:{'c' * 64}"),
        "parameter_schema": PARAMETER_SCHEMA,
        "default_parameters": {"page_size": 5000, "include_suspended": True},
        "output_schema_hash": contract.schema_hash,
        "resource_policy": MaterializationResourcePolicy(
            memory_mb=1024,
            timeout_seconds=900,
            max_rows=5_000_000,
            max_output_bytes=2_147_483_648,
        ),
        "partition_planner_ref": PartitionPlannerRegistryKey("daily_range_planner"),
        "asset_check_codes": (
            AssetCheckCode("primary_key_unique"),
            AssetCheckCode("tritemporal_complete"),
        ),
        "deterministic": True,
        "inputs": (source_input(), upstream_input()),
        "created_by": "system:catalog",
        "created_at": CREATED_AT,
        "activated_at": None,
    }
    values.update(overrides)
    return MaterializationDefinition(**values)  # type: ignore[arg-type]


def asset_model(
    *,
    asset_id: str = ASSET_ID,
    asset_key: str = "cn_a_daily_bars",
) -> DataAssetModel:
    return DataAssetModel(
        id=asset_id,
        asset_key=asset_key,
        name=asset_key,
        description="测试资产。",
        domain="market_data",
        owner="system:test",
        asset_kind="timeseries",
        classification="internal",
        visibility="private",
        status="active",
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
    )


def contract_model() -> DataContractModel:
    contract = data_contract()
    assert contract.schema_hash is not None
    assert contract.definition_hash is not None
    return DataContractModel(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=1,
        status="draft",
        schema_definition={"fields": SCHEMA_FIELDS},
        schema_hash=contract.schema_hash.value,
        primary_key=["instrument_id", "effective_at"],
        entity_keys=["instrument_id"],
        grain={"description": "每个证券每个业务时点一行"},
        partition_spec={"fields": ["effective_at"]},
        sort_spec={"fields": ["instrument_id", "effective_at"]},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={"mode": "not_applicable"},
        normalization_semantics={},
        contract_constraints={},
        freshness_policy={},
        retention_policy={"canonical": "indefinite"},
        storage_policy={"format": "parquet"},
        preview_policy={"max_rows": 100},
        access_policy={"purposes": ["research"]},
        compatibility=None,
        definition_hash=contract.definition_hash.value,
        created_by="system:catalog",
        created_at=CREATED_AT,
    )


def definition_model(**overrides: object) -> MaterializationDefinitionModel:
    definition = materialization_definition()
    assert definition.definition_hash is not None
    values: dict[str, object] = {
        "id": DEFINITION_ID,
        "data_contract_id": CONTRACT_ID,
        "code": "tushare_daily_bars",
        "version": 1,
        "status": "active",
        "materialization_kind": "ingestion",
        "transform_ref": "tushare_daily_bars_transform",
        "transform_version": 2,
        "code_hash": f"sha256:{'c' * 64}",
        "parameter_schema": PARAMETER_SCHEMA,
        "default_parameters": {"page_size": 5000},
        "output_schema_hash": definition.output_schema_hash.value,
        "resource_policy": {
            "memory_mb": 1024,
            "timeout_seconds": 900,
            "max_rows": 5_000_000,
            "max_output_bytes": 2_147_483_648,
        },
        "partition_planner_ref": "daily_range_planner",
        "asset_check_codes": ["primary_key_unique"],
        "deterministic": True,
        "definition_hash": definition.definition_hash.value,
        "created_by": "system:catalog",
        "created_at": CREATED_AT,
        "activated_at": CREATED_AT,
    }
    values.update(overrides)
    return MaterializationDefinitionModel(**values)


def input_model(
    *,
    definition_id: str = DEFINITION_ID,
    **overrides: object,
) -> MaterializationInputModel:
    values: dict[str, object] = {
        "materialization_definition_id": definition_id,
        "input_name": "bars",
        "sequence": 1,
        "input_kind": "source_stream",
        "stream_capability_code": "equity_daily_bar",
        "upstream_asset_key": None,
        "required": True,
        "join_role": "primary",
        "request_mapping": {"start": {"from_scope": "effective_start"}},
        "selection_policy": {"coverage": "requested_scope"},
        "required_schema_hash": f"sha256:{'a' * 64}",
        "allow_empty": False,
        "completeness_rule": {"mode": "all_pages"},
    }
    values.update(overrides)
    return MaterializationInputModel(**values)


def test_registry_keys_reject_import_paths_and_resource_policy_is_bounded() -> None:
    with pytest.raises(ValueError, match="snake_case"):
        TransformRegistryKey("app.assets.daily:transform")
    with pytest.raises(ValueError, match="snake_case"):
        PartitionPlannerRegistryKey("app.planners:daily")
    with pytest.raises(ValueError, match="memory_mb"):
        MaterializationResourcePolicy(
            memory_mb=32,
            timeout_seconds=10,
            max_rows=100,
            max_output_bytes=1000,
        )


def test_definition_freezes_parameter_contract_inputs_and_hash() -> None:
    definition = materialization_definition()

    assert definition.definition_hash is not None
    assert definition.inputs[0].input_name == "bars"
    assert definition.inputs[1].upstream_asset_key == AssetKey("cn_a_instruments")
    assert definition.resource_policy.max_rows == 5_000_000
    with pytest.raises(TypeError):
        definition.default_parameters["page_size"] = 1  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        definition.transform_version = 3  # type: ignore[misc]

    changed = replace(
        definition,
        default_parameters={"page_size": 1000},
        definition_hash=None,
    )
    assert changed.definition_hash != definition.definition_hash
    assert "default_parameters" not in definition.to_log_value()


def test_parameter_schema_and_definition_json_reject_secret_and_runtime_state() -> None:
    with pytest.raises(ValueError, match="additionalProperties=false"):
        materialization_definition(
            parameter_schema={
                "type": "object",
                "properties": {"page_size": {"type": "integer"}},
            }
        )
    with pytest.raises(ValueError, match="凭证"):
        materialization_definition(
            parameter_schema={
                "type": "object",
                "additionalProperties": False,
                "properties": {"api_token": {"type": "string"}},
            },
            default_parameters={},
        )
    with pytest.raises(ValueError, match="默认值不符合"):
        materialization_definition(default_parameters={"page_size": "5000"})
    with pytest.raises(ValueError, match="release head"):
        source_input(selection_policy={"release_head": "research"})
    with pytest.raises(ValueError, match="运行时选择"):
        source_input(request_mapping={"source_id": "source-1"})


def test_input_target_and_materialization_kind_are_strictly_separated() -> None:
    with pytest.raises(ValueError, match="stream_capability_code"):
        source_input(stream_capability_code=None)
    with pytest.raises(ValueError, match="upstream_asset_key"):
        upstream_input(upstream_asset_key=None)
    with pytest.raises(ValueError, match="request_mapping"):
        upstream_input(request_mapping={"start": "effective_start"})
    with pytest.raises(ValueError, match="只能读取"):
        materialization_definition(materialization_kind=MaterializationKind.TRANSFORMATION)

    transformation = materialization_definition(
        materialization_kind=MaterializationKind.TRANSFORMATION,
        inputs=(
            replace(
                upstream_input(
                    input_name="bars",
                    sequence=1,
                    join_role=MaterializationJoinRole.PRIMARY,
                )
            ),
            upstream_input(),
        ),
    )
    assert all(
        item.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
        for item in transformation.inputs
    )


def test_definition_requires_ordered_unique_inputs_and_one_required_primary() -> None:
    with pytest.raises(ValueError, match="sequence=1..N"):
        materialization_definition(
            inputs=(source_input(sequence=2), upstream_input(sequence=3))
        )
    with pytest.raises(ValueError, match="input_name"):
        materialization_definition(
            inputs=(source_input(), upstream_input(input_name="bars"))
        )
    with pytest.raises(ValueError, match="恰有一个"):
        materialization_definition(
            inputs=(
                source_input(join_role=MaterializationJoinRole.LOOKUP),
                upstream_input(),
            )
        )


def test_testing_lifecycle_and_contract_schema_binding() -> None:
    definition = materialization_definition()
    testing = definition.transition(DefinitionStatus.TESTING, occurred_at=CREATED_AT)
    active = testing.transition(DefinitionStatus.ACTIVE, occurred_at=CREATED_AT)

    assert testing.activated_at is None
    assert active.activated_at == CREATED_AT
    validate_materialization_contract(active, data_contract())
    with pytest.raises(ValueError, match="不允许"):
        active.transition(DefinitionStatus.TESTING, occurred_at=CREATED_AT)
    with pytest.raises(ValueError, match="schema_hash"):
        validate_materialization_contract(
            replace(
                active,
                output_schema_hash=ContentHash(f"sha256:{'f' * 64}"),
                definition_hash=None,
            ),
            data_contract(),
        )


def test_repository_treats_definition_and_inputs_as_one_revisioned_aggregate() -> None:
    methods = {
        name
        for name, value in MaterializationDefinitionRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }

    assert methods == {
        "add_revision",
        "get",
        "get_revision",
        "list_active_for_contract",
        "list_asset_dependencies_for_stream_capabilities",
        "list_for_asset",
        "list_revisions",
        "transition_status",
        "update_draft",
    }
    assert "save" not in methods
    assert "delete" not in methods


def test_orm_has_only_capability_or_upstream_asset_inputs() -> None:
    definition_table = cast(sa.Table, MaterializationDefinitionModel.__table__)
    input_table = cast(sa.Table, MaterializationInputModel.__table__)
    prohibited = {
        "credential_ref",
        "queue",
        "queue_name",
        "release_channel",
        "release_head",
        "snapshot_id",
        "source_id",
        "source_stream_id",
    }

    assert definition_table.schema == DATA_PLATFORM_SCHEMA
    assert input_table.schema == DATA_PLATFORM_SCHEMA
    assert prohibited.isdisjoint(
        set(definition_table.columns.keys()) | set(input_table.columns.keys())
    )
    assert {
        foreign_key.target_fullname for foreign_key in definition_table.foreign_keys
    } == {"data_platform.data_contracts.id"}
    assert {foreign_key.target_fullname for foreign_key in input_table.foreign_keys} == {
        "data_platform.data_assets.asset_key",
        "data_platform.materialization_definitions.id",
    }
    assert {index.name for index in definition_table.indexes if index.unique} == {
        "uq_materialization_definitions_active_code"
    }


def test_sqlite_orm_freezes_active_definition_and_its_inputs() -> None:
    engine = sa.create_engine("sqlite://")
    mapped_engine = engine.execution_options(
        **data_platform_execution_options("sqlite", test_mode=True)
    )
    tables = [
        cast(sa.Table, DataAssetModel.__table__),
        cast(sa.Table, DataContractModel.__table__),
        cast(sa.Table, MaterializationDefinitionModel.__table__),
        cast(sa.Table, MaterializationInputModel.__table__),
    ]
    try:
        DataPlatformBase.metadata.create_all(mapped_engine, tables=tables)
        with Session(mapped_engine) as session:
            session.add_all(
                [
                    asset_model(),
                    asset_model(
                        asset_id=UPSTREAM_ASSET_ID,
                        asset_key="cn_a_instruments",
                    ),
                    contract_model(),
                    definition_model(status="draft", activated_at=None),
                    input_model(),
                ]
            )
            session.commit()

            definition = session.get(MaterializationDefinitionModel, DEFINITION_ID)
            assert definition is not None
            definition.status = "testing"
            session.commit()
            definition.status = "active"
            session.commit()
            assert definition.activated_at is not None

            definition.transform_version = 3
            with pytest.raises(MaterializationRevisionMutationError, match="新 version"):
                session.commit()
            session.rollback()

            materialization_input = session.get(
                MaterializationInputModel,
                (DEFINITION_ID, "bars"),
            )
            assert materialization_input is not None
            materialization_input.selection_policy = {"coverage": "full_market"}
            with pytest.raises(MaterializationRevisionMutationError, match="只有 draft"):
                session.commit()
            session.rollback()

            session.add(
                definition_model(
                    id="63000000-0000-0000-0000-000000000002",
                    version=2,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            session.add(
                definition_model(
                    id="63000000-0000-0000-0000-000000000003",
                    code="akshare_daily_bars",
                )
            )
            session.commit()
            active_count = session.scalar(
                sa.select(sa.func.count(MaterializationDefinitionModel.id)).where(
                    MaterializationDefinitionModel.data_contract_id == CONTRACT_ID,
                    MaterializationDefinitionModel.status == "active",
                )
            )
            assert active_count == 2
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine, tables=list(reversed(tables)))
        mapped_engine.dispose()
        engine.dispose()


def test_sqlite_database_rejects_input_with_two_or_zero_target_kinds() -> None:
    engine = sa.create_engine("sqlite://")

    @sa.event.listens_for(engine, "connect")
    def _enable_foreign_keys(
        dbapi_connection: object,
        _connection_record: object,
    ) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    mapped_engine = engine.execution_options(
        **data_platform_execution_options("sqlite", test_mode=True)
    )
    tables = [
        cast(sa.Table, DataAssetModel.__table__),
        cast(sa.Table, DataContractModel.__table__),
        cast(sa.Table, MaterializationDefinitionModel.__table__),
        cast(sa.Table, MaterializationInputModel.__table__),
    ]
    try:
        DataPlatformBase.metadata.create_all(mapped_engine, tables=tables)
        with Session(mapped_engine) as session:
            session.add_all(
                [
                    asset_model(),
                    contract_model(),
                    definition_model(status="draft", activated_at=None),
                ]
            )
            session.commit()
            session.add(
                input_model(
                    stream_capability_code="equity_daily_bar",
                    upstream_asset_key="cn_a_daily_bars",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine, tables=list(reversed(tables)))
        mapped_engine.dispose()
        engine.dispose()


def test_migration_creates_only_design_time_materialization_tables_and_guards() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert '"materialization_definitions"' in source
    assert '"materialization_inputs"' in source
    assert "trg_materialization_definitions_protect" in source
    assert "trg_materialization_inputs_protect" in source
    assert "active MaterializationDefinition 不可改写" in source
    assert '"source_selection_policies"' not in source
    assert '"run_id"' not in source
    assert '"queue"' not in source
    assert '"release_head"' not in source
