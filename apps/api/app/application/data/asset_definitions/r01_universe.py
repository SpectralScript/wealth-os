"""R01 A 股动态 Universe 的代码侧资产定义。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from app.application.data.asset_definitions.g6_extended_assets import (
    build_extended_asset_definition,
)
from app.application.data.definition_compiler import DefinitionRegistry
from app.application.data.standard_data_catalog import StandardDataCatalog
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
    ContentHash,
    ContractVersion,
    DataAsset,
    DataClassification,
    DataContract,
    DataLayer,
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
    stable_hash,
)

CN_A_UNIVERSE_ASSET_KEY = AssetKey("cn_a_universe")
_DEFINED_AT = datetime(2026, 8, 14, tzinfo=UTC)
_CREATED_BY = "system:data-platform-catalog"

_SCHEMA_FIELDS: tuple[dict[str, object], ...] = (
    {
        "name": "session_date",
        "type": "date",
        "unit": None,
        "nullable": False,
        "description": "Universe 资格判定对应的历史交易日。",
    },
    {
        "name": "ts_code",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "冻结证券身份 Snapshot 中的标准 A 股证券代码。",
    },
    {
        "name": "membership_status",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "included 或 excluded；排除记录同样保留以解释历史资格。",
    },
    {
        "name": "reason_code",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "本次判定的稳定入选或首要排除原因代码。",
    },
    {
        "name": "trading_status",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "目标历史交易日可知的冻结交易状态。",
    },
    {
        "name": "liquidity_observation_count",
        "type": "integer",
        "unit": "交易日",
        "nullable": False,
        "description": "流动性窗口内实际使用的历史行情观测数。",
    },
    {
        "name": "median_amount",
        "type": "decimal",
        "unit": "元",
        "nullable": True,
        "description": "截至目标交易日的历史窗口成交额中位数。",
    },
    {
        "name": "ruleset_hash",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "Universe 规则、参数与实现版本的 SHA-256。",
    },
    {
        "name": "upstream_manifest_hash",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "三份冻结上游 Snapshot manifest 的组合 SHA-256。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "构成该资格判定的最晚事实可知 UTC 时点。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "该 Universe 记录写入平台的 UTC 时点。",
    },
)


def _id(kind: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"wealth-os:r01:cn-a-universe:{kind}:v1"))


def _standard_item_schema_hash(item_code: str) -> ContentHash:
    item = StandardDataCatalog().get_item(item_code)
    return stable_hash(
        {
            "standard_data_item": item.code,
            "fields": tuple(
                {
                    "name": field.name,
                    "type": field.type,
                    "nullable": field.nullable,
                    "unit": field.unit,
                }
                for field in item.fields
            ),
        }
    )


def _trading_status_schema_hash() -> ContentHash:
    value = build_extended_asset_definition("cn_a_trading_status").contract.schema_hash
    assert value is not None
    return value


def _input(
    *,
    name: str,
    sequence: int,
    asset_key: str,
    role: MaterializationJoinRole,
    schema_hash: ContentHash,
) -> MaterializationInput:
    return MaterializationInput(
        input_name=name,
        sequence=sequence,
        input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
        stream_capability_code=None,
        upstream_asset_key=AssetKey(asset_key),
        required=True,
        join_role=role,
        request_mapping={},
        selection_policy={
            "mode": "immutable_input",
            "manifest_hash_required": True,
            "temporal_alignment": "same_decision_time",
        },
        required_schema_hash=schema_hash,
        allow_empty=False,
        completeness_rule={
            "mode": "full_requested_scope",
            "partial_result": "forbidden",
        },
    )


def _checks(asset_id: str) -> tuple[AssetCheckDefinition, ...]:
    definitions = (
        (
            "non_empty",
            "row_count",
            QualityDimension.COMPLETENESS,
            {"min_rows": 1},
            QualitySeverity.CRITICAL,
        ),
        (
            "required",
            "not_null",
            QualityDimension.COMPLETENESS,
            {
                "fields": [
                    field["name"] for field in _SCHEMA_FIELDS if field["nullable"] is False
                ]
            },
            QualitySeverity.CRITICAL,
        ),
        (
            "unique",
            "unique_key",
            QualityDimension.UNIQUENESS,
            {"fields": ["session_date", "ts_code"]},
            QualitySeverity.CRITICAL,
        ),
    )
    return tuple(
        AssetCheckDefinition(
            id=_id(f"check-{suffix}"),
            code=AssetCheckCode(f"cn_a_universe_{suffix}"),
            version=1,
            status=DefinitionStatus.DRAFT,
            target_kind=AssetCheckTargetKind.ASSET,
            target_ref={"data_asset_id": asset_id},
            quality_dimension=dimension,
            evaluator_ref=AssetCheckEvaluatorRef(evaluator),
            parameters=parameters,
            default_severity=severity,
            execution_phase=AssetCheckExecutionPhase.POST_TRANSFORM,
            evidence_schema={"type": "object", "additionalProperties": True},
            created_by=_CREATED_BY,
            created_at=_DEFINED_AT,
            activated_at=None,
        )
        for suffix, evaluator, dimension, parameters, severity in definitions
    )


def build_cn_a_universe_asset_definition() -> AssetDefinition:
    """构建只依赖冻结 L2/L3 Snapshot 的首版动态 Universe 定义。"""

    asset_id = _id("data-asset")
    contract_id = _id("data-contract")
    policy_id = _id("quality-policy")
    asset = DataAsset(
        id=asset_id,
        asset_key=CN_A_UNIVERSE_ASSET_KEY,
        name="A 股动态投资 Universe",
        description="按历史交易日保存证券入选和排除事实，并闭合规则与上游 Snapshot 证据。",
        domain="quant_data",
        owner="team:quant-data",
        asset_kind=AssetKind.DERIVED,
        data_layer=DataLayer.DERIVED,
        asset_subtype="universe",
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=_DEFINED_AT,
    )
    contract = DataContract(
        id=contract_id,
        data_asset_id=asset_id,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": _SCHEMA_FIELDS},
        primary_key=("session_date", "ts_code"),
        entity_keys=("ts_code",),
        grain={"description": "每只候选 A 股、每个历史交易日一行资格判定。"},
        partition_spec={
            "fields": ["session_date"],
            "transform": "month",
            "max_dimensions": 1,
        },
        sort_spec={"fields": ["session_date", "ts_code"]},
        effective_time_field="session_date",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="Asia/Shanghai",
        frequency="daily",
        currency_semantics={"median_amount_currency": "CNY"},
        normalization_semantics={
            "membership": "dynamic_by_historical_session",
            "excluded_rows_retained": True,
            "current_instrument_list_access": "forbidden",
            "future_data_guard": "known_and_ingested_at_decision_time",
        },
        contract_constraints={
            "membership_status": ["included", "excluded"],
            "reason_code_required": True,
            "one_decision_per_instrument_session": True,
        },
        freshness_policy={"mode": "upstream_revision_invalidates_partition"},
        retention_policy={"canonical": "indefinite", "superseded_snapshots": "indefinite"},
        storage_policy={
            "format": "parquet",
            "version": "2.6",
            "compression": "zstd",
            "partition_by": [{"field": "session_date", "transform": "month"}],
            "sort_by": ["session_date", "ts_code"],
            "atomic_partition_commit": True,
            "authoritative_payload": "immutable_object_storage",
            "postgres_projection": "current_membership_only_rebuildable",
        },
        preview_policy={
            "max_rows": 2000,
            "max_range_days": 31,
            "default_fields": [
                "session_date",
                "ts_code",
                "membership_status",
                "reason_code",
                "trading_status",
                "median_amount",
            ],
        },
        access_policy={
            "purposes": ["research", "backtest"],
            "production_requires_fitness_evaluation": True,
        },
        default_quality_policy_version_id=policy_id,
        compatibility=None,
        created_by=_CREATED_BY,
        published_at=None,
        created_at=_DEFINED_AT,
    )
    assert contract.schema_hash is not None
    checks = _checks(asset_id)
    default_parameters = {
        "minimum_listing_sessions": 60,
        "liquidity_lookback_sessions": 60,
        "minimum_liquidity_observations": 40,
        "target_member_count": 1500,
        "require_tradable": True,
    }
    materialization = MaterializationDefinition(
        id=_id("materialization"),
        data_contract_id=contract_id,
        code=DefinitionCode("cn_a_universe_v1"),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=MaterializationKind.TRANSFORMATION,
        transform_ref=TransformRegistryKey("cn_a_universe_transform_v1"),
        transform_version=1,
        code_hash=stable_hash(
            {
                "algorithm": "historical_dynamic_universe_v1",
                "ranking": "median_amount_desc_then_ts_code",
                "identity_time": "list_and_delist_dates_as_known_at_decision_time",
                "trading_time": "same_historical_session",
                "partial_result": "fail_closed",
            }
        ),
        parameter_schema={
            "type": "object",
            "properties": {
                "minimum_listing_sessions": {"type": "integer", "minimum": 1},
                "liquidity_lookback_sessions": {"type": "integer", "minimum": 1},
                "minimum_liquidity_observations": {"type": "integer", "minimum": 1},
                "target_member_count": {
                    "type": "integer",
                    "minimum": 1000,
                    "maximum": 2000,
                },
                "require_tradable": {"type": "boolean"},
            },
            "required": [
                "minimum_listing_sessions",
                "liquidity_lookback_sessions",
                "minimum_liquidity_observations",
                "target_member_count",
                "require_tradable",
            ],
            "additionalProperties": False,
        },
        default_parameters=default_parameters,
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=2048,
            timeout_seconds=900,
            max_rows=20_000_000,
            max_output_bytes=4_294_967_296,
        ),
        partition_planner_ref=PartitionPlannerRegistryKey(
            "effective_date_daily_range_planner"
        ),
        asset_check_codes=tuple(check.code for check in checks),
        deterministic=True,
        inputs=(
            _input(
                name="daily_bars",
                sequence=1,
                asset_key="cn_a_daily_bars",
                role=MaterializationJoinRole.PRIMARY,
                schema_hash=_standard_item_schema_hash("cn_a_daily_bars"),
            ),
            _input(
                name="instrument_identities",
                sequence=2,
                asset_key="cn_a_instruments",
                role=MaterializationJoinRole.LOOKUP,
                schema_hash=_standard_item_schema_hash("cn_a_instruments"),
            ),
            _input(
                name="trading_status",
                sequence=3,
                asset_key="cn_a_trading_status",
                role=MaterializationJoinRole.LOOKUP,
                schema_hash=_trading_status_schema_hash(),
            ),
        ),
        created_by=_CREATED_BY,
        created_at=_DEFINED_AT,
        activated_at=None,
    )
    return AssetDefinition(
        asset=asset,
        contract=contract,
        materializations=(materialization,),
        checks=checks,
    )


def register_cn_a_universe_asset_definition(registry: DefinitionRegistry) -> None:
    """把 Universe provider 登记到调用方拥有的 DefinitionRegistry。"""

    registry.register(CN_A_UNIVERSE_ASSET_KEY, build_cn_a_universe_asset_definition)


__all__ = (
    "CN_A_UNIVERSE_ASSET_KEY",
    "build_cn_a_universe_asset_definition",
    "register_cn_a_universe_asset_definition",
)
