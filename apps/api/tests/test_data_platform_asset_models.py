from __future__ import annotations

from collections.abc import Mapping
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.data import DataAssetRepository, DataContractRepository
from app.domain.data import (
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    ContractCompatibility,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DefinitionStatus,
    assess_contract_compatibility,
    validate_successor_contract,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    AssetIdentityMutationError,
    ContractRevisionMutationError,
    DataAssetModel,
    DataContractModel,
    DataPlatformBase,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0096_data_assets_contracts.py"

ASSET_ID = "51000000-0000-0000-0000-000000000001"
CONTRACT_ID = "52000000-0000-0000-0000-000000000001"
CREATED_AT = datetime(2026, 7, 29, 10, tzinfo=UTC)

BASE_FIELDS: list[dict[str, object]] = [
    {
        "name": "instrument_id",
        "type": "uuid",
        "unit": None,
        "nullable": False,
        "description": "跨来源永久证券标识。",
    },
    {
        "name": "trading_date",
        "type": "date",
        "unit": None,
        "nullable": False,
        "description": "行情所属交易日。",
    },
    {
        "name": "effective_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "业务事实生效时间。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "系统可知该事实的时间。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "事实写入数据平台的时间。",
    },
    {
        "name": "close_price",
        "type": "decimal(20,6)",
        "unit": "CNY",
        "nullable": False,
        "description": "未复权收盘价。",
    },
]


def data_asset(**overrides: object) -> DataAsset:
    values: dict[str, object] = {
        "id": ASSET_ID,
        "asset_key": AssetKey("cn_a_daily_bars"),
        "name": "中国 A 股日行情",
        "description": "来源无关的规范化日频行情。",
        "domain": "market_data",
        "owner": "team:quant-data",
        "asset_kind": AssetKind.TIMESERIES,
        "classification": DataClassification.INTERNAL,
        "visibility": AssetVisibility.ORGANIZATION,
        "status": AssetStatus.ACTIVE,
        "created_at": CREATED_AT,
    }
    values.update(overrides)
    return DataAsset(**values)  # type: ignore[arg-type]


def data_contract(**overrides: object) -> DataContract:
    values: dict[str, object] = {
        "id": CONTRACT_ID,
        "data_asset_id": ASSET_ID,
        "version": ContractVersion(1),
        "status": DefinitionStatus.DRAFT,
        "schema_definition": {"fields": BASE_FIELDS},
        "primary_key": ("instrument_id", "trading_date"),
        "entity_keys": ("instrument_id",),
        "grain": {"description": "每个证券每个交易日一行"},
        "partition_spec": {"fields": ["trading_date"], "transform": "month"},
        "sort_spec": {"fields": ["instrument_id", "trading_date"]},
        "effective_time_field": "effective_at",
        "known_time_field": "known_at",
        "ingested_time_field": "ingested_at",
        "timezone": "Asia/Shanghai",
        "frequency": "1d",
        "currency_semantics": {"mode": "field_unit"},
        "normalization_semantics": {"price_adjustment": "unadjusted"},
        "contract_constraints": {"unique": ["instrument_id", "trading_date"]},
        "freshness_policy": {"max_lag": "P1D"},
        "retention_policy": {"canonical": "indefinite"},
        "storage_policy": {"format": "parquet", "compression": "zstd"},
        "preview_policy": {"max_rows": 100},
        "access_policy": {"purposes": ["research", "production"]},
        "default_quality_policy_version_id": None,
        "compatibility": None,
        "created_by": "user:catalog-admin",
        "published_at": None,
        "created_at": CREATED_AT,
    }
    values.update(overrides)
    return DataContract(**values)  # type: ignore[arg-type]


def asset_model(**overrides: object) -> DataAssetModel:
    values: dict[str, object] = {
        "id": ASSET_ID,
        "asset_key": "cn_a_daily_bars",
        "name": "中国 A 股日行情",
        "description": "来源无关的规范化日频行情。",
        "domain": "market_data",
        "owner": "team:quant-data",
        "asset_kind": "timeseries",
        "classification": "internal",
        "visibility": "organization",
        "status": "active",
        "created_at": CREATED_AT,
        "updated_at": CREATED_AT,
    }
    values.update(overrides)
    return DataAssetModel(**values)


def contract_model(**overrides: object) -> DataContractModel:
    contract = data_contract(status=DefinitionStatus.ACTIVE, published_at=CREATED_AT)
    assert contract.schema_hash is not None
    assert contract.definition_hash is not None
    values: dict[str, object] = {
        "id": CONTRACT_ID,
        "data_asset_id": ASSET_ID,
        "version": 1,
        "status": "active",
        "schema_definition": {"fields": BASE_FIELDS},
        "schema_hash": contract.schema_hash.value,
        "primary_key": ["instrument_id", "trading_date"],
        "entity_keys": ["instrument_id"],
        "grain": {"description": "每个证券每个交易日一行"},
        "partition_spec": {"fields": ["trading_date"], "transform": "month"},
        "sort_spec": {"fields": ["instrument_id", "trading_date"]},
        "effective_time_field": "effective_at",
        "known_time_field": "known_at",
        "ingested_time_field": "ingested_at",
        "timezone": "Asia/Shanghai",
        "frequency": "1d",
        "currency_semantics": {"mode": "field_unit"},
        "normalization_semantics": {"price_adjustment": "unadjusted"},
        "contract_constraints": {"unique": ["instrument_id", "trading_date"]},
        "freshness_policy": {"max_lag": "P1D"},
        "retention_policy": {"canonical": "indefinite"},
        "storage_policy": {"format": "parquet", "compression": "zstd"},
        "preview_policy": {"max_rows": 100},
        "access_policy": {"purposes": ["research", "production"]},
        "default_quality_policy_version_id": None,
        "compatibility": None,
        "definition_hash": contract.definition_hash.value,
        "created_by": "user:catalog-admin",
        "published_at": CREATED_AT,
        "created_at": CREATED_AT,
    }
    values.update(overrides)
    return DataContractModel(**values)


def test_data_asset_is_stable_source_independent_identity() -> None:
    asset = data_asset()

    assert asset.asset_key == AssetKey("cn_a_daily_bars")
    assert asset.asset_kind is AssetKind.TIMESERIES
    assert asset.deprecate().retire().status is AssetStatus.RETIRED
    with pytest.raises(FrozenInstanceError):
        asset.asset_key = AssetKey("reused_key")  # type: ignore[misc]
    with pytest.raises(ValueError, match="只有 active"):
        asset.deprecate().deprecate()


def test_contract_validates_schema_keys_tritemporal_fields_and_hashes() -> None:
    contract = data_contract()

    assert contract.schema_hash is not None
    assert contract.definition_hash is not None
    fields = contract.schema_definition["fields"]
    assert isinstance(fields, tuple)
    first_field = fields[0]
    assert isinstance(first_field, Mapping)
    assert first_field["name"] == "instrument_id"
    with pytest.raises(TypeError):
        contract.storage_policy["format"] = "csv"  # type: ignore[index]
    with pytest.raises(ValueError, match="缺少必填属性"):
        data_contract(
            schema_definition={
                "fields": [{key: value for key, value in BASE_FIELDS[0].items() if key != "unit"}]
            }
        )
    with pytest.raises(ValueError, match="MaterializationDefinition"):
        data_contract(
            schema_definition={
                "fields": [
                    {**BASE_FIELDS[0], "source_field": "ts_code"},
                    *BASE_FIELDS[1:],
                ]
            }
        )
    with pytest.raises(ValueError, match="不存在的字段"):
        data_contract(primary_key=("vendor_symbol", "trading_date"))
    with pytest.raises(ValueError, match="三个不同字段"):
        data_contract(known_time_field="effective_at")


def test_contract_lifecycle_freezes_publication_and_requires_new_breaking_version() -> None:
    draft = data_contract()
    validating = draft.transition(DefinitionStatus.VALIDATING, occurred_at=CREATED_AT)
    active = validating.transition(DefinitionStatus.ACTIVE, occurred_at=CREATED_AT)

    assert validating.published_at is None
    assert active.published_at == CREATED_AT
    with pytest.raises(ValueError, match="不允许"):
        active.transition(DefinitionStatus.VALIDATING, occurred_at=CREATED_AT)

    breaking = data_contract(
        id="52000000-0000-0000-0000-000000000002",
        version=ContractVersion(2),
        compatibility=ContractCompatibility.BREAKING,
        schema_definition={"fields": BASE_FIELDS[:-1]},
    )
    assert assess_contract_compatibility(active, breaking) is ContractCompatibility.BREAKING
    validate_successor_contract(active, breaking)


def test_contract_compatibility_classifies_nullable_and_required_additions() -> None:
    previous = data_contract(status=DefinitionStatus.ACTIVE, published_at=CREATED_AT)
    nullable_field = {
        "name": "turnover_rate",
        "type": "decimal(12,6)",
        "unit": "ratio",
        "nullable": True,
        "description": "换手率。",
    }
    backward = data_contract(
        id="52000000-0000-0000-0000-000000000002",
        version=ContractVersion(2),
        compatibility=ContractCompatibility.BACKWARD,
        schema_definition={"fields": [*BASE_FIELDS, nullable_field]},
    )
    required = {
        **nullable_field,
        "nullable": False,
    }
    forward = data_contract(
        id="52000000-0000-0000-0000-000000000003",
        version=ContractVersion(2),
        compatibility=ContractCompatibility.FORWARD,
        schema_definition={"fields": [*BASE_FIELDS, required]},
    )

    assert assess_contract_compatibility(previous, backward) is ContractCompatibility.BACKWARD
    assert assess_contract_compatibility(previous, forward) is ContractCompatibility.FORWARD
    validate_successor_contract(previous, backward)
    with pytest.raises(ValueError, match="实际应为 backward"):
        validate_successor_contract(
            previous,
            replace(
                backward,
                compatibility=ContractCompatibility.FORWARD,
                definition_hash=None,
            ),
        )


def test_repository_ports_exclude_delete_and_unrestricted_save() -> None:
    asset_methods = {
        name
        for name, value in DataAssetRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }
    contract_methods = {
        name
        for name, value in DataContractRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }

    assert asset_methods == {
        "add",
        "get",
        "get_by_key",
        "list_all",
        "list_by_domain",
        "transition_status",
        "update_catalog",
    }
    assert contract_methods == {
        "add_revision",
        "get_active",
        "get_revision",
        "list_revisions",
        "transition_status",
        "update_draft",
    }
    assert "delete" not in asset_methods | contract_methods
    assert "save" not in asset_methods | contract_methods


def test_orm_models_are_source_independent_and_contract_is_versioned() -> None:
    asset_table = cast(sa.Table, DataAssetModel.__table__)
    contract_table = cast(sa.Table, DataContractModel.__table__)
    prohibited = {
        "source_id",
        "source_key",
        "source_stream_id",
        "physical_table",
        "storage_uri",
        "credential_ref",
    }

    assert asset_table.schema == DATA_PLATFORM_SCHEMA
    assert contract_table.schema == DATA_PLATFORM_SCHEMA
    columns = set(asset_table.columns.keys()) | set(contract_table.columns.keys())
    assert prohibited.isdisjoint(columns)
    assert {foreign_key.target_fullname for foreign_key in contract_table.foreign_keys} == {
        "data_platform.data_assets.id"
    }
    assert {index.name for index in contract_table.indexes if index.unique} == {
        "uq_data_contracts_active_asset"
    }


def test_sqlite_orm_prevents_asset_reuse_and_active_contract_mutation() -> None:
    engine = sa.create_engine("sqlite://")
    mapped_engine = engine.execution_options(
        **data_platform_execution_options("sqlite", test_mode=True)
    )
    asset_table = cast(sa.Table, DataAssetModel.__table__)
    contract_table = cast(sa.Table, DataContractModel.__table__)
    try:
        DataPlatformBase.metadata.create_all(
            mapped_engine,
            tables=[asset_table, contract_table],
        )
        with Session(mapped_engine) as session:
            asset = asset_model()
            contract = contract_model()
            session.add_all([asset, contract])
            session.commit()

            asset.asset_key = "reused_key"
            with pytest.raises(AssetIdentityMutationError, match="永久身份"):
                session.commit()
            session.rollback()

            persisted_contract = session.get(DataContractModel, CONTRACT_ID)
            assert persisted_contract is not None
            persisted_contract.storage_policy = {"format": "csv"}
            with pytest.raises(ContractRevisionMutationError, match="新 version"):
                session.commit()
            session.rollback()

            persisted_contract = session.get(DataContractModel, CONTRACT_ID)
            assert persisted_contract is not None
            persisted_contract.status = "deprecated"
            session.commit()
            assert persisted_contract.deprecated_at is not None

            session.add(
                contract_model(
                    id="52000000-0000-0000-0000-000000000002",
                    version=2,
                    compatibility="breaking",
                )
            )
            session.commit()

            session.add(
                contract_model(
                    id="52000000-0000-0000-0000-000000000003",
                    version=3,
                    compatibility="backward",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            persisted_asset = session.get(DataAssetModel, ASSET_ID)
            assert persisted_asset is not None
            session.delete(persisted_asset)
            with pytest.raises(AssetIdentityMutationError, match="不能删除"):
                session.commit()
    finally:
        DataPlatformBase.metadata.drop_all(
            mapped_engine,
            tables=[contract_table, asset_table],
        )
        mapped_engine.dispose()
        engine.dispose()


def test_migration_has_database_guards_for_permanent_identity_and_active_contract() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert '"data_assets"' in source
    assert '"data_contracts"' in source
    assert "trg_data_assets_protect_identity" in source
    assert "trg_data_assets_no_delete" in source
    assert "trg_data_contracts_protect_revision" in source
    assert "trg_data_contracts_active_immutable" in source
    assert "active DataContract 不可原地改写" in source
    assert '"materialization_definitions"' not in source
