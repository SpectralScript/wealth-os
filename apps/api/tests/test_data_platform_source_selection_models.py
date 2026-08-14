from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.data import SourceSelectionPolicyRepository
from app.domain.data import (
    AssetKey,
    AssetKind,
    AssetStatus,
    AssetVisibility,
    CapabilityCode,
    ConnectorCode,
    ContentHash,
    ContractVersion,
    CredentialRef,
    DataAsset,
    DataClassification,
    DataContract,
    DefinitionCode,
    DefinitionStatus,
    FallbackPolicy,
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationKind,
    MaterializationResourcePolicy,
    MixedSourceMode,
    MixedSourcePolicy,
    PartitionPlannerRegistryKey,
    SelectionGranularity,
    Source,
    SourceCoverageFilter,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
    SourceSelectionPolicy,
    SourceSelectionPolicyEntry,
    SourceSelectionRole,
    SourceStream,
    StreamKey,
    TransformRegistryKey,
    validate_source_selection_references,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataAssetModel,
    DataContractModel,
    DataPlatformBase,
    MaterializationDefinitionModel,
    SourceConnectorModel,
    SourceModel,
    SourceSelectionPolicyEntryModel,
    SourceSelectionPolicyModel,
    SourceSelectionPolicyRevisionMutationError,
    SourceStreamModel,
    StreamDefinitionModel,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = (
    API_ROOT / "alembic/versions/20260729_0098_source_selection_policies.py"
)

ASSET_ID = "71000000-0000-0000-0000-000000000001"
CONTRACT_ID = "72000000-0000-0000-0000-000000000001"
PRIMARY_DEFINITION_ID = "73000000-0000-0000-0000-000000000001"
FALLBACK_DEFINITION_ID = "73000000-0000-0000-0000-000000000002"
CONNECTOR_ID = "74000000-0000-0000-0000-000000000001"
FALLBACK_CONNECTOR_ID = "74000000-0000-0000-0000-000000000002"
STREAM_DEFINITION_ID = "75000000-0000-0000-0000-000000000001"
FALLBACK_STREAM_DEFINITION_ID = "75000000-0000-0000-0000-000000000002"
PRIMARY_SOURCE_ID = "76000000-0000-0000-0000-000000000001"
FALLBACK_SOURCE_ID = "76000000-0000-0000-0000-000000000002"
PRIMARY_STREAM_ID = "77000000-0000-0000-0000-000000000001"
FALLBACK_STREAM_ID = "77000000-0000-0000-0000-000000000002"
POLICY_ID = "78000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 7, 29, 12, tzinfo=UTC)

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


def data_asset(*, status: AssetStatus = AssetStatus.ACTIVE) -> DataAsset:
    return DataAsset(
        id=ASSET_ID,
        asset_key=AssetKey("cn_a_daily_bars"),
        name="中国 A 股日行情",
        description="来源无关的规范行情。",
        domain="market_data",
        owner="team:quant-data",
        asset_kind=AssetKind.TIMESERIES,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=status,
        created_at=NOW,
    )


def data_contract(
    *,
    status: DefinitionStatus = DefinitionStatus.ACTIVE,
) -> DataContract:
    return DataContract(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=ContractVersion(1),
        status=status,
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
        retention_policy={},
        storage_policy={"format": "parquet"},
        preview_policy={},
        access_policy={"purposes": ["research"]},
        default_quality_policy_version_id=None,
        compatibility=None,
        created_by="system:catalog",
        published_at=NOW if status is DefinitionStatus.ACTIVE else None,
        created_at=NOW,
    )


def materialization_definition(
    *,
    definition_id: str,
    code: str,
    status: DefinitionStatus = DefinitionStatus.ACTIVE,
) -> MaterializationDefinition:
    contract = data_contract()
    assert contract.schema_hash is not None
    return MaterializationDefinition(
        id=definition_id,
        data_contract_id=CONTRACT_ID,
        code=DefinitionCode(code),
        version=1,
        status=status,
        materialization_kind=MaterializationKind.INGESTION,
        transform_ref=TransformRegistryKey(f"{code}_transform"),
        transform_version=1,
        code_hash=ContentHash(f"sha256:{'a' * 64}"),
        parameter_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
        },
        default_parameters={},
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=512,
            timeout_seconds=300,
            max_rows=1_000_000,
            max_output_bytes=1_000_000_000,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey("daily_range_planner"),
        asset_check_codes=(),
        deterministic=True,
        inputs=(
            MaterializationInput(
                input_name="bars",
                sequence=1,
                input_kind=MaterializationInputKind.SOURCE_STREAM,
                stream_capability_code=CapabilityCode("equity_daily_bar"),
                upstream_asset_key=None,
                required=True,
                join_role=MaterializationJoinRole.PRIMARY,
                request_mapping={},
                selection_policy={},
                required_schema_hash=ContentHash(f"sha256:{'b' * 64}"),
                allow_empty=False,
                completeness_rule={},
            ),
        ),
        created_by="system:catalog",
        created_at=NOW,
        activated_at=NOW if status is DefinitionStatus.ACTIVE else None,
    )


def source(
    *,
    source_id: str,
    source_key: str,
    enabled: bool = True,
) -> Source:
    connector_code = (
        "fallback_market_provider"
        if source_id == FALLBACK_SOURCE_ID
        else "market_provider"
    )
    return Source(
        id=source_id,
        connector_code=ConnectorCode(connector_code),
        connector_revision=1,
        source_key=SourceKey(source_key),
        name=source_key,
        environment=SourceEnvironment.PRODUCTION,
        credential_ref=CredentialRef(f"vault://data/{source_key}"),
        config={},
        enabled=enabled,
        health_status=SourceHealthStatus.HEALTHY,
        last_checked_at=NOW,
        quota_policy={},
        compliance_policy={},
        created_by="system:catalog",
        updated_by="system:catalog",
        lock_version=1,
    )


def source_stream(
    *,
    source_id: str,
    source_key: str,
    source_stream_id: str,
    enabled: bool = True,
) -> SourceStream:
    is_fallback = source_id == FALLBACK_SOURCE_ID
    return SourceStream(
        id=source_stream_id,
        source_id=source_id,
        source_key=SourceKey(source_key),
        connector_code=ConnectorCode(
            "fallback_market_provider" if is_fallback else "market_provider"
        ),
        connector_revision=1,
        stream_definition_id=(
            FALLBACK_STREAM_DEFINITION_ID if is_fallback else STREAM_DEFINITION_ID
        ),
        stream_key=StreamKey("daily"),
        stream_revision=1,
        enabled=enabled,
        rate_limit_override={},
        timeout_override={},
        coverage_constraints={},
        permission_evidence={},
        health_status=SourceHealthStatus.HEALTHY,
        last_schema_probe_at=NOW,
        lock_version=1,
    )


def coverage(**dimensions: tuple[str, ...]) -> SourceCoverageFilter:
    return SourceCoverageFilter(dimensions)


def policy_entry(
    *,
    priority: int,
    role: SourceSelectionRole,
    definition_id: str,
    source_id: str,
    source_stream_id: str | None,
    market: tuple[str, ...] = ("CN",),
    enabled: bool = True,
) -> SourceSelectionPolicyEntry:
    return SourceSelectionPolicyEntry(
        priority=priority,
        role=role,
        materialization_definition_id=definition_id,
        source_id=source_id,
        source_stream_id=source_stream_id,
        coverage_filter=coverage(market=market),
        enabled=enabled,
    )


def source_selection_policy(**overrides: object) -> SourceSelectionPolicy:
    values: dict[str, object] = {
        "id": POLICY_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "version": 1,
        "status": DefinitionStatus.DRAFT,
        "selection_granularity": SelectionGranularity.MARKET,
        "fallback_policy": FallbackPolicy(
            enabled=True,
            max_candidates_per_partition=1,
            mark_degraded=True,
            require_difference_evidence=True,
        ),
        "mixed_source_policy": MixedSourcePolicy(MixedSourceMode.SINGLE_SOURCE),
        "quality_thresholds": {"max_price_difference_ratio": 0.02},
        "quota_budget": {"max_requests_per_run": 10_000},
        "manual_approval_rules": {"fallback_to_production": True},
        "entries": (
            policy_entry(
                priority=1,
                role=SourceSelectionRole.PRIMARY,
                definition_id=PRIMARY_DEFINITION_ID,
                source_id=PRIMARY_SOURCE_ID,
                source_stream_id=PRIMARY_STREAM_ID,
            ),
            policy_entry(
                priority=2,
                role=SourceSelectionRole.FALLBACK,
                definition_id=FALLBACK_DEFINITION_ID,
                source_id=FALLBACK_SOURCE_ID,
                source_stream_id=FALLBACK_STREAM_ID,
            ),
            policy_entry(
                priority=3,
                role=SourceSelectionRole.CROSS_CHECK,
                definition_id=FALLBACK_DEFINITION_ID,
                source_id=FALLBACK_SOURCE_ID,
                source_stream_id=FALLBACK_STREAM_ID,
            ),
        ),
        "created_by": "system:catalog",
        "created_at": NOW,
        "activated_at": None,
    }
    values.update(overrides)
    return SourceSelectionPolicy(**values)  # type: ignore[arg-type]


def test_coverage_filter_has_deterministic_overlap_semantics() -> None:
    cn = coverage(market=("CN",))
    us = coverage(market=("US",))
    cn_equity = coverage(market=("CN",), asset_class=("equity",))

    assert cn.overlaps(cn_equity)
    assert not cn.overlaps(us)
    assert SourceCoverageFilter({}).overlaps(cn)
    assert tuple(cn.dimensions) == ("market",)
    with pytest.raises(ValueError, match="重复"):
        coverage(market=("CN", "CN"))


def test_policy_roles_are_contract_scoped_and_fallback_is_explicit() -> None:
    policy = source_selection_policy()

    assert policy.data_asset_id == ASSET_ID
    assert policy.data_contract_id == CONTRACT_ID
    assert policy.entries[0].role is SourceSelectionRole.PRIMARY
    assert policy.entries[1].role is SourceSelectionRole.FALLBACK
    assert policy.fallback_policy.mark_degraded is True
    assert policy.fallback_policy.require_difference_evidence is True
    assert policy.definition_hash is not None
    with pytest.raises(TypeError):
        policy.quota_budget["max_requests_per_run"] = 1  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        policy.version = 2  # type: ignore[misc]


def test_policy_prevents_silent_or_ambiguous_source_mixing() -> None:
    with pytest.raises(ValueError, match="标记 degraded"):
        FallbackPolicy(
            enabled=True,
            max_candidates_per_partition=1,
            mark_degraded=False,
            require_difference_evidence=True,
        )
    with pytest.raises(ValueError, match="字段级静默混源"):
        MixedSourcePolicy(
            MixedSourceMode.PER_PARTITION,
            field_level_mixing_allowed=True,
        )
    with pytest.raises(ValueError, match="两两互斥"):
        source_selection_policy(
            fallback_policy=FallbackPolicy(
                enabled=False,
                max_candidates_per_partition=0,
                mark_degraded=False,
                require_difference_evidence=False,
            ),
            mixed_source_policy=MixedSourcePolicy(MixedSourceMode.PER_PARTITION),
            entries=(
                policy_entry(
                    priority=1,
                    role=SourceSelectionRole.PRIMARY,
                    definition_id=PRIMARY_DEFINITION_ID,
                    source_id=PRIMARY_SOURCE_ID,
                    source_stream_id=PRIMARY_STREAM_ID,
                ),
                policy_entry(
                    priority=2,
                    role=SourceSelectionRole.PRIMARY,
                    definition_id=FALLBACK_DEFINITION_ID,
                    source_id=FALLBACK_SOURCE_ID,
                    source_stream_id=FALLBACK_STREAM_ID,
                ),
            ),
        )


def test_per_partition_policy_allows_only_disjoint_primary_coverage() -> None:
    policy = source_selection_policy(
        fallback_policy=FallbackPolicy(
            enabled=False,
            max_candidates_per_partition=0,
            mark_degraded=False,
            require_difference_evidence=False,
        ),
        mixed_source_policy=MixedSourcePolicy(MixedSourceMode.PER_PARTITION),
        entries=(
            policy_entry(
                priority=1,
                role=SourceSelectionRole.PRIMARY,
                definition_id=PRIMARY_DEFINITION_ID,
                source_id=PRIMARY_SOURCE_ID,
                source_stream_id=PRIMARY_STREAM_ID,
                market=("CN",),
            ),
            policy_entry(
                priority=2,
                role=SourceSelectionRole.PRIMARY,
                definition_id=FALLBACK_DEFINITION_ID,
                source_id=FALLBACK_SOURCE_ID,
                source_stream_id=FALLBACK_STREAM_ID,
                market=("US",),
            ),
        ),
    )

    assert len(policy.entries) == 2
    assert not policy.entries[0].coverage_filter.overlaps(
        policy.entries[1].coverage_filter
    )


def test_policy_validates_priority_granularity_and_role_order() -> None:
    with pytest.raises(ValueError, match="priority=1..N"):
        source_selection_policy(
            entries=(
                policy_entry(
                    priority=2,
                    role=SourceSelectionRole.PRIMARY,
                    definition_id=PRIMARY_DEFINITION_ID,
                    source_id=PRIMARY_SOURCE_ID,
                    source_stream_id=PRIMARY_STREAM_ID,
                ),
            )
        )
    with pytest.raises(ValueError, match="晚于"):
        source_selection_policy(
            entries=(
                policy_entry(
                    priority=1,
                    role=SourceSelectionRole.FALLBACK,
                    definition_id=FALLBACK_DEFINITION_ID,
                    source_id=FALLBACK_SOURCE_ID,
                    source_stream_id=FALLBACK_STREAM_ID,
                ),
                policy_entry(
                    priority=2,
                    role=SourceSelectionRole.PRIMARY,
                    definition_id=PRIMARY_DEFINITION_ID,
                    source_id=PRIMARY_SOURCE_ID,
                    source_stream_id=PRIMARY_STREAM_ID,
                ),
            )
        )
    with pytest.raises(ValueError, match="run 粒度"):
        source_selection_policy(selection_granularity=SelectionGranularity.RUN)


def test_policy_lifecycle_freezes_revision_and_cross_references() -> None:
    draft = source_selection_policy()
    validating = draft.transition(DefinitionStatus.VALIDATING, occurred_at=NOW)
    active = validating.transition(DefinitionStatus.ACTIVE, occurred_at=NOW)
    definitions = {
        PRIMARY_DEFINITION_ID: materialization_definition(
            definition_id=PRIMARY_DEFINITION_ID,
            code="primary_daily",
        ),
        FALLBACK_DEFINITION_ID: materialization_definition(
            definition_id=FALLBACK_DEFINITION_ID,
            code="fallback_daily",
        ),
    }
    sources = {
        PRIMARY_SOURCE_ID: source(
            source_id=PRIMARY_SOURCE_ID,
            source_key="primary_market_source",
        ),
        FALLBACK_SOURCE_ID: source(
            source_id=FALLBACK_SOURCE_ID,
            source_key="fallback_market_source",
        ),
    }
    streams = {
        PRIMARY_STREAM_ID: source_stream(
            source_id=PRIMARY_SOURCE_ID,
            source_key="primary_market_source",
            source_stream_id=PRIMARY_STREAM_ID,
        ),
        FALLBACK_STREAM_ID: source_stream(
            source_id=FALLBACK_SOURCE_ID,
            source_key="fallback_market_source",
            source_stream_id=FALLBACK_STREAM_ID,
        ),
    }

    validate_source_selection_references(
        active,
        asset=data_asset(),
        contract=data_contract(),
        definitions=definitions,
        sources=sources,
        source_streams=streams,
    )
    assert active.activated_at == NOW
    with pytest.raises(ValueError, match="不属于同一 Source"):
        validate_source_selection_references(
            active,
            asset=data_asset(),
            contract=data_contract(),
            definitions=definitions,
            sources=sources,
            source_streams={
                **streams,
                PRIMARY_STREAM_ID: source_stream(
                    source_id=FALLBACK_SOURCE_ID,
                    source_key="fallback_market_source",
                    source_stream_id=PRIMARY_STREAM_ID,
                ),
            },
        )


def test_repository_only_exposes_revision_and_draft_operations() -> None:
    methods = {
        name
        for name, value in SourceSelectionPolicyRepository.__dict__.items()
        if not name.startswith("_") and callable(value)
    }

    assert methods == {
        "add_revision",
        "get",
        "get_active",
        "get_revision",
        "list_revisions",
        "transition_status",
        "update_draft",
    }
    assert "save" not in methods
    assert "delete" not in methods


def connector_model(*, fallback: bool = False) -> SourceConnectorModel:
    return SourceConnectorModel(
        id=FALLBACK_CONNECTOR_ID if fallback else CONNECTOR_ID,
        code="fallback_market_provider" if fallback else "market_provider",
        revision=1,
        implementation_ref=(
            "fallback_market_provider_connector" if fallback else "market_provider_connector"
        ),
        connector_version="1.0.0",
        capability_schema={"type": "object"},
        config_schema={"type": "object"},
        credential_schema={"type": "object"},
        status="active",
    )


def stream_definition_model(*, fallback: bool = False) -> StreamDefinitionModel:
    return StreamDefinitionModel(
        id=FALLBACK_STREAM_DEFINITION_ID if fallback else STREAM_DEFINITION_ID,
        source_connector_id=FALLBACK_CONNECTOR_ID if fallback else CONNECTOR_ID,
        stream_key="daily",
        revision=1,
        capability_code="equity_daily_bar",
        request_schema={"type": "object"},
        response_schema_hash=f"sha256:{'1' * 64}",
        pagination_mode="page",
        page_limit=5000,
        default_rate_limit_policy={},
        timeout_policy={},
        retry_policy={},
        supports_incremental=True,
        supports_backfill=True,
        license_scope={},
        retention_constraints={},
        status="active",
    )


def source_model(
    *,
    source_id: str,
    source_key: str,
) -> SourceModel:
    is_fallback = source_id == FALLBACK_SOURCE_ID
    return SourceModel(
        id=source_id,
        source_connector_id=FALLBACK_CONNECTOR_ID if is_fallback else CONNECTOR_ID,
        connector_code=(
            "fallback_market_provider" if is_fallback else "market_provider"
        ),
        source_key=source_key,
        name=source_key,
        environment="production",
        credential_ref=f"vault://data/{source_key}",
        config={},
        enabled=True,
        health_status="healthy",
        last_checked_at=NOW,
        quota_policy={},
        compliance_policy={},
        created_by="system:test",
        updated_by="system:test",
    )


def source_stream_model(
    *,
    source_stream_id: str,
    source_id: str,
) -> SourceStreamModel:
    is_fallback = source_id == FALLBACK_SOURCE_ID
    return SourceStreamModel(
        id=source_stream_id,
        source_id=source_id,
        stream_definition_id=(
            FALLBACK_STREAM_DEFINITION_ID if is_fallback else STREAM_DEFINITION_ID
        ),
        source_connector_id=FALLBACK_CONNECTOR_ID if is_fallback else CONNECTOR_ID,
        enabled=True,
        rate_limit_override={},
        timeout_override={},
        coverage_constraints={},
        permission_evidence={},
        health_status="healthy",
        lock_version=1,
    )


def asset_model() -> DataAssetModel:
    return DataAssetModel(
        id=ASSET_ID,
        asset_key="cn_a_daily_bars",
        name="中国 A 股日行情",
        description="测试资产。",
        domain="market_data",
        owner="system:test",
        asset_kind="timeseries",
        classification="internal",
        visibility="organization",
        status="active",
        created_at=NOW,
        updated_at=NOW,
    )


def contract_model() -> DataContractModel:
    contract = data_contract()
    assert contract.schema_hash is not None
    assert contract.definition_hash is not None
    return DataContractModel(
        id=CONTRACT_ID,
        data_asset_id=ASSET_ID,
        version=1,
        status="active",
        schema_definition={"fields": SCHEMA_FIELDS},
        schema_hash=contract.schema_hash.value,
        primary_key=["instrument_id", "effective_at"],
        entity_keys=["instrument_id"],
        grain={},
        partition_spec={},
        sort_spec={},
        effective_time_field="effective_at",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="1d",
        currency_semantics={},
        normalization_semantics={},
        contract_constraints={},
        freshness_policy={},
        retention_policy={},
        storage_policy={},
        preview_policy={},
        access_policy={},
        compatibility=None,
        definition_hash=contract.definition_hash.value,
        created_by="system:test",
        published_at=NOW,
        created_at=NOW,
    )


def definition_model(
    *,
    definition_id: str,
    code: str,
) -> MaterializationDefinitionModel:
    return MaterializationDefinitionModel(
        id=definition_id,
        data_contract_id=CONTRACT_ID,
        code=code,
        version=1,
        status="active",
        materialization_kind="ingestion",
        transform_ref=f"{code}_transform",
        transform_version=1,
        code_hash=f"sha256:{'2' * 64}",
        parameter_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
        },
        default_parameters={},
        output_schema_hash=f"sha256:{'3' * 64}",
        resource_policy={
            "memory_mb": 512,
            "timeout_seconds": 300,
            "max_rows": 1_000_000,
            "max_output_bytes": 1_000_000_000,
        },
        partition_planner_ref="daily_range_planner",
        asset_check_codes=[],
        deterministic=True,
        definition_hash=f"sha256:{'4' * 64}",
        created_by="system:test",
        created_at=NOW,
        activated_at=NOW,
    )


def policy_model(**overrides: object) -> SourceSelectionPolicyModel:
    policy = source_selection_policy()
    assert policy.definition_hash is not None
    values: dict[str, object] = {
        "id": POLICY_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "version": 1,
        "status": "draft",
        "selection_granularity": "market",
        "fallback_policy": {
            "enabled": True,
            "max_candidates_per_partition": 1,
            "mark_degraded": True,
            "require_difference_evidence": True,
        },
        "mixed_source_policy": {
            "mode": "single_source",
            "manifest_attribution_required": True,
            "field_level_mixing_allowed": False,
        },
        "quality_thresholds": {},
        "quota_budget": {},
        "manual_approval_rules": {},
        "definition_hash": policy.definition_hash.value,
        "created_by": "system:test",
        "created_at": NOW,
        "activated_at": None,
    }
    values.update(overrides)
    return SourceSelectionPolicyModel(**values)


def policy_entry_model(
    *,
    priority: int,
    role: str,
    definition_id: str,
    source_id: str,
    source_stream_id: str,
) -> SourceSelectionPolicyEntryModel:
    return SourceSelectionPolicyEntryModel(
        source_selection_policy_id=POLICY_ID,
        priority=priority,
        data_contract_id=CONTRACT_ID,
        role=role,
        materialization_definition_id=definition_id,
        source_id=source_id,
        source_stream_id=source_stream_id,
        coverage_filter={"dimensions": {"market": ["CN"]}},
        enabled=True,
    )


def test_orm_policy_scope_and_foreign_keys_do_not_add_roles_to_source() -> None:
    policy_table = cast(sa.Table, SourceSelectionPolicyModel.__table__)
    entry_table = cast(sa.Table, SourceSelectionPolicyEntryModel.__table__)
    forbidden_source_roles = {"role", "priority", "primary", "fallback", "cross_check"}

    assert policy_table.schema == DATA_PLATFORM_SCHEMA
    assert entry_table.schema == DATA_PLATFORM_SCHEMA
    assert forbidden_source_roles.isdisjoint(SourceModel.__table__.columns.keys())
    assert forbidden_source_roles.isdisjoint(SourceStreamModel.__table__.columns.keys())
    assert {index.name for index in policy_table.indexes if index.unique} == {
        "uq_source_selection_policies_active_contract"
    }
    assert {foreign_key.target_fullname for foreign_key in entry_table.foreign_keys} == {
        "data_platform.materialization_definitions.id",
        "data_platform.source_selection_policies.id",
        "data_platform.data_sources.id",
        "data_platform.source_streams.id",
        "data_platform.source_streams.source_id",
        "data_platform.materialization_definitions.data_contract_id",
        "data_platform.source_selection_policies.data_contract_id",
    }


def test_sqlite_orm_freezes_active_policy_and_candidate_entries() -> None:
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
        cast(sa.Table, SourceConnectorModel.__table__),
        cast(sa.Table, StreamDefinitionModel.__table__),
        cast(sa.Table, SourceModel.__table__),
        cast(sa.Table, SourceStreamModel.__table__),
        cast(sa.Table, DataAssetModel.__table__),
        cast(sa.Table, DataContractModel.__table__),
        cast(sa.Table, MaterializationDefinitionModel.__table__),
        cast(sa.Table, SourceSelectionPolicyModel.__table__),
        cast(sa.Table, SourceSelectionPolicyEntryModel.__table__),
    ]
    try:
        DataPlatformBase.metadata.create_all(mapped_engine, tables=tables)
        with Session(mapped_engine) as session:
            session.add_all(
                [
                    connector_model(),
                    connector_model(fallback=True),
                ]
            )
            session.commit()
            session.add_all(
                [
                    stream_definition_model(),
                    stream_definition_model(fallback=True),
                    source_model(
                        source_id=PRIMARY_SOURCE_ID,
                        source_key="primary_market_source",
                    ),
                    source_model(
                        source_id=FALLBACK_SOURCE_ID,
                        source_key="fallback_market_source",
                    ),
                    asset_model(),
                ]
            )
            session.commit()
            session.add_all(
                [
                    source_stream_model(
                        source_stream_id=PRIMARY_STREAM_ID,
                        source_id=PRIMARY_SOURCE_ID,
                    ),
                    source_stream_model(
                        source_stream_id=FALLBACK_STREAM_ID,
                        source_id=FALLBACK_SOURCE_ID,
                    ),
                    contract_model(),
                ]
            )
            session.commit()
            session.add_all(
                [
                    definition_model(
                        definition_id=PRIMARY_DEFINITION_ID,
                        code="primary_daily",
                    ),
                    definition_model(
                        definition_id=FALLBACK_DEFINITION_ID,
                        code="fallback_daily",
                    ),
                ]
            )
            session.commit()
            session.add(policy_model())
            session.commit()
            session.add_all(
                [
                    policy_entry_model(
                        priority=1,
                        role="primary",
                        definition_id=PRIMARY_DEFINITION_ID,
                        source_id=PRIMARY_SOURCE_ID,
                        source_stream_id=PRIMARY_STREAM_ID,
                    ),
                    policy_entry_model(
                        priority=2,
                        role="fallback",
                        definition_id=FALLBACK_DEFINITION_ID,
                        source_id=FALLBACK_SOURCE_ID,
                        source_stream_id=FALLBACK_STREAM_ID,
                    ),
                ]
            )
            session.commit()

            policy = session.get(SourceSelectionPolicyModel, POLICY_ID)
            assert policy is not None
            policy.status = "validating"
            session.commit()
            policy.status = "active"
            session.commit()
            assert policy.activated_at is not None

            policy.mixed_source_policy = {
                "mode": "per_partition",
                "manifest_attribution_required": True,
                "field_level_mixing_allowed": False,
            }
            with pytest.raises(
                SourceSelectionPolicyRevisionMutationError,
                match="新 version",
            ):
                session.commit()
            session.rollback()

            entry = session.get(
                SourceSelectionPolicyEntryModel,
                (POLICY_ID, 2),
            )
            assert entry is not None
            entry.priority = 3
            with pytest.raises(
                SourceSelectionPolicyRevisionMutationError,
                match="只有 draft",
            ):
                session.commit()
            session.rollback()

            session.add(
                policy_model(
                    id="78000000-0000-0000-0000-000000000002",
                    version=2,
                    status="active",
                    activated_at=NOW,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine, tables=list(reversed(tables)))
        mapped_engine.dispose()
        engine.dispose()


def test_sqlite_composite_foreign_keys_reject_cross_contract_or_source_binding() -> None:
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
        cast(sa.Table, SourceConnectorModel.__table__),
        cast(sa.Table, StreamDefinitionModel.__table__),
        cast(sa.Table, SourceModel.__table__),
        cast(sa.Table, SourceStreamModel.__table__),
        cast(sa.Table, DataAssetModel.__table__),
        cast(sa.Table, DataContractModel.__table__),
        cast(sa.Table, MaterializationDefinitionModel.__table__),
        cast(sa.Table, SourceSelectionPolicyModel.__table__),
        cast(sa.Table, SourceSelectionPolicyEntryModel.__table__),
    ]
    try:
        DataPlatformBase.metadata.create_all(mapped_engine, tables=tables)
        with Session(mapped_engine) as session:
            session.add_all([connector_model(), connector_model(fallback=True)])
            session.commit()
            session.add_all(
                [
                    stream_definition_model(),
                    stream_definition_model(fallback=True),
                    source_model(
                        source_id=PRIMARY_SOURCE_ID,
                        source_key="primary_market_source",
                    ),
                    source_model(
                        source_id=FALLBACK_SOURCE_ID,
                        source_key="fallback_market_source",
                    ),
                    asset_model(),
                ]
            )
            session.commit()
            session.add_all(
                [
                    source_stream_model(
                        source_stream_id=PRIMARY_STREAM_ID,
                        source_id=PRIMARY_SOURCE_ID,
                    ),
                    contract_model(),
                ]
            )
            session.commit()
            session.add(
                definition_model(
                    definition_id=PRIMARY_DEFINITION_ID,
                    code="primary_daily",
                )
            )
            session.commit()
            session.add(policy_model())
            session.commit()
            session.add(
                policy_entry_model(
                    priority=1,
                    role="primary",
                    definition_id=PRIMARY_DEFINITION_ID,
                    source_id=FALLBACK_SOURCE_ID,
                    source_stream_id=PRIMARY_STREAM_ID,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        DataPlatformBase.metadata.drop_all(mapped_engine, tables=list(reversed(tables)))
        mapped_engine.dispose()
        engine.dispose()


def test_migration_has_policy_scope_composite_keys_and_immutable_guards() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert '"source_selection_policies"' in source
    assert '"source_selection_policy_entries"' in source
    assert "fk_source_selection_policies_contract_asset" in source
    assert "fk_source_selection_entries_definition_contract" in source
    assert "fk_source_selection_entries_source_stream" in source
    assert "trg_source_selection_policies_protect" in source
    assert "trg_source_selection_entries_protect" in source
    assert "active SourceSelectionPolicy 不可改写" in source
    assert '"quality_policy_versions"' not in source
