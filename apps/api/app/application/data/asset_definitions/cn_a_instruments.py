"""`cn_a_instruments` 永久证券身份资产定义、转换与治理模板。"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import NAMESPACE_URL, UUID, uuid5

import pyarrow as pa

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
from app.domain.data.orchestration import MaterializationKind, RunTarget, SelectionMode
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
from app.domain.data.scope import ReleaseChannel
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

CN_A_INSTRUMENTS_ASSET_KEY = AssetKey("cn_a_instruments")
CN_A_INSTRUMENTS_ASSET_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:data-asset:cn_a_instruments")
)
CN_A_INSTRUMENTS_CONTRACT_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:data-contract:cn_a_instruments:v1")
)
CN_A_INSTRUMENTS_MATERIALIZATION_ID = str(
    uuid5(
        NAMESPACE_URL,
        "wealth-quant:materialization:cn_a_instruments:instrument_registry:v1",
    )
)
CN_A_INSTRUMENTS_QUALITY_POLICY_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:quality-policy:cn_a_instruments:v1")
)
CN_A_INSTRUMENTS_SOURCE_SELECTION_POLICY_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:source-policy:cn_a_instruments:v1")
)
CN_A_INSTRUMENTS_AUTOMATION_POLICY_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:automation:cn_a_instruments:v1")
)

_DEFINED_AT = datetime(2026, 7, 30, tzinfo=UTC)
_CAPABILITY = CapabilityCode("instrument_identity_registry")
_TRANSFORM_REF = TransformRegistryKey("cn_a_instruments_registry_v1")
_PARTITION_PLANNER = PartitionPlannerRegistryKey("valid_from_daily_range_planner")
_CODE_HASH = stable_hash(
    {
        "asset": CN_A_INSTRUMENTS_ASSET_KEY,
        "source": "instrument_registry.instrument_identities",
        "transform_version": 1,
        "identity_rule": "instrument_id_is_authoritative_uuid",
        "revision_rule": "effective_known_ingested_three_temporal",
    }
)
_PROVIDER_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_IDENTIFIER_TYPE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MARKET_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{0,15}")
_EXCHANGE_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{0,15}")
_CURRENCY_PATTERN = re.compile(r"[A-Z]{3}")
_INSTRUMENT_TYPES = frozenset({"equity", "etf", "fund", "index", "bond"})
_STATUSES = frozenset({"active", "suspended", "delisted"})
_REGISTRY_FIELDS = (
    "instrument_id",
    "market",
    "exchange",
    "currency",
    "instrument_type",
    "name",
    "identifier_type",
    "identifier_value",
    "provider_code",
    "valid_from",
    "valid_to",
    "status",
    "known_at",
)
_REGISTRY_SCHEMA_HASH = stable_hash(
    {
        "format": "instrument_registry_json_v1",
        "fields": _REGISTRY_FIELDS,
    }
)

_SCHEMA_FIELDS: tuple[dict[str, object], ...] = (
    {
        "name": "instrument_id",
        "type": "uuid",
        "unit": None,
        "nullable": False,
        "description": "平台永久证券标识；代码、来源和市场状态变化不会改变该值。",
    },
    {
        "name": "market",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "规范市场代码，例如 CN_A、HK 或 US。",
    },
    {
        "name": "exchange",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "规范交易所 MIC 或平台冻结交易所代码。",
    },
    {
        "name": "currency",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "证券主要交易币种的 ISO 4217 代码。",
    },
    {
        "name": "instrument_type",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "来源无关证券类别。",
    },
    {
        "name": "name",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "该修订在 known_at 时点可知的证券名称。",
    },
    {
        "name": "identifier_type",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "标识类型，例如 ticker、isin 或 provider_code。",
    },
    {
        "name": "provider_code",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "发布该标识的来源或命名空间。",
    },
    {
        "name": "provider_identifier",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "来源在该有效期内使用的标识值。",
    },
    {
        "name": "valid_from",
        "type": "date",
        "unit": None,
        "nullable": False,
        "description": "标识业务有效期闭区间起点。",
    },
    {
        "name": "valid_to",
        "type": "date",
        "unit": None,
        "nullable": True,
        "description": "标识业务有效期闭区间终点；空表示仍有效。",
    },
    {
        "name": "status",
        "type": "string",
        "unit": None,
        "nullable": False,
        "description": "该修订的 active、suspended 或 delisted 状态。",
    },
    {
        "name": "known_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "登记信息首次可被平台知晓的 UTC 时点。",
    },
    {
        "name": "ingested_at",
        "type": "timestamp",
        "unit": None,
        "nullable": False,
        "description": "该修订进入本次物化的 UTC 时点。",
    },
)

_ARROW_SCHEMA = pa.schema(
    (
        pa.field("instrument_id", pa.string(), nullable=False),
        pa.field("market", pa.string(), nullable=False),
        pa.field("exchange", pa.string(), nullable=False),
        pa.field("currency", pa.string(), nullable=False),
        pa.field("instrument_type", pa.string(), nullable=False),
        pa.field("name", pa.string(), nullable=False),
        pa.field("identifier_type", pa.string(), nullable=False),
        pa.field("provider_code", pa.string(), nullable=False),
        pa.field("provider_identifier", pa.string(), nullable=False),
        pa.field("valid_from", pa.date32(), nullable=False),
        pa.field("valid_to", pa.date32(), nullable=True),
        pa.field("status", pa.string(), nullable=False),
        pa.field("known_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
    )
)

_CHECK_SPECS: tuple[
    tuple[
        str,
        str,
        QualityDimension,
        Mapping[str, object],
        QualitySeverity,
        Mapping[str, object],
    ],
    ...,
] = (
    (
        "instrument_registry_non_empty",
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
        "instrument_identity_required_fields",
        "not_null",
        QualityDimension.IDENTITY,
        {
            "fields": [
                field["name"] for field in _SCHEMA_FIELDS if not field["nullable"]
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
        "instrument_identity_revision_unique",
        "unique_key",
        QualityDimension.UNIQUENESS,
        {
            "fields": [
                "instrument_id",
                "provider_code",
                "identifier_type",
                "provider_identifier",
                "valid_from",
                "known_at",
            ]
        },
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
        "instrument_identity_intervals_consistent",
        "instrument_identity_intervals",
        QualityDimension.CONSISTENCY,
        {},
        QualitySeverity.CRITICAL,
        {
            "type": "object",
            "required": ["checked_row_count", "collision_count"],
            "properties": {
                "checked_row_count": {"type": "integer", "minimum": 0},
                "collision_count": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        },
    ),
)


@dataclass(frozen=True, slots=True)
class InstrumentRegistrySourceBinding:
    source_id: str
    source_stream_id: str

    def __post_init__(self) -> None:
        for field_name in ("source_id", "source_stream_id"):
            try:
                UUID(getattr(self, field_name))
            except (AttributeError, TypeError, ValueError):
                raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def resolve_instrument_identity(
    batches: tuple[pa.RecordBatch, ...],
    *,
    provider_code: str,
    provider_identifier: str,
    effective_date: date,
    decision_time: datetime,
    identifier_type: str = "provider_code",
) -> str:
    """按业务有效期和双系统时点解析唯一永久证券身份。"""

    if decision_time.tzinfo is None or decision_time.utcoffset() is None:
        raise ValueError("decision_time 必须带明确时区。")
    decision_time = decision_time.astimezone(UTC)
    candidates: list[dict[str, object]] = []
    for row in pa.Table.from_batches(batches).to_pylist():
        valid_from = row["valid_from"]
        valid_to = row["valid_to"]
        known_at = row["known_at"]
        ingested_at = row["ingested_at"]
        if (
            row["provider_code"] == provider_code
            and row["identifier_type"] == identifier_type
            and row["provider_identifier"] == provider_identifier
            and isinstance(valid_from, date)
            and valid_from <= effective_date
            and (valid_to is None or effective_date <= valid_to)
            and isinstance(known_at, datetime)
            and known_at <= decision_time
            and isinstance(ingested_at, datetime)
            and ingested_at <= decision_time
        ):
            candidates.append(row)
    if not candidates:
        raise LookupError("冻结证券身份 Snapshot 中不存在请求时点可见的标识映射。")
    latest_by_instrument: dict[str, dict[str, object]] = {}
    for row in candidates:
        instrument_id = str(row["instrument_id"])
        previous = latest_by_instrument.get(instrument_id)
        if previous is None or (
            row["known_at"],
            row["ingested_at"],
        ) > (
            previous["known_at"],
            previous["ingested_at"],
        ):
            latest_by_instrument[instrument_id] = row
    if len(latest_by_instrument) != 1:
        raise LookupError("冻结证券身份 Snapshot 在请求时点存在歧义映射。")
    return next(iter(latest_by_instrument))


def build_cn_a_instruments_definition() -> AssetDefinition:
    asset = DataAsset(
        id=CN_A_INSTRUMENTS_ASSET_ID,
        asset_key=CN_A_INSTRUMENTS_ASSET_KEY,
        name="全球证券永久身份",
        description="保存不随 ticker、市场状态或来源代码变化的永久证券身份与标识有效期历史。",
        domain="reference_data",
        owner="team:quant-data",
        asset_kind=AssetKind.REFERENCE,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=_DEFINED_AT,
    )
    contract = DataContract(
        id=CN_A_INSTRUMENTS_CONTRACT_ID,
        data_asset_id=asset.id,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": list(_SCHEMA_FIELDS)},
        primary_key=(
            "instrument_id",
            "provider_code",
            "identifier_type",
            "provider_identifier",
            "valid_from",
            "known_at",
        ),
        entity_keys=("instrument_id",),
        grain={
            "description": "每个永久证券、来源标识、业务有效期和已知修订一行",
            "dimensions": [
                "instrument_id",
                "provider_code",
                "identifier_type",
                "provider_identifier",
                "valid_from",
                "known_at",
            ],
        },
        partition_spec={"fields": ["valid_from"], "transform": "day"},
        sort_spec={
            "fields": [
                "instrument_id",
                "provider_code",
                "identifier_type",
                "valid_from",
                "known_at",
            ]
        },
        effective_time_field="valid_from",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="event",
        currency_semantics={
            "currency_field": "currency",
            "values": "ISO_4217",
        },
        normalization_semantics={
            "identity_authority": "controlled_instrument_registry",
            "instrument_id": "authoritative_uuid_never_derived_from_ticker",
            "validity": "closed_date_interval",
            "source_fields_exposed": False,
        },
        contract_constraints={
            "validity": "valid_to is null or valid_to >= valid_from",
            "identifier_collision": "same namespace and value cannot overlap across instruments",
            "status": sorted(_STATUSES),
        },
        freshness_policy={
            "maximum_lag_seconds": 86_400,
            "measured_from": "known_at",
        },
        retention_policy={"canonical": "indefinite", "raw": "indefinite"},
        storage_policy={
            "format": "parquet",
            "compression": "zstd",
            "partition_by": ["valid_from"],
        },
        preview_policy={
            "max_rows": 500,
            "max_range_days": 3660,
            "default_fields": [
                "instrument_id",
                "market",
                "exchange",
                "identifier_type",
                "provider_code",
                "provider_identifier",
                "valid_from",
                "valid_to",
                "status",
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
        default_quality_policy_version_id=CN_A_INSTRUMENTS_QUALITY_POLICY_ID,
        compatibility=None,
        created_by="system:data-platform-catalog",
        published_at=None,
        created_at=_DEFINED_AT,
    )
    assert contract.schema_hash is not None
    checks = _check_definitions()
    materialization = MaterializationDefinition(
        id=CN_A_INSTRUMENTS_MATERIALIZATION_ID,
        data_contract_id=CN_A_INSTRUMENTS_CONTRACT_ID,
        code=DefinitionCode("cn_a_instruments_registry"),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=MaterializationKind.IMPORT,
        transform_ref=_TRANSFORM_REF,
        transform_version=1,
        code_hash=_CODE_HASH,
        parameter_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        default_parameters={},
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=256,
            timeout_seconds=120,
            max_rows=2_000_000,
            max_output_bytes=536_870_912,
        ),
        partition_planner_ref=_PARTITION_PLANNER,
        asset_check_codes=tuple(AssetCheckCode(item[0]) for item in _CHECK_SPECS),
        deterministic=True,
        inputs=(
            MaterializationInput(
                input_name="instrument_registry",
                sequence=1,
                input_kind=MaterializationInputKind.SOURCE_STREAM,
                stream_capability_code=_CAPABILITY,
                upstream_asset_key=None,
                required=True,
                join_role=MaterializationJoinRole.PRIMARY,
                request_mapping={
                    "delivery_ref": "run.parameters.delivery_ref",
                    "content_sha256": "run.parameters.content_sha256",
                    "published_at": "run.parameters.published_at",
                },
                selection_policy={"mode": "single_authoritative_delivery"},
                required_schema_hash=_REGISTRY_SCHEMA_HASH,
                allow_empty=False,
                completeness_rule={
                    "mode": "whole_delivery",
                    "require_checksum_match": True,
                },
            ),
        ),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )
    return AssetDefinition(
        asset=asset,
        contract=contract,
        materializations=(materialization,),
        checks=checks,
    )


def provide_cn_a_instruments_definition() -> AssetDefinition:
    return build_cn_a_instruments_definition()


def register_cn_a_instruments_definition(registry: DefinitionRegistry) -> None:
    registry.register(CN_A_INSTRUMENTS_ASSET_KEY, provide_cn_a_instruments_definition)


def build_cn_a_instruments_quality_policy() -> QualityPolicyVersion:
    checks = _check_definitions()
    dimensions = tuple(
        sorted({item.quality_dimension for item in checks}, key=lambda item: item.value)
    )
    return QualityPolicyVersion(
        id=CN_A_INSTRUMENTS_QUALITY_POLICY_ID,
        data_contract_id=CN_A_INSTRUMENTS_CONTRACT_ID,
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
            max_warning_count=0,
            max_warning_ratio=0,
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
            enabled=False,
            allowed_approver_roles=(),
            allowed_purposes=(),
            max_duration_seconds=0,
            approval_required=False,
            distinct_approver_required=False,
        ),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_instruments_source_selection_policy(
    binding: InstrumentRegistrySourceBinding,
) -> SourceSelectionPolicy:
    return SourceSelectionPolicy(
        id=CN_A_INSTRUMENTS_SOURCE_SELECTION_POLICY_ID,
        data_asset_id=CN_A_INSTRUMENTS_ASSET_ID,
        data_contract_id=CN_A_INSTRUMENTS_CONTRACT_ID,
        version=1,
        status=DefinitionStatus.DRAFT,
        selection_granularity=SelectionGranularity.RUN,
        fallback_policy=FallbackPolicy(
            enabled=False,
            max_candidates_per_partition=0,
            mark_degraded=False,
            require_difference_evidence=False,
        ),
        mixed_source_policy=MixedSourcePolicy(
            mode=MixedSourceMode.SINGLE_SOURCE,
            manifest_attribution_required=True,
            field_level_mixing_allowed=False,
        ),
        quality_thresholds={
            "checksum_required": True,
            "identity_collision_tolerance": 0,
        },
        quota_budget={
            "max_requests_per_run": 10,
            "max_rows_per_run": 2_000_000,
            "hard_limit": True,
        },
        manual_approval_rules={
            "delivery": "data_operator_required",
            "source_override": "forbidden",
        },
        entries=(
            SourceSelectionPolicyEntry(
                priority=1,
                role=SourceSelectionRole.PRIMARY,
                materialization_definition_id=CN_A_INSTRUMENTS_MATERIALIZATION_ID,
                source_id=binding.source_id,
                source_stream_id=binding.source_stream_id,
                coverage_filter=SourceCoverageFilter({}),
                enabled=True,
            ),
        ),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_instruments_automation_policy() -> AutomationPolicy:
    return AutomationPolicy(
        id=CN_A_INSTRUMENTS_AUTOMATION_POLICY_ID,
        policy_key=AutomationPolicyKey("cn_a_instruments_daily_registry"),
        revision=1,
        data_asset_id=CN_A_INSTRUMENTS_ASSET_ID,
        data_contract_id=CN_A_INSTRUMENTS_CONTRACT_ID,
        source_selection_policy_id=CN_A_INSTRUMENTS_SOURCE_SELECTION_POLICY_ID,
        quality_policy_version_id=CN_A_INSTRUMENTS_QUALITY_POLICY_ID,
        name="证券身份登记每日物化",
        status=AutomationPolicyStatus.DRAFT,
        trigger=AutomationTrigger(
            AutomationTriggerType.CRON,
            {"expression": "30 6 * * *", "timezone": "Asia/Shanghai"},
        ),
        selection_mode=SelectionMode.INCREMENTAL,
        run_target=RunTarget.END_TO_END,
        scope_template={
            "time_range": {"start": "last_success", "end": "scheduled_for"},
            "execution_budget": {
                "max_partitions": 366,
                "max_requests": 10,
            },
        },
        release_channel=ReleaseChannel.PRODUCTION,
        priority=10,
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


def _check_definitions() -> tuple[AssetCheckDefinition, ...]:
    return tuple(
        AssetCheckDefinition(
            id=str(
                uuid5(
                    NAMESPACE_URL,
                    f"wealth-quant:cn_a_instruments:check:{code}:v1",
                )
            ),
            code=AssetCheckCode(code),
            version=1,
            status=DefinitionStatus.DRAFT,
            target_kind=AssetCheckTargetKind.ASSET,
            target_ref={"data_asset_id": CN_A_INSTRUMENTS_ASSET_ID},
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
        for code, evaluator_ref, dimension, parameters, severity, evidence_schema in _CHECK_SPECS
    )


def _transform(context: MaterializationContext) -> MaterializationOutput:
    raw = context.raw_inputs.get("instrument_registry")
    if raw is None:
        raise ValueError("缺少 instrument_registry 冻结输入。")
    ingested_at = context.clock.started_at.astimezone(UTC)
    rows: list[dict[str, object]] = []
    for payload in raw.payloads:
        document = json.loads(payload.decode("utf-8"))
        if not isinstance(document, Mapping) or document.get("schema_version") != 1:
            raise ValueError("身份登记交付 schema_version 无效。")
        source_rows = document.get("rows")
        if not isinstance(source_rows, list):
            raise ValueError("身份登记交付 rows 必须是数组。")
        for raw_row in source_rows:
            rows.append(_canonical_row(raw_row, ingested_at=ingested_at))
    partition_date = (
        dict(context.scope.partitions[0].dimensions).get("valid_from")
        if len(context.scope.partitions) == 1
        else None
    )
    if partition_date is not None:
        rows = [
            row
            for row in rows
            if isinstance(row["valid_from"], date)
            and row["valid_from"].isoformat() == partition_date
        ]
    _validate_identity_intervals(rows)
    rows.sort(
        key=lambda row: (
            str(row["instrument_id"]),
            str(row["provider_code"]),
            str(row["identifier_type"]),
            str(row["provider_identifier"]),
            str(row["valid_from"]),
            str(row["known_at"]),
        )
    )
    arrays = [
        pa.array([row[field.name] for row in rows], type=field.type)
        for field in _ARROW_SCHEMA
    ]
    return MaterializationOutput(
        batches=(pa.RecordBatch.from_arrays(arrays, schema=_ARROW_SCHEMA),),
        coverage=context.scope,
        lineage=context.lineage,
        metrics={
            "source_row_count": len(rows),
            "canonical_row_count": len(rows),
            "authoritative_identity_count": len(
                {str(row["instrument_id"]) for row in rows}
            ),
        },
    )


def _canonical_row(raw_row: object, *, ingested_at: datetime) -> dict[str, object]:
    if not isinstance(raw_row, Mapping) or tuple(raw_row) != _REGISTRY_FIELDS:
        raise ValueError("身份登记行字段序列与冻结 wire schema 不一致。")
    if not all(isinstance(raw_row[field], str) for field in _REGISTRY_FIELDS):
        raise TypeError("身份登记行字段必须使用字符串编码。")
    instrument_id = str(UUID(raw_row["instrument_id"]))
    market = raw_row["market"]
    exchange = raw_row["exchange"]
    currency = raw_row["currency"]
    instrument_type = raw_row["instrument_type"]
    name = raw_row["name"]
    identifier_type = raw_row["identifier_type"]
    provider_code = raw_row["provider_code"]
    provider_identifier = raw_row["identifier_value"]
    valid_from = date.fromisoformat(raw_row["valid_from"])
    valid_to = (
        date.fromisoformat(raw_row["valid_to"]) if raw_row["valid_to"] else None
    )
    status = raw_row["status"]
    known_at = _parse_timestamp(raw_row["known_at"])
    if _MARKET_PATTERN.fullmatch(market) is None:
        raise ValueError("market 必须是规范大写市场代码。")
    if _EXCHANGE_PATTERN.fullmatch(exchange) is None:
        raise ValueError("exchange 必须是规范大写交易所代码。")
    if _CURRENCY_PATTERN.fullmatch(currency) is None:
        raise ValueError("currency 必须是 ISO 4217 代码。")
    if instrument_type not in _INSTRUMENT_TYPES:
        raise ValueError("instrument_type 不受支持。")
    if not name or name != name.strip() or len(name) > 160:
        raise ValueError("name 必须是无首尾空白的短文本。")
    if _IDENTIFIER_TYPE_PATTERN.fullmatch(identifier_type) is None:
        raise ValueError("identifier_type 必须是小写稳定代码。")
    if _PROVIDER_PATTERN.fullmatch(provider_code) is None:
        raise ValueError("provider_code 必须是小写稳定代码。")
    if (
        not provider_identifier
        or provider_identifier != provider_identifier.strip()
        or len(provider_identifier) > 160
    ):
        raise ValueError("identifier_value 必须是无首尾空白的短文本。")
    if valid_to is not None and valid_to < valid_from:
        raise ValueError("valid_to 不能早于 valid_from。")
    if status not in _STATUSES:
        raise ValueError("status 不受支持。")
    if known_at > ingested_at:
        raise ValueError("known_at 不能晚于本次物化时点。")
    return {
        "instrument_id": instrument_id,
        "market": market,
        "exchange": exchange,
        "currency": currency,
        "instrument_type": instrument_type,
        "name": name,
        "identifier_type": identifier_type,
        "provider_code": provider_code,
        "provider_identifier": provider_identifier,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "status": status,
        "known_at": known_at,
        "ingested_at": ingested_at,
    }


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("known_at 必须带明确时区。")
    return parsed.astimezone(UTC)


def _validate_identity_intervals(rows: list[dict[str, object]]) -> list[int]:
    grouped: dict[tuple[str, str, str], list[tuple[int, dict[str, object]]]] = (
        defaultdict(list)
    )
    for index, row in enumerate(rows):
        grouped[
            (
                str(row["provider_code"]),
                str(row["identifier_type"]),
                str(row["provider_identifier"]),
            )
        ].append((index, row))
    collisions: set[int] = set()
    for candidates in grouped.values():
        for left_position, (left_index, left) in enumerate(candidates):
            for right_index, right in candidates[left_position + 1 :]:
                if left["instrument_id"] == right["instrument_id"]:
                    continue
                left_start = left["valid_from"]
                right_start = right["valid_from"]
                left_end = left["valid_to"]
                right_end = right["valid_to"]
                assert isinstance(left_start, date)
                assert isinstance(right_start, date)
                assert left_end is None or isinstance(left_end, date)
                assert right_end is None or isinstance(right_end, date)
                if (
                    (left_end is None or right_start <= left_end)
                    and (right_end is None or left_start <= right_end)
                ):
                    collisions.update((left_index, right_index))
    if collisions:
        raise ValueError("同一来源标识的有效期不能跨永久证券重叠。")
    return sorted(collisions)


def _interval_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    table = pa.Table.from_batches(context.batches)
    rows = table.to_pylist()
    collision_indexes: list[int] = []
    try:
        collision_indexes = _validate_identity_intervals(rows)
    except ValueError:
        collision_indexes = list(range(min(table.num_rows, 100)))
    violations = (
        (
            AssetCheckViolation(
                code="identifier_interval_collision",
                message="同一来源标识的有效期跨永久证券发生重叠。",
                location={"row_indexes": collision_indexes[:100]},
                observed_value={"collision_count": len(collision_indexes)},
                expected_value={"collision_count": 0},
            ),
        )
        if collision_indexes
        else ()
    )
    evidence = {
        "checked_row_count": table.num_rows,
        "collision_count": len(collision_indexes),
    }
    return AssetCheckEvaluation(
        metrics=evidence,
        violations=violations,
        evidence=evidence,
    )


def build_cn_a_instruments_transform_registry() -> TransformRegistry:
    registry = TransformRegistry()
    registry.register(
        RegisteredTransform(
            ref=_TRANSFORM_REF,
            version=1,
            code_hash=_CODE_HASH,
            transform=_transform,
        )
    )
    registry.seal()
    return registry


def build_cn_a_instruments_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    for ref, evaluator in (
        ("row_count", row_count_evaluator),
        ("not_null", not_null_evaluator),
        ("unique_key", unique_key_evaluator),
        ("instrument_identity_intervals", _interval_evaluator),
    ):
        registry.register(
            RegisteredAssetCheckEvaluator(
                ref=AssetCheckEvaluatorRef(ref),
                evaluator=evaluator,
            )
        )
    registry.seal()
    return registry


def instrument_identity_schema_definition() -> Mapping[str, object]:
    return {"fields": list(_SCHEMA_FIELDS)}


def instrument_identity_arrow_schema() -> pa.Schema:
    return _ARROW_SCHEMA


def instrument_identity_schema_hash() -> ContentHash:
    definition = build_cn_a_instruments_definition()
    assert definition.contract.schema_hash is not None
    return definition.contract.schema_hash


def instrument_registry_source_schema_hash() -> ContentHash:
    return _REGISTRY_SCHEMA_HASH
