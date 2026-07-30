"""`cn_a_daily_bars` 正式资产定义、转换和部署模板。"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

import pyarrow as pa

from app.application.data.asset_definitions.cn_a_instruments import (
    CN_A_INSTRUMENTS_ASSET_KEY,
    resolve_instrument_identity,
)
from app.application.data.asset_definitions.cn_a_instruments import (
    instrument_identity_arrow_schema as _canonical_identity_arrow_schema,
)
from app.application.data.asset_definitions.cn_a_instruments import (
    instrument_identity_schema_definition as _canonical_identity_schema_definition,
)
from app.application.data.asset_definitions.cn_a_instruments import (
    instrument_identity_schema_hash as _canonical_identity_schema_hash,
)
from app.application.data.definition_compiler import DefinitionRegistry
from app.application.data.materialization_runner import (
    MaterializationContext,
    MaterializationOutput,
    RegisteredTransform,
    TransformRegistry,
)
from app.application.data.quality_runner import (
    AssetCheckContext,
    AssetCheckEvaluation,
    AssetCheckEvaluatorRegistry,
    AssetCheckViolation,
    RegisteredAssetCheckEvaluator,
    not_null_evaluator,
    row_count_evaluator,
    unique_key_evaluator,
)
from app.domain.data.asset_definitions import AssetDefinition
from app.domain.data.assets import (
    AssetKind,
    AssetStatus,
    AssetVisibility,
    DataAsset,
    DataClassification,
    DataContract,
)
from app.domain.data.automation import (
    AutomationCatchupMode,
    AutomationCatchupPolicy,
    AutomationOverlapPolicy,
    AutomationPolicy,
    AutomationPolicyStatus,
    AutomationTrigger,
    AutomationTriggerType,
)
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.identifiers import (
    AssetCheckCode,
    AssetCheckEvaluatorRef,
    AssetKey,
    AutomationPolicyKey,
    CapabilityCode,
    ContractVersion,
    DefinitionCode,
    PartitionPlannerRegistryKey,
    TransformRegistryKey,
)
from app.domain.data.materializations import (
    MaterializationDefinition,
    MaterializationInput,
    MaterializationInputKind,
    MaterializationJoinRole,
    MaterializationResourcePolicy,
)
from app.domain.data.orchestration import (
    MaterializationKind,
    RunTarget,
    SelectionMode,
)
from app.domain.data.quality import (
    AssetCheckDefinition,
    AssetCheckExecutionPhase,
    AssetCheckTargetKind,
    QualityDimension,
    QualityGate,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QualitySeverity,
    QualityWaiverPolicy,
)
from app.domain.data.scope import Purpose, ReleaseChannel
from app.domain.data.source_selection import (
    FallbackPolicy,
    MixedSourceMode,
    MixedSourcePolicy,
    SelectionGranularity,
    SourceCoverageFilter,
    SourceSelectionPolicy,
    SourceSelectionPolicyEntry,
    SourceSelectionRole,
)
from app.domain.data.state_machines import DefinitionStatus

CN_A_DAILY_BARS_ASSET_KEY = AssetKey("cn_a_daily_bars")
CN_A_DAILY_BARS_ASSET_ID = "5b785258-bb08-50a1-a940-e2436028d74f"
CN_A_DAILY_BARS_CONTRACT_ID = "ac514467-acb0-5628-b87b-b25290f11692"
CN_A_DAILY_BARS_TUSHARE_DEFINITION_ID = "737fa1bb-07ea-5a8d-82f5-52b61a728110"
CN_A_DAILY_BARS_AKSHARE_DEFINITION_ID = "ff176a9b-3446-53f5-ac3f-5d36a8071034"
CN_A_DAILY_BARS_SOURCE_SELECTION_POLICY_ID = (
    "7613fba8-58d7-50fb-904b-c727b0797a89"
)
CN_A_DAILY_BARS_QUALITY_POLICY_ID = "59ab1018-b1e5-5fec-8298-2961c27c5d21"
CN_A_DAILY_BARS_AUTOMATION_POLICY_ID = "424e24d5-829c-5555-b70d-a570f1390111"

_DEFINED_AT = datetime(2026, 7, 30, tzinfo=UTC)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_CAPABILITY = CapabilityCode("equity_daily_bar")
_PARTITION_PLANNER = PartitionPlannerRegistryKey("trade_date_daily_range_planner")
_TUSHARE_TRANSFORM_REF = TransformRegistryKey("cn_a_daily_bars_tushare_v1")
_AKSHARE_TRANSFORM_REF = TransformRegistryKey("cn_a_daily_bars_akshare_v1")
_TUSHARE_CODE_HASH = stable_hash(
    {
        "asset": "cn_a_daily_bars",
        "source": "tushare.daily",
        "transform_version": 1,
        "identity_mapping": "frozen_cn_a_instruments_snapshot",
        "units": {"volume": "share", "amount": "CNY"},
    }
)
_AKSHARE_CODE_HASH = stable_hash(
    {
        "asset": "cn_a_daily_bars",
        "source": "akshare.stock_zh_a_hist",
        "transform_version": 1,
        "identity_mapping": "frozen_cn_a_instruments_snapshot",
        "units": {"volume": "share", "amount": "CNY"},
    }
)
_TUSHARE_FIELDS = (
    "ts_code",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "change",
    "pct_chg",
    "vol",
    "amount",
)
_AKSHARE_COLUMNS = (
    "日期",
    "股票代码",
    "开盘",
    "收盘",
    "最高",
    "最低",
    "成交量",
    "成交额",
    "振幅",
    "涨跌幅",
    "涨跌额",
    "换手率",
)
_TUSHARE_SCHEMA_HASH = stable_hash(
    {"format": "tushare_fields_items_v1", "fields": _TUSHARE_FIELDS}
)
_AKSHARE_SCHEMA_HASH = stable_hash(
    {"format": "akshare_pandas_split_v1", "columns": _AKSHARE_COLUMNS}
)
_IDENTITY_SCHEMA_DEFINITION = _canonical_identity_schema_definition()
_IDENTITY_SCHEMA_HASH = _canonical_identity_schema_hash()
_IDENTITY_ARROW_SCHEMA = _canonical_identity_arrow_schema()
_PRICE_TYPE = pa.decimal128(20, 6)
_AMOUNT_TYPE = pa.decimal128(24, 4)
_CANONICAL_ARROW_SCHEMA = pa.schema(
    (
        pa.field("instrument_id", pa.string(), nullable=False),
        pa.field("trade_date", pa.date32(), nullable=False),
        pa.field("known_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("open", _PRICE_TYPE, nullable=False),
        pa.field("high", _PRICE_TYPE, nullable=False),
        pa.field("low", _PRICE_TYPE, nullable=False),
        pa.field("close", _PRICE_TYPE, nullable=False),
        pa.field("volume", pa.int64(), nullable=False),
        pa.field("amount", _AMOUNT_TYPE, nullable=False),
    )
)

_CHECK_SPECS = (
    (
        "daily_bar_partition_non_empty",
        "row_count",
        QualityDimension.COMPLETENESS,
        {"min_rows": 1},
        QualitySeverity.ERROR,
        {
            "type": "object",
            "required": ["row_count"],
            "properties": {"row_count": {"type": "integer", "minimum": 0}},
            "additionalProperties": False,
        },
    ),
    (
        "daily_bar_required_fields",
        "not_null",
        QualityDimension.IDENTITY,
        {
            "fields": [
                "instrument_id",
                "trade_date",
                "known_at",
                "ingested_at",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
            ]
        },
        QualitySeverity.CRITICAL,
        {
            "type": "object",
            "required": ["null_counts"],
            "properties": {"null_counts": {"type": "object"}},
            "additionalProperties": False,
        },
    ),
    (
        "daily_bar_key_unique",
        "unique_key",
        QualityDimension.UNIQUENESS,
        {"fields": ["instrument_id", "trade_date"]},
        QualitySeverity.CRITICAL,
        {
            "type": "object",
            "required": ["fields", "duplicate_count"],
            "properties": {
                "fields": {"type": "array", "items": {"type": "string"}},
                "duplicate_count": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        },
    ),
    (
        "daily_bar_ohlc_consistent",
        "ohlc_consistency",
        QualityDimension.CONSISTENCY,
        {"open": "open", "high": "high", "low": "low", "close": "close"},
        QualitySeverity.CRITICAL,
        {
            "type": "object",
            "required": ["checked_row_count", "invalid_count"],
            "properties": {
                "checked_row_count": {"type": "integer", "minimum": 0},
                "invalid_count": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        },
    ),
    (
        "daily_bar_scope_coverage",
        "scope_coverage",
        QualityDimension.COVERAGE,
        {"entity_field": "instrument_id", "effective_field": "trade_date"},
        QualitySeverity.ERROR,
        {
            "type": "object",
            "required": [
                "checked_row_count",
                "outside_scope_count",
                "missing_entity_count",
            ],
            "properties": {
                "checked_row_count": {"type": "integer", "minimum": 0},
                "outside_scope_count": {"type": "integer", "minimum": 0},
                "missing_entity_count": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        },
    ),
)


@dataclass(frozen=True, slots=True)
class DailyBarsSourceBinding:
    """把来源无关模板绑定到某个部署环境的 Source/SourceStream。"""

    tushare_source_id: str
    tushare_stream_id: str
    akshare_source_id: str
    akshare_stream_id: str

    def __post_init__(self) -> None:
        for field_name in (
            "tushare_source_id",
            "tushare_stream_id",
            "akshare_source_id",
            "akshare_stream_id",
        ):
            try:
                UUID(getattr(self, field_name))
            except (TypeError, ValueError, AttributeError):
                raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _schema_fields() -> list[dict[str, object]]:
    return [
        {
            "name": "instrument_id",
            "type": "uuid",
            "unit": None,
            "nullable": False,
            "description": "平台永久证券标识；不使用来源代码作为业务主键。",
        },
        {
            "name": "trade_date",
            "type": "date",
            "unit": None,
            "nullable": False,
            "description": "行情对应的中国交易日，即 effective time。",
        },
        {
            "name": "known_at",
            "type": "timestamp",
            "unit": None,
            "nullable": False,
            "description": "冻结原始对象被本次物化首次用于形成该事实的 UTC 时点。",
        },
        {
            "name": "ingested_at",
            "type": "timestamp",
            "unit": None,
            "nullable": False,
            "description": "该 canonical 版本进入平台物化流程的 UTC 时点。",
        },
        {
            "name": "open",
            "type": "decimal(20,6)",
            "unit": "CNY",
            "nullable": False,
            "description": "未复权开盘价。",
        },
        {
            "name": "high",
            "type": "decimal(20,6)",
            "unit": "CNY",
            "nullable": False,
            "description": "未复权最高价。",
        },
        {
            "name": "low",
            "type": "decimal(20,6)",
            "unit": "CNY",
            "nullable": False,
            "description": "未复权最低价。",
        },
        {
            "name": "close",
            "type": "decimal(20,6)",
            "unit": "CNY",
            "nullable": False,
            "description": "未复权收盘价。",
        },
        {
            "name": "volume",
            "type": "int64",
            "unit": "share",
            "nullable": False,
            "description": "成交股数；TuShare 手数在转换时乘以 100。",
        },
        {
            "name": "amount",
            "type": "decimal(24,4)",
            "unit": "CNY",
            "nullable": False,
            "description": "成交金额；TuShare 千元口径在转换时乘以 1000。",
        },
    ]


def _check_definitions() -> tuple[AssetCheckDefinition, ...]:
    return tuple(
        AssetCheckDefinition(
            id=str(
                uuid5(
                    NAMESPACE_URL,
                    f"wealth-quant:cn_a_daily_bars:check:{code}:v1",
                )
            ),
            code=AssetCheckCode(code),
            version=1,
            status=DefinitionStatus.DRAFT,
            target_kind=AssetCheckTargetKind.ASSET,
            target_ref={"data_asset_id": CN_A_DAILY_BARS_ASSET_ID},
            quality_dimension=dimension,
            evaluator_ref=AssetCheckEvaluatorRef(evaluator_ref),
            parameters=parameters,
            default_severity=severity,
            execution_phase=AssetCheckExecutionPhase.POST_TRANSFORM,
            evidence_schema=evidence_schema,
            created_by="system:data-platform-catalog",
            created_at=_DEFINED_AT,
            activated_at=None,
        )
        for (
            code,
            evaluator_ref,
            dimension,
            parameters,
            severity,
            evidence_schema,
        ) in _CHECK_SPECS
    )


def _source_input(
    *,
    input_name: str,
    schema_hash: ContentHash,
    request_mapping: Mapping[str, object],
) -> MaterializationInput:
    return MaterializationInput(
        input_name=input_name,
        sequence=1,
        input_kind=MaterializationInputKind.SOURCE_STREAM,
        stream_capability_code=_CAPABILITY,
        upstream_asset_key=None,
        required=True,
        join_role=MaterializationJoinRole.PRIMARY,
        request_mapping=request_mapping,
        selection_policy={"mode": "frozen_source_binding"},
        required_schema_hash=schema_hash,
        allow_empty=False,
        completeness_rule={
            "mode": "requested_scope",
            "require_complete_delivery": True,
        },
    )


def _identity_input() -> MaterializationInput:
    return MaterializationInput(
        input_name="instrument_identities",
        sequence=2,
        input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
        stream_capability_code=None,
        upstream_asset_key=CN_A_INSTRUMENTS_ASSET_KEY,
        required=True,
        join_role=MaterializationJoinRole.LOOKUP,
        request_mapping={},
        selection_policy={
            "scope_alignment": "effective_and_decision_time",
            "provider_identifier_required": True,
        },
        required_schema_hash=_IDENTITY_SCHEMA_HASH,
        allow_empty=False,
        completeness_rule={
            "mode": "all_requested_provider_identifiers",
            "require_unique_effective_mapping": True,
        },
    )


def _materialization(
    *,
    definition_id: str,
    code: str,
    transform_ref: TransformRegistryKey,
    code_hash: ContentHash,
    source_input: MaterializationInput,
    output_schema_hash: ContentHash,
) -> MaterializationDefinition:
    return MaterializationDefinition(
        id=definition_id,
        data_contract_id=CN_A_DAILY_BARS_CONTRACT_ID,
        code=DefinitionCode(code),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=MaterializationKind.INGESTION,
        transform_ref=transform_ref,
        transform_version=1,
        code_hash=code_hash,
        parameter_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        default_parameters={},
        output_schema_hash=output_schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=512,
            timeout_seconds=300,
            max_rows=6_000_000,
            max_output_bytes=1_073_741_824,
        ),
        partition_planner_ref=_PARTITION_PLANNER,
        asset_check_codes=tuple(
            AssetCheckCode(item[0]) for item in _CHECK_SPECS
        ),
        deterministic=True,
        inputs=(source_input, _identity_input()),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_daily_bars_definition() -> AssetDefinition:
    """构造不依赖部署环境 Source UUID 的正式日 K 资产定义。"""

    asset = DataAsset(
        id=CN_A_DAILY_BARS_ASSET_ID,
        asset_key=CN_A_DAILY_BARS_ASSET_KEY,
        name="中国 A 股日行情",
        description="按永久证券标识提供来源无关、未复权的中国 A 股日频 OHLCV 行情。",
        domain="market_data",
        owner="team:quant-data",
        asset_kind=AssetKind.TIMESERIES,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=_DEFINED_AT,
    )
    contract = DataContract(
        id=CN_A_DAILY_BARS_CONTRACT_ID,
        data_asset_id=asset.id,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": _schema_fields()},
        primary_key=("instrument_id", "trade_date"),
        entity_keys=("instrument_id",),
        grain={
            "description": "每个永久证券、每个中国交易日一行未复权行情",
            "dimensions": ["instrument_id", "trade_date"],
        },
        partition_spec={"fields": ["trade_date"], "transform": "day"},
        sort_spec={"fields": ["instrument_id", "trade_date"]},
        effective_time_field="trade_date",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="Asia/Shanghai",
        frequency="business_day",
        currency_semantics={
            "currency": "CNY",
            "price_fields": ["open", "high", "low", "close"],
            "amount_field": "amount",
        },
        normalization_semantics={
            "adjustment": "unadjusted",
            "volume_unit": "share",
            "amount_unit": "CNY",
            "identity_mapping": "frozen_cn_a_instruments_snapshot",
            "source_fields_exposed": False,
        },
        contract_constraints={
            "unique": ["instrument_id", "trade_date"],
            "ohlc": "0 < low <= min(open, close) <= max(open, close) <= high",
            "volume": "volume >= 0",
            "amount": "amount >= 0",
        },
        freshness_policy={
            "expected_by": "18:00:00",
            "timezone": "Asia/Shanghai",
            "maximum_lag_seconds": 10_800,
        },
        retention_policy={
            "canonical": "indefinite",
            "raw": "seven_years",
        },
        storage_policy={
            "format": "parquet",
            "compression": "zstd",
            "partition_by": ["trade_date"],
        },
        preview_policy={
            "max_rows": 500,
            "max_range_days": 31,
            "default_fields": [
                "instrument_id",
                "trade_date",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ],
        },
        access_policy={
            "purposes": [
                "research",
                "backtest",
                "risk",
                "performance",
                "trading",
            ],
            "production_requires_fitness_evaluation": True,
        },
        default_quality_policy_version_id=CN_A_DAILY_BARS_QUALITY_POLICY_ID,
        compatibility=None,
        created_by="system:data-platform-catalog",
        published_at=None,
        created_at=_DEFINED_AT,
    )
    assert contract.schema_hash is not None
    checks = _check_definitions()
    materializations = (
        _materialization(
            definition_id=CN_A_DAILY_BARS_TUSHARE_DEFINITION_ID,
            code="cn_a_daily_bars_tushare",
            transform_ref=_TUSHARE_TRANSFORM_REF,
            code_hash=_TUSHARE_CODE_HASH,
            source_input=_source_input(
                input_name="tushare_daily",
                schema_hash=_TUSHARE_SCHEMA_HASH,
                request_mapping={
                    "instrument_id": "provider_identifier.ts_code",
                    "time_range.start": "start_date",
                    "time_range.end": "end_date",
                },
            ),
            output_schema_hash=contract.schema_hash,
        ),
        _materialization(
            definition_id=CN_A_DAILY_BARS_AKSHARE_DEFINITION_ID,
            code="cn_a_daily_bars_akshare",
            transform_ref=_AKSHARE_TRANSFORM_REF,
            code_hash=_AKSHARE_CODE_HASH,
            source_input=_source_input(
                input_name="akshare_hist",
                schema_hash=_AKSHARE_SCHEMA_HASH,
                request_mapping={
                    "instrument_id": "provider_identifier.symbol",
                    "time_range.start": "start_date",
                    "time_range.end": "end_date",
                    "period": "daily",
                    "adjust": "",
                },
            ),
            output_schema_hash=contract.schema_hash,
        ),
    )
    return AssetDefinition(
        asset=asset,
        contract=contract,
        materializations=materializations,
        checks=checks,
    )


def provide_cn_a_daily_bars_definition() -> AssetDefinition:
    """供 DefinitionRegistry 双次确定性求值的纯 provider。"""

    return build_cn_a_daily_bars_definition()


def register_cn_a_daily_bars_definition(
    registry: DefinitionRegistry,
) -> None:
    registry.register(
        CN_A_DAILY_BARS_ASSET_KEY,
        provide_cn_a_daily_bars_definition,
    )


def build_cn_a_daily_bars_quality_policy() -> QualityPolicyVersion:
    checks = _check_definitions()
    dimensions = tuple(
        sorted(
            {check.quality_dimension for check in checks},
            key=lambda item: item.value,
        )
    )
    return QualityPolicyVersion(
        id=CN_A_DAILY_BARS_QUALITY_POLICY_ID,
        data_contract_id=CN_A_DAILY_BARS_CONTRACT_ID,
        version=1,
        status=DefinitionStatus.DRAFT,
        check_specs=tuple(
            QualityPolicyCheckSpec(
                sequence=index,
                asset_check_definition_id=check.id,
                asset_check_code=check.code,
                asset_check_version=check.version,
                required=True,
            )
            for index, check in enumerate(checks, start=1)
        ),
        research_gate=QualityGate(
            max_warning_count=10,
            max_warning_ratio=0.001,
            max_error_count=0,
            max_error_ratio=0,
            required_dimensions=dimensions,
            block_on_critical=True,
        ),
        production_gate=QualityGate(
            max_warning_count=0,
            max_warning_ratio=0,
            max_error_count=0,
            max_error_ratio=0,
            required_dimensions=dimensions,
            block_on_critical=True,
        ),
        waiver_policy=QualityWaiverPolicy(
            enabled=True,
            allowed_approver_roles=("role:data-quality-approver",),
            allowed_purposes=(Purpose.RESEARCH, Purpose.BACKTEST),
            max_duration_seconds=172_800,
            approval_required=True,
            distinct_approver_required=True,
        ),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_daily_bars_source_selection_policy(
    binding: DailyBarsSourceBinding,
) -> SourceSelectionPolicy:
    """生成 TuShare 主来源、AKShare fallback 与 cross-check 的部署政策。"""

    universal = SourceCoverageFilter({})
    return SourceSelectionPolicy(
        id=CN_A_DAILY_BARS_SOURCE_SELECTION_POLICY_ID,
        data_asset_id=CN_A_DAILY_BARS_ASSET_ID,
        data_contract_id=CN_A_DAILY_BARS_CONTRACT_ID,
        version=1,
        status=DefinitionStatus.DRAFT,
        selection_granularity=SelectionGranularity.PARTITION,
        fallback_policy=FallbackPolicy(
            enabled=True,
            max_candidates_per_partition=1,
            mark_degraded=True,
            require_difference_evidence=True,
        ),
        mixed_source_policy=MixedSourcePolicy(
            mode=MixedSourceMode.SINGLE_SOURCE,
            manifest_attribution_required=True,
            field_level_mixing_allowed=False,
        ),
        quality_thresholds={
            "fallback_requires_primary_failure": True,
            "cross_check": {
                "price_absolute_tolerance": "0.000001",
                "volume_absolute_tolerance": 0,
                "amount_absolute_tolerance": "0.0001",
            },
        },
        quota_budget={
            "max_requests_per_run": 20_000,
            "max_rows_per_run": 6_000_000,
            "hard_limit": True,
        },
        manual_approval_rules={
            "fallback": "automatic_degraded",
            "source_override": "data_operator_required",
        },
        entries=(
            SourceSelectionPolicyEntry(
                priority=1,
                role=SourceSelectionRole.PRIMARY,
                materialization_definition_id=CN_A_DAILY_BARS_TUSHARE_DEFINITION_ID,
                source_id=binding.tushare_source_id,
                source_stream_id=binding.tushare_stream_id,
                coverage_filter=universal,
                enabled=True,
            ),
            SourceSelectionPolicyEntry(
                priority=2,
                role=SourceSelectionRole.FALLBACK,
                materialization_definition_id=CN_A_DAILY_BARS_AKSHARE_DEFINITION_ID,
                source_id=binding.akshare_source_id,
                source_stream_id=binding.akshare_stream_id,
                coverage_filter=universal,
                enabled=True,
            ),
            SourceSelectionPolicyEntry(
                priority=3,
                role=SourceSelectionRole.CROSS_CHECK,
                materialization_definition_id=CN_A_DAILY_BARS_AKSHARE_DEFINITION_ID,
                source_id=binding.akshare_source_id,
                source_stream_id=binding.akshare_stream_id,
                coverage_filter=universal,
                enabled=True,
            ),
        ),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_daily_bars_automation_policy(
    *,
    calendar_asset_id: str,
) -> AutomationPolicy:
    """生成收市后按已发布交易日历运行的默认自动化模板。"""

    return AutomationPolicy(
        id=CN_A_DAILY_BARS_AUTOMATION_POLICY_ID,
        policy_key=AutomationPolicyKey("cn_a_daily_bars_market_close"),
        revision=1,
        data_asset_id=CN_A_DAILY_BARS_ASSET_ID,
        data_contract_id=CN_A_DAILY_BARS_CONTRACT_ID,
        source_selection_policy_id=CN_A_DAILY_BARS_SOURCE_SELECTION_POLICY_ID,
        quality_policy_version_id=CN_A_DAILY_BARS_QUALITY_POLICY_ID,
        name="A 股日行情收市后自动物化",
        status=AutomationPolicyStatus.DRAFT,
        trigger=AutomationTrigger(
            AutomationTriggerType.MARKET_CALENDAR,
            {
                "calendar_asset_id": calendar_asset_id,
                "release_channel": ReleaseChannel.PRODUCTION.value,
                "session_event": "close",
                "offset_seconds": 10_800,
            },
        ),
        selection_mode=SelectionMode.RANGE,
        run_target=RunTarget.END_TO_END,
        scope_template={
            "time_range": {
                "start": "policy_created_at",
                "end": "scheduled_for",
            },
            "execution_budget": {
                "max_partitions": 366,
                "max_requests": 20_000,
            },
        },
        release_channel=ReleaseChannel.PRODUCTION,
        priority=20,
        overlap_policy=AutomationOverlapPolicy.COALESCE,
        catchup_policy=AutomationCatchupPolicy(
            mode=AutomationCatchupMode.LATEST,
            max_catchup_runs=1,
            max_lookback_seconds=604_800,
        ),
        max_concurrent_runs=1,
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        updated_at=_DEFINED_AT,
        next_fire_at=None,
        last_fire_at=None,
        lock_version=1,
    )


def _identity_batches(context: MaterializationContext) -> tuple[pa.RecordBatch, ...]:
    identities = context.upstream_inputs.get("instrument_identities")
    if identities is None:
        raise ValueError("缺少 instrument_identities 冻结 Snapshot。")
    if not identities.batches:
        raise ValueError("instrument_identities 冻结 Snapshot 不能为空。")
    if any(batch.schema != _IDENTITY_ARROW_SCHEMA for batch in identities.batches):
        raise ValueError("instrument_identities Snapshot schema 与冻结契约不一致。")
    return identities.batches


def _decimal(value: object, *, scale: int) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("数值字段不能为空或 bool。")
    try:
        parsed = Decimal(str(value))
        return parsed.quantize(Decimal(1).scaleb(-scale))
    except (InvalidOperation, ValueError):
        raise ValueError("来源数值字段不是有效十进制定点数。") from None


def _integer(value: object, *, multiplier: Decimal = Decimal(1)) -> int:
    parsed = _decimal(value, scale=6) * multiplier
    integral = parsed.to_integral_value()
    if parsed != integral or integral < 0:
        raise ValueError("成交量必须能归一为非负整数股数。")
    return int(integral)


def _parse_tushare_rows(payloads: Iterable[bytes]) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for payload in payloads:
        document = json.loads(payload)
        if not isinstance(document, Mapping) or document.get("code") != 0:
            raise ValueError("TuShare 原始对象不是成功 daily 响应。")
        data = document.get("data")
        if not isinstance(data, Mapping) or tuple(data.get("fields", ())) != _TUSHARE_FIELDS:
            raise ValueError("TuShare daily 原始字段发生漂移。")
        items = data.get("items")
        if not isinstance(items, list):
            raise ValueError("TuShare daily items 必须是数组。")
        for item in items:
            if not isinstance(item, list) or len(item) != len(_TUSHARE_FIELDS):
                raise ValueError("TuShare daily 行宽与冻结字段不一致。")
            records.append(dict(zip(_TUSHARE_FIELDS, item, strict=True)))
    return records


def _parse_akshare_rows(payloads: Iterable[bytes]) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for payload in payloads:
        document = json.loads(payload)
        if not isinstance(document, Mapping) or tuple(document.get("columns", ())) != (
            _AKSHARE_COLUMNS
        ):
            raise ValueError("AKShare stock_zh_a_hist 原始字段发生漂移。")
        data = document.get("data")
        if not isinstance(data, list):
            raise ValueError("AKShare stock_zh_a_hist data 必须是数组。")
        for item in data:
            if not isinstance(item, list) or len(item) != len(_AKSHARE_COLUMNS):
                raise ValueError("AKShare 行宽与冻结字段不一致。")
            records.append(dict(zip(_AKSHARE_COLUMNS, item, strict=True)))
    return records


def _record_batch(rows: list[dict[str, object]]) -> pa.RecordBatch:
    rows.sort(key=lambda row: (str(row["instrument_id"]), str(row["trade_date"])))
    arrays = [
        pa.array([row[field.name] for row in rows], type=field.type)
        for field in _CANONICAL_ARROW_SCHEMA
    ]
    return pa.RecordBatch.from_arrays(arrays, schema=_CANONICAL_ARROW_SCHEMA)


def _output(
    context: MaterializationContext,
    rows: list[dict[str, object]],
    *,
    source: str,
) -> MaterializationOutput:
    return MaterializationOutput(
        batches=(_record_batch(rows),),
        coverage=context.scope,
        lineage=context.lineage,
        metrics={
            "source": source,
            "source_row_count": len(rows),
            "canonical_row_count": len(rows),
        },
    )


def _materialization_time(context: MaterializationContext) -> datetime:
    return context.clock.started_at.astimezone(UTC)


def _tushare_transform(context: MaterializationContext) -> MaterializationOutput:
    raw = context.raw_inputs.get("tushare_daily")
    if raw is None:
        raise ValueError("缺少 tushare_daily 冻结输入。")
    instant = _materialization_time(context)
    identity_batches = _identity_batches(context)
    source_rows = _parse_tushare_rows(raw.payloads)
    parsed_dates = [
        datetime.strptime(str(row["trade_date"]), "%Y%m%d").date()
        for row in source_rows
    ]
    rows = [
        {
            "instrument_id": resolve_instrument_identity(
                identity_batches,
                provider_code="tushare",
                provider_identifier=str(row["ts_code"]),
                effective_date=trade_date,
                decision_time=instant,
            ),
            "trade_date": trade_date,
            "known_at": instant,
            "ingested_at": instant,
            "open": _decimal(row["open"], scale=6),
            "high": _decimal(row["high"], scale=6),
            "low": _decimal(row["low"], scale=6),
            "close": _decimal(row["close"], scale=6),
            "volume": _integer(row["vol"], multiplier=Decimal(100)),
            "amount": _decimal(row["amount"], scale=7)
            * Decimal(1000),
        }
        for row, trade_date in zip(source_rows, parsed_dates, strict=True)
    ]
    return _output(context, rows, source="tushare")


def _akshare_transform(context: MaterializationContext) -> MaterializationOutput:
    raw = context.raw_inputs.get("akshare_hist")
    if raw is None:
        raise ValueError("缺少 akshare_hist 冻结输入。")
    instant = _materialization_time(context)
    identity_batches = _identity_batches(context)
    source_rows = _parse_akshare_rows(raw.payloads)
    parsed_dates = [
        date.fromisoformat(str(row["日期"])[:10])
        for row in source_rows
    ]
    rows = [
        {
            "instrument_id": resolve_instrument_identity(
                identity_batches,
                provider_code="akshare",
                provider_identifier=str(row["股票代码"]),
                effective_date=trade_date,
                decision_time=instant,
            ),
            "trade_date": trade_date,
            "known_at": instant,
            "ingested_at": instant,
            "open": _decimal(row["开盘"], scale=6),
            "high": _decimal(row["最高"], scale=6),
            "low": _decimal(row["最低"], scale=6),
            "close": _decimal(row["收盘"], scale=6),
            "volume": _integer(row["成交量"]),
            "amount": _decimal(row["成交额"], scale=4),
        }
        for row, trade_date in zip(source_rows, parsed_dates, strict=True)
    ]
    return _output(context, rows, source="akshare")


def build_cn_a_daily_bars_transform_registry() -> TransformRegistry:
    registry = TransformRegistry()
    registry.register(
        RegisteredTransform(
            ref=_TUSHARE_TRANSFORM_REF,
            version=1,
            code_hash=_TUSHARE_CODE_HASH,
            transform=_tushare_transform,
        )
    )
    registry.register(
        RegisteredTransform(
            ref=_AKSHARE_TRANSFORM_REF,
            version=1,
            code_hash=_AKSHARE_CODE_HASH,
            transform=_akshare_transform,
        )
    )
    registry.seal()
    return registry


def _field_name(context: AssetCheckContext, parameter: str) -> str:
    value = context.parameters.get(parameter)
    if not isinstance(value, str) or value not in context.batches[0].schema.names:
        raise ValueError(f"{parameter} 必须引用已声明字段。")
    return value


def _ohlc_consistency_evaluator(
    context: AssetCheckContext,
) -> AssetCheckEvaluation:
    names = {
        key: _field_name(context, key)
        for key in ("open", "high", "low", "close")
    }
    table = pa.Table.from_batches(context.batches)
    values = {
        key: table[name].to_pylist()
        for key, name in names.items()
    }
    invalid_rows: list[int] = []
    for index, (open_, high, low, close) in enumerate(
        zip(
            values["open"],
            values["high"],
            values["low"],
            values["close"],
            strict=True,
        )
    ):
        if not (
            Decimal(0) < low
            and low <= min(open_, close)
            and max(open_, close) <= high
        ):
            invalid_rows.append(index)
    violation = (
        (
            AssetCheckViolation(
                code="ohlc_inconsistent",
                message="日行情存在非正价格或不满足 low <= open/close <= high 的记录。",
                location={"row_indexes": invalid_rows[:100]},
                observed_value={"invalid_count": len(invalid_rows)},
                expected_value={
                    "rule": "0 < low <= min(open, close) <= max(open, close) <= high"
                },
            ),
        )
        if invalid_rows
        else ()
    )
    evidence = {
        "checked_row_count": table.num_rows,
        "invalid_count": len(invalid_rows),
    }
    return AssetCheckEvaluation(
        metrics=evidence,
        violations=violation,
        evidence=evidence,
    )


def _scope_coverage_evaluator(
    context: AssetCheckContext,
) -> AssetCheckEvaluation:
    entity_field = _field_name(context, "entity_field")
    effective_field = _field_name(context, "effective_field")
    table = pa.Table.from_batches(context.batches)
    entities = table[entity_field].to_pylist()
    effective_dates = table[effective_field].to_pylist()
    expected_entities = set(context.coverage.entity_ids)
    actual_entities = set(entities)
    missing_entities = sorted(expected_entities - actual_entities)
    outside_indexes: list[int] = []
    partition_trade_date = dict(context.partition_key.dimensions).get("trade_date")
    for index, effective_date in enumerate(effective_dates):
        effective_at = datetime.combine(
            effective_date,
            datetime.min.time(),
            tzinfo=_SHANGHAI,
        ).astimezone(UTC)
        outside_time = not (
            context.coverage.time_range.start
            <= effective_at
            < context.coverage.time_range.end
        )
        outside_entity = bool(expected_entities) and entities[index] not in expected_entities
        outside_partition = (
            partition_trade_date is not None
            and effective_date.isoformat() != partition_trade_date
        )
        if outside_time or outside_entity or outside_partition:
            outside_indexes.append(index)
    violations: list[AssetCheckViolation] = []
    if outside_indexes:
        violations.append(
            AssetCheckViolation(
                code="row_outside_requested_scope",
                message="日行情记录超出冻结请求范围或逻辑分区。",
                location={"row_indexes": outside_indexes[:100]},
                observed_value={"outside_scope_count": len(outside_indexes)},
                expected_value={"partition": str(context.partition_key)},
            )
        )
    if missing_entities:
        violations.append(
            AssetCheckViolation(
                code="requested_entity_missing",
                message="冻结请求中的证券未出现在物化结果中。",
                location={"entity_field": entity_field},
                observed_value={"missing_entity_ids": missing_entities[:100]},
                expected_value={"missing_entity_count": 0},
            )
        )
    evidence = {
        "checked_row_count": table.num_rows,
        "outside_scope_count": len(outside_indexes),
        "missing_entity_count": len(missing_entities),
    }
    return AssetCheckEvaluation(
        metrics=evidence,
        violations=tuple(violations),
        evidence=evidence,
    )


def build_cn_a_daily_bars_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    for ref, evaluator in (
        ("row_count", row_count_evaluator),
        ("not_null", not_null_evaluator),
        ("unique_key", unique_key_evaluator),
        ("ohlc_consistency", _ohlc_consistency_evaluator),
        ("scope_coverage", _scope_coverage_evaluator),
    ):
        registry.register(
            RegisteredAssetCheckEvaluator(
                ref=AssetCheckEvaluatorRef(ref),
                evaluator=evaluator,
            )
        )
    registry.seal()
    return registry


def canonical_daily_bar_arrow_schema() -> pa.Schema:
    """返回无动态 metadata 的 canonical Arrow schema。"""

    return _CANONICAL_ARROW_SCHEMA


def daily_bar_source_schema_hashes() -> Mapping[str, ContentHash]:
    """供 Connector/AssetDefinition 契约测试对账来源 wire schema。"""

    return MappingProxyType(
        {
            "tushare.daily": _TUSHARE_SCHEMA_HASH,
            "akshare.stock_zh_a_hist": _AKSHARE_SCHEMA_HASH,
        }
    )


def instrument_identity_schema_definition() -> Mapping[str, object]:
    """返回日 K lookup 使用的正式 `cn_a_instruments` 契约。"""

    return _canonical_identity_schema_definition()


def instrument_identity_arrow_schema() -> pa.Schema:
    return _canonical_identity_arrow_schema()


def instrument_identity_schema_hash() -> ContentHash:
    return _canonical_identity_schema_hash()
