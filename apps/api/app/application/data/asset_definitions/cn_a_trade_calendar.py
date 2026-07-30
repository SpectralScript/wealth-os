"""`cn_a_trade_calendar` 交易日历、交易时段与市场规则资产。"""

from __future__ import annotations

import json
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
    ContractVersion,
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
    QualityDimension,
    QualityGate,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QualitySeverity,
    QualityWaiverPolicy,
    SelectionGranularity,
    SourceCoverageFilter,
    SourceSelectionPolicy,
    SourceSelectionPolicyEntry,
    SourceSelectionRole,
    TransformRegistryKey,
    stable_hash,
)

CN_A_TRADE_CALENDAR_ASSET_KEY = AssetKey("cn_a_trade_calendar")
CN_A_TRADE_CALENDAR_ASSET_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:data-asset:cn_a_trade_calendar")
)
CN_A_TRADE_CALENDAR_CONTRACT_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:data-contract:cn_a_trade_calendar:v1")
)
CN_A_TRADE_CALENDAR_MATERIALIZATION_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:materialization:cn_a_trade_calendar:v1")
)
CN_A_TRADE_CALENDAR_QUALITY_POLICY_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:quality-policy:cn_a_trade_calendar:v1")
)
CN_A_TRADE_CALENDAR_SOURCE_SELECTION_POLICY_ID = str(
    uuid5(NAMESPACE_URL, "wealth-quant:source-policy:cn_a_trade_calendar:v1")
)

_DEFINED_AT = datetime(2026, 7, 30, tzinfo=UTC)
_CAPABILITY = CapabilityCode("market_calendar_session_rule")
_TRANSFORM_REF = TransformRegistryKey("cn_a_trade_calendar_registry_v1")
_PLANNER = PartitionPlannerRegistryKey("session_date_daily_range_planner")
_RAW_FIELDS = (
    "market",
    "session_date",
    "session_type",
    "opens_at",
    "closes_at",
    "settlement_date",
    "rule_code",
    "rule_value",
    "rule_effective_from",
    "rule_effective_to",
    "known_at",
)
_RAW_SCHEMA_HASH = stable_hash(
    {
        "format": "controlled_json_rows_v1",
        "stream_key": "market_sessions",
        "fields": _RAW_FIELDS,
    }
)
_CODE_HASH = stable_hash(
    {
        "asset": "cn_a_trade_calendar",
        "source": "cn_market_calendar_registry.market_sessions",
        "transform_version": 1,
        "session_semantics": "explicit_open_closed_half_day",
        "revision_semantics": "point_in_time_known_at",
    }
)


def _field(
    name: str,
    type_: str,
    description: str,
    *,
    nullable: bool = False,
) -> dict[str, object]:
    return {
        "name": name,
        "type": type_,
        "unit": None,
        "nullable": nullable,
        "description": description,
    }


_SCHEMA_FIELDS: tuple[dict[str, object], ...] = (
    _field("market", "string", "规范市场代码。"),
    _field("session_date", "date", "市场当地交易日期。"),
    _field("session_type", "string", "open、closed 或 half_day。"),
    _field("opens_at", "timestamp", "开市 UTC 时点；closed 为空。", nullable=True),
    _field("closes_at", "timestamp", "收市 UTC 时点；closed 为空。", nullable=True),
    _field("settlement_date", "date", "该交易日对应结算日期。"),
    _field("rule_code", "string", "该日生效的市场规则代码。"),
    _field("rule_value", "string", "规则的规范字符串值。"),
    _field("rule_effective_from", "date", "规则有效期起点。"),
    _field(
        "rule_effective_to",
        "date",
        "规则有效期终点；空表示持续有效。",
        nullable=True,
    ),
    _field("known_at", "timestamp", "该日历修订可知的 UTC 时点。"),
    _field("ingested_at", "timestamp", "该修订进入平台的 UTC 时点。"),
)
_ARROW_SCHEMA = pa.schema(
    (
        pa.field("market", pa.string(), nullable=False),
        pa.field("session_date", pa.date32(), nullable=False),
        pa.field("session_type", pa.string(), nullable=False),
        pa.field("opens_at", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("closes_at", pa.timestamp("us", tz="UTC"), nullable=True),
        pa.field("settlement_date", pa.date32(), nullable=False),
        pa.field("rule_code", pa.string(), nullable=False),
        pa.field("rule_value", pa.string(), nullable=False),
        pa.field("rule_effective_from", pa.date32(), nullable=False),
        pa.field("rule_effective_to", pa.date32(), nullable=True),
        pa.field("known_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
    )
)


@dataclass(frozen=True, slots=True)
class TradeCalendarSourceBinding:
    source_id: str
    source_stream_id: str

    def __post_init__(self) -> None:
        for name in ("source_id", "source_stream_id"):
            try:
                UUID(getattr(self, name))
            except (AttributeError, TypeError, ValueError):
                raise ValueError(f"{name} 必须是规范 UUID。") from None


def build_cn_a_trade_calendar_definition() -> AssetDefinition:
    asset = DataAsset(
        id=CN_A_TRADE_CALENDAR_ASSET_ID,
        asset_key=CN_A_TRADE_CALENDAR_ASSET_KEY,
        name="中国 A 股交易日历与市场规则",
        description="提供交易日、完整/半日时段、结算日及按历史时点生效的市场规则。",
        domain="reference_data",
        owner="team:quant-data",
        asset_kind=AssetKind.REFERENCE,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=_DEFINED_AT,
    )
    contract = DataContract(
        id=CN_A_TRADE_CALENDAR_CONTRACT_ID,
        data_asset_id=asset.id,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": list(_SCHEMA_FIELDS)},
        primary_key=("market", "session_date", "known_at"),
        entity_keys=("market",),
        grain={
            "description": "每个市场、交易日期和日历修订一行",
            "dimensions": ["market", "session_date", "known_at"],
        },
        partition_spec={"fields": ["session_date"], "transform": "day"},
        sort_spec={"fields": ["market", "session_date", "known_at"]},
        effective_time_field="session_date",
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="Asia/Shanghai",
        frequency="calendar_day",
        currency_semantics={},
        normalization_semantics={
            "session_types": ["open", "closed", "half_day"],
            "timestamp_timezone": "UTC",
            "date_timezone": "Asia/Shanghai",
            "rule_validity": "closed_date_interval",
            "source_fields_exposed": False,
        },
        contract_constraints={
            "closed_session": "opens_at and closes_at are null",
            "open_session": "opens_at < closes_at",
            "rule_validity": "rule_effective_to is null or >= rule_effective_from",
        },
        freshness_policy={
            "maximum_lag_seconds": 86_400,
            "future_horizon_days": 370,
        },
        retention_policy={"canonical": "indefinite", "raw": "indefinite"},
        storage_policy={
            "format": "parquet",
            "compression": "zstd",
            "partition_by": ["session_date"],
        },
        preview_policy={
            "max_rows": 1000,
            "max_range_days": 740,
            "default_fields": [
                "market",
                "session_date",
                "session_type",
                "opens_at",
                "closes_at",
                "rule_code",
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
        default_quality_policy_version_id=CN_A_TRADE_CALENDAR_QUALITY_POLICY_ID,
        compatibility=None,
        created_by="system:data-platform-catalog",
        published_at=None,
        created_at=_DEFINED_AT,
    )
    assert contract.schema_hash is not None
    checks = _checks()
    materialization = MaterializationDefinition(
        id=CN_A_TRADE_CALENDAR_MATERIALIZATION_ID,
        data_contract_id=contract.id,
        code=DefinitionCode("cn_a_trade_calendar_registry"),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=MaterializationKind.IMPORT,
        transform_ref=_TRANSFORM_REF,
        transform_version=1,
        code_hash=_CODE_HASH,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
        default_parameters={},
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(
            memory_mb=256,
            timeout_seconds=120,
            max_rows=1_000_000,
            max_output_bytes=268_435_456,
        ),
        partition_planner_ref=_PLANNER,
        asset_check_codes=tuple(item.code for item in checks),
        deterministic=True,
        inputs=(
            MaterializationInput(
                input_name="market_sessions",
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
                required_schema_hash=_RAW_SCHEMA_HASH,
                allow_empty=False,
                completeness_rule={
                    "mode": "full_market_date_range",
                    "closed_days_required": True,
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


def provide_cn_a_trade_calendar_definition() -> AssetDefinition:
    return build_cn_a_trade_calendar_definition()


def register_cn_a_trade_calendar_definition(registry: DefinitionRegistry) -> None:
    registry.register(
        CN_A_TRADE_CALENDAR_ASSET_KEY,
        provide_cn_a_trade_calendar_definition,
    )


def build_cn_a_trade_calendar_quality_policy() -> QualityPolicyVersion:
    checks = _checks()
    dimensions = tuple(
        sorted({item.quality_dimension for item in checks}, key=lambda item: item.value)
    )
    return QualityPolicyVersion(
        id=CN_A_TRADE_CALENDAR_QUALITY_POLICY_ID,
        data_contract_id=CN_A_TRADE_CALENDAR_CONTRACT_ID,
        version=1,
        status=DefinitionStatus.DRAFT,
        check_specs=tuple(
            QualityPolicyCheckSpec(
                sequence=index,
                asset_check_definition_id=check.id,
                asset_check_code=check.code,
                asset_check_version=1,
                required=True,
            )
            for index, check in enumerate(checks, start=1)
        ),
        research_gate=QualityGate(0, 0, 0, 0, dimensions, True),
        production_gate=QualityGate(0, 0, 0, 0, dimensions, True),
        waiver_policy=QualityWaiverPolicy(False, (), (), 0, False, False),
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )


def build_cn_a_trade_calendar_source_selection_policy(
    binding: TradeCalendarSourceBinding,
) -> SourceSelectionPolicy:
    return SourceSelectionPolicy(
        id=CN_A_TRADE_CALENDAR_SOURCE_SELECTION_POLICY_ID,
        data_asset_id=CN_A_TRADE_CALENDAR_ASSET_ID,
        data_contract_id=CN_A_TRADE_CALENDAR_CONTRACT_ID,
        version=1,
        status=DefinitionStatus.DRAFT,
        selection_granularity=SelectionGranularity.RUN,
        fallback_policy=FallbackPolicy(False, 0, False, False),
        mixed_source_policy=MixedSourcePolicy(
            MixedSourceMode.SINGLE_SOURCE,
            True,
            False,
        ),
        quality_thresholds={
            "session_semantic_errors": 0,
            "missing_calendar_dates": 0,
        },
        quota_budget={
            "max_requests_per_run": 10,
            "max_rows_per_run": 1_000_000,
            "hard_limit": True,
        },
        manual_approval_rules={"source_override": "forbidden"},
        entries=(
            SourceSelectionPolicyEntry(
                priority=1,
                role=SourceSelectionRole.PRIMARY,
                materialization_definition_id=CN_A_TRADE_CALENDAR_MATERIALIZATION_ID,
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


def _checks() -> tuple[AssetCheckDefinition, ...]:
    specs: tuple[
        tuple[str, str, QualityDimension, Mapping[str, object]],
        ...,
    ] = (
        (
            "trade_calendar_non_empty",
            "row_count",
            QualityDimension.COMPLETENESS,
            {"min_rows": 1},
        ),
        (
            "trade_calendar_required",
            "not_null",
            QualityDimension.COMPLETENESS,
            {
                "fields": [
                    field["name"] for field in _SCHEMA_FIELDS if not field["nullable"]
                ]
            },
        ),
        (
            "trade_calendar_revision_unique",
            "unique_key",
            QualityDimension.UNIQUENESS,
            {"fields": ["market", "session_date", "known_at"]},
        ),
        (
            "trade_calendar_session_semantics",
            "session_semantics",
            QualityDimension.CONSISTENCY,
            {},
        ),
    )
    return tuple(
        AssetCheckDefinition(
            id=str(uuid5(NAMESPACE_URL, f"wealth-quant:calendar-check:{code}:v1")),
            code=AssetCheckCode(code),
            version=1,
            status=DefinitionStatus.DRAFT,
            target_kind=AssetCheckTargetKind.ASSET,
            target_ref={"data_asset_id": CN_A_TRADE_CALENDAR_ASSET_ID},
            quality_dimension=dimension,
            evaluator_ref=AssetCheckEvaluatorRef(evaluator),
            parameters=parameters,
            default_severity=QualitySeverity.CRITICAL,
            execution_phase=AssetCheckExecutionPhase.POST_TRANSFORM,
            evidence_schema={
                "type": "object",
                "additionalProperties": True,
            },
            created_by="system:data-platform-catalog",
            created_at=_DEFINED_AT,
            activated_at=None,
        )
        for code, evaluator, dimension, parameters in specs
    )


def _transform(context: MaterializationContext) -> MaterializationOutput:
    raw = context.raw_inputs.get("market_sessions")
    if raw is None:
        raise ValueError("缺少 market_sessions 冻结输入。")
    ingested_at = context.clock.started_at.astimezone(UTC)
    rows: list[dict[str, object]] = []
    for payload in raw.payloads:
        document = json.loads(payload)
        if not isinstance(document, Mapping) or document.get("schema_version") != 1:
            raise ValueError("交易日历交付版本无效。")
        source_rows = document.get("rows")
        if not isinstance(source_rows, list):
            raise ValueError("交易日历 rows 必须是数组。")
        rows.extend(_parse_row(item, ingested_at) for item in source_rows)
    partition = (
        dict(context.scope.partitions[0].dimensions).get("session_date")
        if len(context.scope.partitions) == 1
        else None
    )
    if partition is not None:
        rows = [
            row
            for row in rows
            if isinstance(row["session_date"], date)
            and row["session_date"].isoformat() == partition
        ]
    _validate_sessions(rows)
    rows.sort(key=lambda row: (row["market"], row["session_date"], row["known_at"]))
    return MaterializationOutput(
        batches=(
            pa.RecordBatch.from_pylist(rows, schema=_ARROW_SCHEMA),
        ),
        coverage=context.scope,
        lineage=context.lineage,
        metrics={"source_row_count": len(rows), "canonical_row_count": len(rows)},
    )


def _parse_row(value: object, ingested_at: datetime) -> dict[str, object]:
    if not isinstance(value, Mapping) or tuple(value) != _RAW_FIELDS:
        raise ValueError("交易日历行字段与冻结 schema 不一致。")
    if not all(isinstance(value[field], str) for field in _RAW_FIELDS):
        raise TypeError("交易日历字段必须使用字符串编码。")
    session_type = value["session_type"]
    if session_type not in {"open", "closed", "half_day"}:
        raise ValueError("session_type 无效。")
    row: dict[str, object] = {
        "market": value["market"],
        "session_date": date.fromisoformat(value["session_date"]),
        "session_type": session_type,
        "opens_at": _optional_time(value["opens_at"]),
        "closes_at": _optional_time(value["closes_at"]),
        "settlement_date": date.fromisoformat(value["settlement_date"]),
        "rule_code": value["rule_code"],
        "rule_value": value["rule_value"],
        "rule_effective_from": date.fromisoformat(value["rule_effective_from"]),
        "rule_effective_to": (
            date.fromisoformat(value["rule_effective_to"])
            if value["rule_effective_to"]
            else None
        ),
        "known_at": _time(value["known_at"]),
        "ingested_at": ingested_at,
    }
    known_at = row["known_at"]
    assert isinstance(known_at, datetime)
    if known_at > ingested_at:
        raise ValueError("known_at 不能晚于物化时点。")
    return row


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("时间必须带明确时区。")
    return parsed.astimezone(UTC)


def _optional_time(value: str) -> datetime | None:
    return _time(value) if value else None


def _validate_sessions(rows: list[dict[str, object]]) -> list[int]:
    invalid: list[int] = []
    for index, row in enumerate(rows):
        session_type = row["session_type"]
        opens_at = row["opens_at"]
        closes_at = row["closes_at"]
        rule_from = row["rule_effective_from"]
        rule_to = row["rule_effective_to"]
        valid_session = (
            (session_type == "closed" and opens_at is None and closes_at is None)
            or (
                session_type in {"open", "half_day"}
                and isinstance(opens_at, datetime)
                and isinstance(closes_at, datetime)
                and opens_at < closes_at
            )
        )
        valid_rule = (
            isinstance(rule_from, date)
            and (rule_to is None or isinstance(rule_to, date) and rule_to >= rule_from)
        )
        if not valid_session or not valid_rule:
            invalid.append(index)
    if invalid:
        raise ValueError("交易时段或市场规则有效期无效。")
    return invalid


def _session_evaluator(context: AssetCheckContext) -> AssetCheckEvaluation:
    rows = pa.Table.from_batches(context.batches).to_pylist()
    invalid: list[int] = []
    try:
        invalid = _validate_sessions(rows)
    except ValueError:
        invalid = list(range(min(len(rows), 100)))
    evidence = {"checked_row_count": len(rows), "invalid_count": len(invalid)}
    return AssetCheckEvaluation(
        metrics=evidence,
        violations=(
            (
                AssetCheckViolation(
                    "invalid_session",
                    "交易时段或市场规则有效期无效。",
                    {"row_indexes": invalid[:100]},
                    {"invalid_count": len(invalid)},
                    {"invalid_count": 0},
                ),
            )
            if invalid
            else ()
        ),
        evidence=evidence,
    )


def build_cn_a_trade_calendar_transform_registry() -> TransformRegistry:
    registry = TransformRegistry()
    registry.register(
        RegisteredTransform(_TRANSFORM_REF, 1, _CODE_HASH, _transform)
    )
    registry.seal()
    return registry


def build_cn_a_trade_calendar_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    for ref, evaluator in (
        ("row_count", row_count_evaluator),
        ("not_null", not_null_evaluator),
        ("unique_key", unique_key_evaluator),
        ("session_semantics", _session_evaluator),
    ):
        registry.register(
            RegisteredAssetCheckEvaluator(AssetCheckEvaluatorRef(ref), evaluator)
        )
    registry.seal()
    return registry


def trade_calendar_arrow_schema() -> pa.Schema:
    return _ARROW_SCHEMA


def trade_calendar_source_schema_hash() -> ContentHash:
    return _RAW_SCHEMA_HASH


def resolve_market_session(
    batches: tuple[pa.RecordBatch, ...],
    *,
    market: str,
    session_date: date,
    decision_time: datetime,
) -> Mapping[str, object]:
    visible: list[dict[str, object]] = [
        row
        for row in pa.Table.from_batches(batches).to_pylist()
        if row["market"] == market
        and row["session_date"] == session_date
        and row["known_at"] <= decision_time
        and row["ingested_at"] <= decision_time
    ]
    if not visible:
        raise LookupError("请求时点不存在可见市场日历修订。")
    visible.sort(key=lambda row: (row["known_at"], row["ingested_at"]), reverse=True)
    return dict(visible[0])
