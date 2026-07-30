"""G6 扩展资产的统一契约骨架与各资产专用语义。

统一骨架只消除 Definition/Policy 的机械重复；每个资产仍拥有独立永久身份、
契约、物化、质量规则、输入 DAG 和 point-in-time 语义。
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from types import MappingProxyType
from urllib.parse import urlparse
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
    AssetCheckEvaluatorRegistry,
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

_DEFINED_AT = datetime(2026, 7, 30, tzinfo=UTC)
_HASH = re.compile(r"sha256:[0-9a-f]{64}")
_HTTPS_DOCUMENT_HOSTS = frozenset({"www.sse.com.cn", "www.szse.cn", "www.cninfo.com.cn"})


@dataclass(frozen=True, slots=True)
class FieldSpec:
    name: str
    type: str
    description: str
    nullable: bool = False


@dataclass(frozen=True, slots=True)
class RawStreamSpec:
    stream_key: str
    capability: str
    fields: tuple[str, ...]
    required: bool = True
    allow_empty: bool = False

    @property
    def schema_hash(self) -> ContentHash:
        return stable_hash(
            {
                "format": "controlled_json_rows_v1",
                "stream_key": self.stream_key,
                "fields": self.fields,
            }
        )


@dataclass(frozen=True, slots=True)
class ExtendedAssetSpec:
    key: str
    name: str
    description: str
    kind: AssetKind
    fields: tuple[FieldSpec, ...]
    primary_key: tuple[str, ...]
    entity_keys: tuple[str, ...]
    effective_field: str
    partition_field: str
    streams: tuple[RawStreamSpec, ...]
    upstreams: tuple[tuple[str, str], ...] = ()
    purposes: tuple[str, ...] = (
        "research",
        "backtest",
        "risk",
        "performance",
        "trading",
    )

    @property
    def asset_key(self) -> AssetKey:
        return AssetKey(self.key)

    def id(self, kind: str) -> str:
        return str(uuid5(NAMESPACE_URL, f"wealth-quant:{kind}:{self.key}:v1"))


def _f(name: str, type_: str, description: str, nullable: bool = False) -> FieldSpec:
    return FieldSpec(name, type_, description, nullable)


def _raw(stream: str, capability: str, *fields: str, allow_empty: bool = False) -> RawStreamSpec:
    return RawStreamSpec(stream, capability, tuple(fields), True, allow_empty)


_KNOWN = _f("known_at", "timestamp", "该事实可知的 UTC 时点。")
_INGESTED = _f("ingested_at", "timestamp", "该事实进入平台的 UTC 时点。")

SPECS: tuple[ExtendedAssetSpec, ...] = (
    ExtendedAssetSpec(
        "cn_a_trading_status",
        "中国 A 股交易状态",
        "逐证券逐交易日提供可交易、停牌、复牌和终止状态。",
        AssetKind.EVENT,
        (
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("session_date", "date", "市场交易日期。"),
            _f("status", "string", "tradable、suspended、resumed 或 terminated。"),
            _f("reason", "string", "状态原因，可为空。", True),
            _KNOWN,
            _INGESTED,
        ),
        ("instrument_id", "session_date", "known_at"),
        ("instrument_id",),
        "session_date",
        "session_date",
        (
            _raw(
                "trading_status",
                "instrument_trading_status",
                "instrument_id",
                "session_date",
                "status",
                "reason",
                "known_at",
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "cn_a_adjustment_factors",
        "中国 A 股复权因子",
        "提供 raw、前复权和后复权的可审计点时因子。",
        AssetKind.TIMESERIES,
        (
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("effective_date", "date", "因子生效日期。"),
            _f("raw_factor", "float64", "原始价格因子。"),
            _f("qfq_factor", "float64", "前复权因子。"),
            _f("hfq_factor", "float64", "后复权因子。"),
            _KNOWN,
            _INGESTED,
        ),
        ("instrument_id", "effective_date", "known_at"),
        ("instrument_id",),
        "effective_date",
        "effective_date",
        (
            _raw(
                "adjustment_factors",
                "price_adjustment_factor",
                "instrument_id",
                "effective_date",
                "raw_factor",
                "qfq_factor",
                "hfq_factor",
                "known_at",
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "cn_a_corporate_actions",
        "中国 A 股公司行动",
        "记录分红、拆并股、配股等稀疏事件与账户权益输入。",
        AssetKind.EVENT,
        (
            _f("action_id", "string", "稳定公司行动 UUID。"),
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("event_type", "string", "dividend、split、rights 或 merger。"),
            _f("ex_date", "date", "除权除息日。"),
            _f("record_date", "date", "股权登记日。"),
            _f("pay_date", "date", "支付日。", True),
            _f("cash_amount", "float64", "每股现金额。"),
            _f("ratio", "float64", "股份或配售比例。"),
            _KNOWN,
            _INGESTED,
        ),
        ("action_id", "known_at"),
        ("instrument_id",),
        "ex_date",
        "ex_date",
        (
            _raw(
                "corporate_actions",
                "corporate_action_event",
                "action_id",
                "instrument_id",
                "event_type",
                "ex_date",
                "record_date",
                "pay_date",
                "cash_amount",
                "ratio",
                "known_at",
                allow_empty=True,
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "cn_a_financial_facts",
        "中国 A 股财务事实",
        "合并利润表、资产负债表和现金流量表的规范财务事实。",
        AssetKind.TIMESERIES,
        (
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("period_end", "date", "报告期末。"),
            _f("statement_type", "string", "income、balance_sheet 或 cash_flow。"),
            _f("line_item", "string", "规范财务科目。"),
            _f("value", "float64", "财务数值。"),
            _f("currency", "string", "ISO 4217 币种。"),
            _f("published_at", "timestamp", "报表正式发布时间。"),
            _KNOWN,
            _INGESTED,
        ),
        ("instrument_id", "period_end", "statement_type", "line_item", "known_at"),
        ("instrument_id",),
        "period_end",
        "period_end",
        tuple(
            _raw(
                stream,
                f"financial_statement_{stream}",
                "instrument_id",
                "period_end",
                "statement_type",
                "line_item",
                "value",
                "currency",
                "published_at",
                "known_at",
            )
            for stream in (
                "income_statement",
                "balance_sheet",
                "cash_flow_statement",
            )
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "fx_rates",
        "外汇汇率",
        "按明确 base/quote 方向提供 UTC 时点汇率。",
        AssetKind.TIMESERIES,
        (
            _f("currency_pair", "string", "BASE/QUOTE 货币对。"),
            _f("base_currency", "string", "基础币种。"),
            _f("quote_currency", "string", "报价币种。"),
            _f("rate", "float64", "一单位基础币种的报价币种数量。"),
            _f("rate_at", "timestamp", "汇率有效 UTC 时点。"),
            _KNOWN,
            _INGESTED,
        ),
        ("currency_pair", "rate_at", "known_at"),
        ("currency_pair",),
        "rate_at",
        "rate_at",
        (
            _raw(
                "fx_rates",
                "fx_rate",
                "currency_pair",
                "base_currency",
                "quote_currency",
                "rate",
                "rate_at",
                "known_at",
            ),
        ),
    ),
    ExtendedAssetSpec(
        "interest_rates",
        "估值利率曲线",
        "按币种、期限和 day-count 口径提供 UTC 时点估值利率。",
        AssetKind.TIMESERIES,
        (
            _f("curve_code", "string", "稳定利率曲线代码。"),
            _f("currency", "string", "曲线币种。"),
            _f("tenor", "string", "期限，如 ON、1M 或 10Y。"),
            _f("rate", "float64", "十进制年化利率，可为负。"),
            _f("rate_at", "timestamp", "利率有效 UTC 时点。"),
            _f("day_count", "string", "ACT/365、ACT/360 或 30/360。"),
            _KNOWN,
            _INGESTED,
        ),
        ("curve_code", "tenor", "rate_at", "known_at"),
        ("curve_code",),
        "rate_at",
        "rate_at",
        (
            _raw(
                "interest_rates",
                "interest_rate_curve",
                "curve_code",
                "currency",
                "tenor",
                "rate",
                "rate_at",
                "day_count",
                "known_at",
            ),
        ),
    ),
    ExtendedAssetSpec(
        "gics_classifications",
        "GICS 历史分类",
        "由授权文件整批导入的证券历史分类。",
        AssetKind.REFERENCE,
        (
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("gics_code", "string", "GICS 分类代码。"),
            _f(
                "classification_level",
                "string",
                "sector、industry_group、industry 或 sub_industry。",
            ),
            _f("classification_name", "string", "分类名称。"),
            _f("valid_from", "date", "分类有效期起点。"),
            _f("valid_to", "date", "分类有效期终点。", True),
            _f("file_hash", "string", "授权原文件 SHA-256。"),
            _f("license_ref", "string", "许可登记引用。"),
            _KNOWN,
            _INGESTED,
        ),
        ("instrument_id", "classification_level", "valid_from", "known_at"),
        ("instrument_id",),
        "valid_from",
        "valid_from",
        (
            _raw(
                "gics_classifications",
                "licensed_gics_classification",
                "instrument_id",
                "gics_code",
                "classification_level",
                "classification_name",
                "valid_from",
                "valid_to",
                "file_hash",
                "license_ref",
                "known_at",
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "etf_holdings",
        "ETF 持仓快照",
        "按披露日整批记录 ETF 成分、权重、数量和市值。",
        AssetKind.TIMESERIES,
        (
            _f("etf_instrument_id", "string", "ETF 永久证券 UUID。"),
            _f("component_instrument_id", "string", "成分永久证券 UUID。"),
            _f("disclosure_date", "date", "持仓披露日期。"),
            _f("weight", "float64", "组合权重。"),
            _f("quantity", "float64", "披露数量。"),
            _f("market_value", "float64", "披露市值。"),
            _f("currency", "string", "市值币种。"),
            _KNOWN,
            _INGESTED,
        ),
        ("etf_instrument_id", "component_instrument_id", "disclosure_date", "known_at"),
        ("etf_instrument_id", "component_instrument_id"),
        "disclosure_date",
        "disclosure_date",
        (
            _raw(
                "etf_holdings",
                "etf_holding_snapshot",
                "etf_instrument_id",
                "component_instrument_id",
                "disclosure_date",
                "weight",
                "quantity",
                "market_value",
                "currency",
                "known_at",
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
    ),
    ExtendedAssetSpec(
        "market_documents",
        "市场公告、新闻与事件文档",
        "归档白名单 HTTPS 原文并提供最小权限正文与可重建检索投影。",
        AssetKind.DOCUMENT,
        (
            _f("document_id", "string", "内容稳定文档 UUID。"),
            _f("instrument_id", "string", "关联永久证券 UUID。", True),
            _f("event_type", "string", "announcement、news 或 filing。"),
            _f("title", "string", "文档标题。"),
            _f("source_url", "string", "白名单 HTTPS 原文地址。"),
            _f("archive_hash", "string", "零信任归档原文 SHA-256。"),
            _f("body_access", "string", "restricted 或 internal。"),
            _f("occurred_at", "timestamp", "事件发生时点。"),
            _f("published_at", "timestamp", "来源发布时间。"),
            _KNOWN,
            _INGESTED,
        ),
        ("document_id", "known_at"),
        ("document_id",),
        "occurred_at",
        "occurred_at",
        (
            _raw(
                "documents",
                "document_event_archive",
                "document_id",
                "instrument_id",
                "event_type",
                "title",
                "source_url",
                "archive_hash",
                "body_access",
                "occurred_at",
                "published_at",
                "known_at",
            ),
        ),
        (("instrument_identities", "cn_a_instruments"),),
        ("research", "risk", "trading"),
    ),
    ExtendedAssetSpec(
        "derived_market_features",
        "派生行情、因子与特征",
        "仅从冻结的上游 Snapshot 生成复权行情、因子、特征和模型输入。",
        AssetKind.DERIVED,
        (
            _f("instrument_id", "string", "永久证券 UUID。"),
            _f("feature_date", "date", "特征有效日期。"),
            _f("feature_name", "string", "特征名称。"),
            _f("value", "float64", "特征值。"),
            _f("upstream_snapshot_hash", "string", "冻结上游 Snapshot manifest hash。"),
            _f("calculation_hash", "string", "冻结计算代码 hash。"),
            _f("parameters_hash", "string", "冻结参数 hash。"),
            _KNOWN,
            _INGESTED,
        ),
        ("instrument_id", "feature_date", "feature_name", "known_at"),
        ("instrument_id",),
        "feature_date",
        "feature_date",
        (),
        (
            ("daily_bars", "cn_a_daily_bars"),
            ("adjustment_factors", "cn_a_adjustment_factors"),
            ("financial_facts", "cn_a_financial_facts"),
            ("trading_status", "cn_a_trading_status"),
        ),
        ("research", "backtest", "risk"),
    ),
)

SPECS_BY_KEY = MappingProxyType({spec.key: spec for spec in SPECS})
G6_EXTENDED_ASSET_KEYS = tuple(spec.asset_key for spec in SPECS)


def _arrow_type(type_: str) -> pa.DataType:
    return {
        "string": pa.string(),
        "date": pa.date32(),
        "timestamp": pa.timestamp("us", tz="UTC"),
        "float64": pa.float64(),
    }[type_]


def asset_arrow_schema(asset_key: str) -> pa.Schema:
    spec = SPECS_BY_KEY[asset_key]
    return pa.schema(
        tuple(
            pa.field(field.name, _arrow_type(field.type), nullable=field.nullable)
            for field in spec.fields
        )
    )


def _schema_fields(spec: ExtendedAssetSpec) -> list[dict[str, object]]:
    return [
        {
            "name": field.name,
            "type": field.type,
            "unit": None,
            "nullable": field.nullable,
            "description": field.description,
        }
        for field in spec.fields
    ]


def build_extended_asset_definition(asset_key: str) -> AssetDefinition:
    spec = SPECS_BY_KEY[asset_key]
    asset = DataAsset(
        id=spec.id("data-asset"),
        asset_key=spec.asset_key,
        name=spec.name,
        description=spec.description,
        domain="market_data",
        owner="team:quant-data",
        asset_kind=spec.kind,
        classification=DataClassification.INTERNAL,
        visibility=AssetVisibility.ORGANIZATION,
        status=AssetStatus.ACTIVE,
        created_at=_DEFINED_AT,
    )
    policy_id = spec.id("quality-policy")
    contract = DataContract(
        id=spec.id("data-contract"),
        data_asset_id=asset.id,
        version=ContractVersion(1),
        status=DefinitionStatus.DRAFT,
        schema_definition={"fields": _schema_fields(spec)},
        primary_key=spec.primary_key,
        entity_keys=spec.entity_keys,
        grain={"description": spec.description, "dimensions": list(spec.primary_key)},
        partition_spec={"fields": [spec.partition_field], "transform": "day"},
        sort_spec={"fields": list(spec.primary_key)},
        effective_time_field=spec.effective_field,
        known_time_field="known_at",
        ingested_time_field="ingested_at",
        timezone="UTC",
        frequency="event" if spec.kind in {AssetKind.EVENT, AssetKind.DOCUMENT} else "daily",
        currency_semantics={"explicit_currency_fields": True},
        normalization_semantics=_normalization_semantics(spec),
        contract_constraints={"semantic_validator": f"{spec.key}_v1"},
        freshness_policy={"maximum_lag_seconds": 86_400},
        retention_policy={"canonical": "indefinite", "raw": "indefinite"},
        storage_policy={
            "format": "parquet",
            "compression": "zstd",
            "partition_by": [spec.partition_field],
            "atomic_partition_commit": True,
        },
        preview_policy={
            "max_rows": 1000,
            "max_range_days": 740,
            "default_fields": [field.name for field in spec.fields[:6]],
        },
        access_policy={
            "purposes": list(spec.purposes),
            "production_requires_fitness_evaluation": True,
        },
        default_quality_policy_version_id=policy_id,
        compatibility=None,
        created_by="system:data-platform-catalog",
        published_at=None,
        created_at=_DEFINED_AT,
    )
    assert contract.schema_hash is not None
    checks = _checks(spec)
    inputs = tuple(
        MaterializationInput(
            input_name=stream.stream_key,
            sequence=index,
            input_kind=MaterializationInputKind.SOURCE_STREAM,
            stream_capability_code=CapabilityCode(stream.capability),
            upstream_asset_key=None,
            required=True,
            join_role=(
                MaterializationJoinRole.PRIMARY
                if index == 1
                else MaterializationJoinRole.ENRICHMENT
            ),
            request_mapping={
                "delivery_ref": "run.parameters.delivery_ref",
                "content_sha256": "run.parameters.content_sha256",
                "published_at": "run.parameters.published_at",
            },
            selection_policy={"mode": "authoritative_delivery"},
            required_schema_hash=stream.schema_hash,
            allow_empty=stream.allow_empty,
            completeness_rule={
                "mode": "explicit_zero_event_partition"
                if stream.allow_empty
                else "complete_partition"
            },
        )
        for index, stream in enumerate(spec.streams, start=1)
    ) + tuple(
        MaterializationInput(
            input_name=input_name,
            sequence=len(spec.streams) + index,
            input_kind=MaterializationInputKind.ASSET_SNAPSHOT,
            stream_capability_code=None,
            upstream_asset_key=AssetKey(upstream),
            required=True,
            join_role=(
                MaterializationJoinRole.PRIMARY
                if not spec.streams and index == 1
                else MaterializationJoinRole.LOOKUP
            ),
            request_mapping={},
            selection_policy={
                "mode": "immutable_input",
                "manifest_hash_required": True,
            },
            required_schema_hash=_upstream_schema_hash(upstream),
            allow_empty=False,
            completeness_rule={"mode": "point_in_time"},
        )
        for index, (input_name, upstream) in enumerate(spec.upstreams, start=1)
    )
    materialization = MaterializationDefinition(
        id=spec.id("materialization"),
        data_contract_id=contract.id,
        code=DefinitionCode(f"{spec.key}_v1"),
        version=1,
        status=DefinitionStatus.DRAFT,
        materialization_kind=(
            MaterializationKind.TRANSFORMATION if not spec.streams else MaterializationKind.IMPORT
        ),
        transform_ref=TransformRegistryKey(f"{spec.key}_transform_v1"),
        transform_version=1,
        code_hash=stable_hash(
            {
                "asset": spec.key,
                "semantic_validator": 1,
                "source_streams": [stream.stream_key for stream in spec.streams],
                "upstream_snapshots": list(spec.upstreams),
            }
        ),
        parameter_schema={
            "type": "object",
            "properties": (
                {
                    "feature_name": {"type": "string"},
                    "parameters_hash": {
                        "type": "string",
                        "pattern": "^sha256:[0-9a-f]{64}$",
                    },
                }
                if spec.key == "derived_market_features"
                else {}
            ),
            "additionalProperties": False,
        },
        default_parameters=(
            {
                "feature_name": "adjusted_close",
                "parameters_hash": str(stable_hash({"mode": "qfq"})),
            }
            if spec.key == "derived_market_features"
            else {}
        ),
        output_schema_hash=contract.schema_hash,
        resource_policy=MaterializationResourcePolicy(512, 300, 10_000_000, 1_073_741_824),
        partition_planner_ref=PartitionPlannerRegistryKey("effective_date_daily_range_planner"),
        asset_check_codes=tuple(check.code for check in checks),
        deterministic=True,
        inputs=inputs,
        created_by="system:data-platform-catalog",
        created_at=_DEFINED_AT,
        activated_at=None,
    )
    return AssetDefinition(asset, contract, (materialization,), checks)


def _upstream_schema_hash(asset_key: str) -> ContentHash:
    if asset_key == "cn_a_instruments":
        from app.application.data.asset_definitions.cn_a_instruments import (
            build_cn_a_instruments_definition,
        )

        value = build_cn_a_instruments_definition().contract.schema_hash
    elif asset_key == "cn_a_daily_bars":
        from app.application.data.asset_definitions.cn_a_daily_bars import (
            build_cn_a_daily_bars_definition,
        )

        value = build_cn_a_daily_bars_definition().contract.schema_hash
    else:
        value = build_extended_asset_definition(asset_key).contract.schema_hash
    assert value is not None
    return value


def _normalization_semantics(spec: ExtendedAssetSpec) -> dict[str, object]:
    common: dict[str, object] = {
        "point_in_time": "known_at_and_ingested_at",
        "source_fields_exposed": False,
    }
    special: dict[str, dict[str, object]] = {
        "cn_a_trading_status": {
            "production_gate": "status_must_equal_tradable",
            "daily_baseline": "every_instrument_session",
        },
        "cn_a_adjustment_factors": {
            "price_modes": ["raw", "qfq", "hfq"],
            "factor_domain": "strictly_positive",
        },
        "cn_a_corporate_actions": {
            "zero_event_coverage": "explicit_partition",
            "entitlement_inputs": ["record_date", "pay_date", "cash_amount", "ratio"],
        },
        "cn_a_financial_facts": {
            "required_statements": ["income", "balance_sheet", "cash_flow"],
            "future_data_guard": "published_at_lte_decision_time",
        },
        "fx_rates": {
            "quote_direction": "one_base_equals_rate_quote",
            "timestamp_timezone": "UTC",
        },
        "interest_rates": {
            "rate_unit": "decimal_annualized",
            "timestamp_timezone": "UTC",
            "day_count_required": True,
        },
        "gics_classifications": {
            "licensed_file": True,
            "batch_commit": "atomic",
        },
        "etf_holdings": {
            "batch_commit": "atomic_by_etf_disclosure_date",
            "weight_domain": "zero_to_one",
        },
        "market_documents": {
            "transport": "whitelist_https",
            "original_archive": "content_addressed",
            "parser": "sandboxed_no_network",
            "search_projection": "rebuildable",
        },
        "derived_market_features": {
            "source_connector_access": "forbidden",
            "inputs": "published_frozen_snapshots_only",
            "future_data_guard": "point_in_time_join",
        },
    }
    common.update(special[spec.key])
    return common


def _checks(spec: ExtendedAssetSpec) -> tuple[AssetCheckDefinition, ...]:
    definitions = (
        (
            "non_empty",
            "row_count",
            QualityDimension.COMPLETENESS,
            {"min_rows": (0 if any(stream.allow_empty for stream in spec.streams) else 1)},
        ),
        (
            "required",
            "not_null",
            QualityDimension.COMPLETENESS,
            {"fields": [field.name for field in spec.fields if not field.nullable]},
        ),
        (
            "unique",
            "unique_key",
            QualityDimension.UNIQUENESS,
            {"fields": list(spec.primary_key)},
        ),
    )
    return tuple(
        AssetCheckDefinition(
            id=str(uuid5(NAMESPACE_URL, f"wealth-quant:{spec.key}:check:{suffix}:v1")),
            code=AssetCheckCode(f"{spec.key}_{suffix}"),
            version=1,
            status=DefinitionStatus.DRAFT,
            target_kind=AssetCheckTargetKind.ASSET,
            target_ref={"data_asset_id": spec.id("data-asset")},
            quality_dimension=dimension,
            evaluator_ref=AssetCheckEvaluatorRef(evaluator),
            parameters=parameters,
            default_severity=QualitySeverity.CRITICAL,
            execution_phase=AssetCheckExecutionPhase.POST_TRANSFORM,
            evidence_schema={"type": "object", "additionalProperties": True},
            created_by="system:data-platform-catalog",
            created_at=_DEFINED_AT,
            activated_at=None,
        )
        for suffix, evaluator, dimension, parameters in definitions
    )


def build_extended_quality_policy(asset_key: str) -> QualityPolicyVersion:
    spec = SPECS_BY_KEY[asset_key]
    checks = _checks(spec)
    dimensions = tuple(
        sorted({check.quality_dimension for check in checks}, key=lambda item: item.value)
    )
    return QualityPolicyVersion(
        spec.id("quality-policy"),
        spec.id("data-contract"),
        1,
        DefinitionStatus.DRAFT,
        tuple(
            QualityPolicyCheckSpec(index, check.id, check.code, 1, True)
            for index, check in enumerate(checks, start=1)
        ),
        QualityGate(0, 0, 0, 0, dimensions, True),
        QualityGate(0, 0, 0, 0, dimensions, True),
        QualityWaiverPolicy(False, (), (), 0, False, False),
        "system:data-platform-catalog",
        _DEFINED_AT,
        None,
    )


def build_extended_source_selection_policy(
    asset_key: str,
    *,
    source_bindings: Mapping[str, tuple[str, str]],
) -> SourceSelectionPolicy:
    spec = SPECS_BY_KEY[asset_key]
    if not spec.streams:
        raise ValueError("派生资产禁止建立 SourceSelectionPolicy。")
    entries: list[SourceSelectionPolicyEntry] = []
    for priority, stream in enumerate(spec.streams, start=1):
        source_id, source_stream_id = source_bindings[stream.stream_key]
        UUID(source_id)
        UUID(source_stream_id)
        entries.append(
            SourceSelectionPolicyEntry(
                priority,
                (SourceSelectionRole.PRIMARY if priority == 1 else SourceSelectionRole.CROSS_CHECK),
                spec.id("materialization"),
                source_id,
                source_stream_id,
                SourceCoverageFilter({}),
                True,
            )
        )
    return SourceSelectionPolicy(
        spec.id("source-policy"),
        spec.id("data-asset"),
        spec.id("data-contract"),
        1,
        DefinitionStatus.DRAFT,
        SelectionGranularity.RUN,
        FallbackPolicy(False, 0, False, False),
        MixedSourcePolicy(MixedSourceMode.SINGLE_SOURCE, True, False),
        {"semantic_errors": 0},
        {"max_rows_per_run": 10_000_000, "hard_limit": True},
        {"source_override": "forbidden"},
        tuple(entries),
        "system:data-platform-catalog",
        _DEFINED_AT,
        None,
    )


def _parse(value: str, type_: str) -> object:
    if type_ == "string":
        return value
    if type_ == "date":
        return date.fromisoformat(value) if value else None
    if type_ == "timestamp":
        if not value:
            return None
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("时间字段必须带明确时区。")
        return parsed.astimezone(UTC)
    if type_ == "float64":
        return float(value)
    raise AssertionError(type_)


def _validate_rows(spec: ExtendedAssetSpec, rows: list[dict[str, object]]) -> None:
    for row in rows:
        identity = (
            row.get("instrument_id") or row.get("etf_instrument_id") or row.get("document_id")
        )
        if identity is not None:
            UUID(str(identity))
        known = row["known_at"]
        ingested = row["ingested_at"]
        if (
            not isinstance(known, datetime)
            or not isinstance(ingested, datetime)
            or known > ingested
        ):
            raise ValueError("known_at 不能晚于 ingested_at。")
        if spec.key == "cn_a_trading_status" and row["status"] not in {
            "tradable",
            "suspended",
            "resumed",
            "terminated",
        }:
            raise ValueError("交易状态无效。")
        if spec.key == "cn_a_adjustment_factors" and any(
            _number(row, name) <= 0 for name in ("raw_factor", "qfq_factor", "hfq_factor")
        ):
            raise ValueError("复权因子必须严格为正。")
        if spec.key == "cn_a_corporate_actions":
            UUID(str(row["action_id"]))
            if _number(row, "cash_amount") < 0 or _number(row, "ratio") < 0:
                raise ValueError("公司行动金额和比例不能为负。")
        if spec.key == "cn_a_financial_facts":
            if row["statement_type"] not in {"income", "balance_sheet", "cash_flow"}:
                raise ValueError("财务报表类型无效。")
            if _timestamp(row, "published_at") > _timestamp(row, "known_at"):
                raise ValueError("财务事实不能早于正式发布时间可知。")
        if spec.key == "fx_rates":
            if (
                row["currency_pair"] != f"{row['base_currency']}/{row['quote_currency']}"
                or _number(row, "rate") <= 0
            ):
                raise ValueError("货币对方向或汇率无效。")
        if spec.key == "interest_rates" and (
            row["day_count"] not in {"ACT/365", "ACT/360", "30/360"}
            or not row["currency"]
            or not row["tenor"]
        ):
            raise ValueError("利率期限、币种或 day-count 口径无效。")
        if spec.key == "gics_classifications":
            if (
                _HASH.fullmatch(str(row["file_hash"])) is None
                or not row["license_ref"]
                or row["valid_to"] is not None
                and _date(row, "valid_to") < _date(row, "valid_from")
            ):
                raise ValueError("GICS 授权文件或有效期无效。")
        if spec.key == "etf_holdings" and (
            not 0 <= _number(row, "weight") <= 1
            or _number(row, "quantity") < 0
            or _number(row, "market_value") < 0
        ):
            raise ValueError("ETF 持仓权重、数量或市值无效。")
        if spec.key == "market_documents":
            parsed_url = urlparse(str(row["source_url"]))
            if (
                parsed_url.scheme != "https"
                or parsed_url.hostname not in _HTTPS_DOCUMENT_HOSTS
                or parsed_url.username is not None
                or parsed_url.password is not None
                or _HASH.fullmatch(str(row["archive_hash"])) is None
                or row["body_access"] not in {"restricted", "internal"}
            ):
                raise ValueError("文档来源、归档 hash 或正文权限无效。")
    if spec.key == "etf_holdings":
        totals: dict[tuple[object, object, object], float] = {}
        for row in rows:
            UUID(str(row["component_instrument_id"]))
            key = (
                row["etf_instrument_id"],
                row["disclosure_date"],
                row["known_at"],
            )
            totals[key] = totals.get(key, 0.0) + _number(row, "weight")
        if any(total > 1.000001 for total in totals.values()):
            raise ValueError("ETF 同批持仓权重合计不能超过 1。")


def _number(row: Mapping[str, object], field: str) -> float:
    value = row[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field} 必须是数值。")
    return float(value)


def _timestamp(row: Mapping[str, object], field: str) -> datetime:
    value = row[field]
    if not isinstance(value, datetime):
        raise TypeError(f"{field} 必须是时间。")
    return value


def _date(row: Mapping[str, object], field: str) -> date:
    value = row[field]
    if not isinstance(value, date):
        raise TypeError(f"{field} 必须是日期。")
    return value


def _source_transform(
    spec: ExtendedAssetSpec,
    context: MaterializationContext,
) -> MaterializationOutput:
    rows: list[dict[str, object]] = []
    field_by_name = {field.name: field for field in spec.fields}
    for stream in spec.streams:
        loaded = context.raw_inputs.get(stream.stream_key)
        if loaded is None:
            raise ValueError(f"缺少 required input：{stream.stream_key}。")
        for payload in loaded.payloads:
            document = json.loads(payload)
            if not isinstance(document, Mapping) or document.get("schema_version") != 1:
                raise ValueError("受控交付版本无效。")
            source_rows = document.get("rows")
            if not isinstance(source_rows, list):
                raise ValueError("受控交付 rows 必须是数组。")
            for source_row in source_rows:
                if not isinstance(source_row, Mapping) or tuple(source_row) != stream.fields:
                    raise ValueError("交付行字段与冻结 Stream schema 不一致。")
                if not all(isinstance(source_row[field], str) for field in stream.fields):
                    raise TypeError("交付字段必须使用字符串编码。")
                row = {
                    name: _parse(source_row[name], field_by_name[name].type)
                    for name in stream.fields
                }
                row["ingested_at"] = context.clock.started_at.astimezone(UTC)
                rows.append(row)
    _validate_rows(spec, rows)
    rows.sort(key=lambda row: tuple(row[name] for name in spec.primary_key))
    return MaterializationOutput(
        (pa.RecordBatch.from_pylist(rows, schema=asset_arrow_schema(spec.key)),),
        context.scope,
        context.lineage,
        {"source_row_count": len(rows), "canonical_row_count": len(rows)},
    )


def _derived_transform(
    spec: ExtendedAssetSpec,
    context: MaterializationContext,
) -> MaterializationOutput:
    if context.raw_inputs:
        raise ValueError("派生特征禁止访问 SourceConnector/RawObject。")
    required = {name for name, _ in spec.upstreams}
    if set(context.upstream_inputs) != required:
        raise ValueError("派生特征必须冻结全部 required upstream Snapshot。")
    daily = pa.Table.from_batches(context.upstream_inputs["daily_bars"].batches).to_pylist()
    factors = pa.Table.from_batches(
        context.upstream_inputs["adjustment_factors"].batches
    ).to_pylist()
    factor_index = {
        (row["instrument_id"], row["effective_date"]): row
        for row in factors
        if row["known_at"] <= context.clock.started_at
        and row["ingested_at"] <= context.clock.started_at
    }
    upstream_hash = str(
        stable_hash(
            {
                name: str(loaded.snapshot.manifest_hash)
                for name, loaded in sorted(context.upstream_inputs.items())
            }
        )
    )
    calculation_hash = str(stable_hash({"asset": spec.key, "algorithm": "adjusted_close_qfq_v1"}))
    parameters_hash = str(context.parameters["parameters_hash"])
    feature_name = str(context.parameters["feature_name"])
    rows: list[dict[str, object]] = []
    for bar in daily:
        effective = bar["trade_date"]
        known_at = bar["known_at"]
        if known_at > context.clock.started_at or bar["ingested_at"] > context.clock.started_at:
            continue
        factor = factor_index.get((bar["instrument_id"], effective))
        if factor is None:
            continue
        rows.append(
            {
                "instrument_id": bar["instrument_id"],
                "feature_date": effective,
                "feature_name": feature_name,
                "value": float(bar["close"]) * float(factor["qfq_factor"]),
                "upstream_snapshot_hash": upstream_hash,
                "calculation_hash": calculation_hash,
                "parameters_hash": parameters_hash,
                "known_at": max(known_at, factor["known_at"]),
                "ingested_at": context.clock.started_at.astimezone(UTC),
            }
        )
    _validate_rows(spec, rows)
    return MaterializationOutput(
        (pa.RecordBatch.from_pylist(rows, schema=asset_arrow_schema(spec.key)),),
        context.scope,
        context.lineage,
        {"canonical_row_count": len(rows), "upstream_snapshot_count": len(required)},
    )


def build_extended_transform_registry() -> TransformRegistry:
    registry = TransformRegistry()
    for spec in SPECS:
        definition = build_extended_asset_definition(spec.key).materializations[0]
        registry.register(
            RegisteredTransform(
                definition.transform_ref,
                definition.transform_version,
                definition.code_hash,
                lambda context, selected=spec: (
                    _source_transform(selected, context)
                    if selected.streams
                    else _derived_transform(selected, context)
                ),
            )
        )
    registry.seal()
    return registry


def build_extended_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    for ref, evaluator in (
        ("row_count", row_count_evaluator),
        ("not_null", not_null_evaluator),
        ("unique_key", unique_key_evaluator),
    ):
        registry.register(RegisteredAssetCheckEvaluator(AssetCheckEvaluatorRef(ref), evaluator))
    registry.seal()
    return registry


def register_extended_asset_definitions(registry: DefinitionRegistry) -> None:
    for spec in SPECS:
        registry.register(spec.asset_key, _definition_provider(spec))


def _definition_provider(spec: ExtendedAssetSpec) -> Callable[[], AssetDefinition]:
    def provide() -> AssetDefinition:
        return build_extended_asset_definition(spec.key)

    return provide


def resolve_point_in_time(
    asset_key: str,
    batches: tuple[pa.RecordBatch, ...],
    *,
    identity: Mapping[str, object],
    decision_time: datetime,
) -> Mapping[str, object]:
    if asset_key not in SPECS_BY_KEY:
        raise KeyError(asset_key)
    visible = [
        row
        for row in pa.Table.from_batches(batches).to_pylist()
        if all(row[key] == value for key, value in identity.items())
        and row["known_at"] <= decision_time
        and row["ingested_at"] <= decision_time
        and ("published_at" not in row or row["published_at"] <= decision_time)
    ]
    if not visible:
        raise LookupError("请求时点不存在可见资产事实。")
    visible.sort(key=lambda row: (row["known_at"], row["ingested_at"]), reverse=True)
    return dict(visible[0])


def is_production_tradable(
    batches: tuple[pa.RecordBatch, ...],
    *,
    instrument_id: str,
    session_date: date,
    decision_time: datetime,
) -> bool:
    row = resolve_point_in_time(
        "cn_a_trading_status",
        batches,
        identity={"instrument_id": instrument_id, "session_date": session_date},
        decision_time=decision_time,
    )
    return row["status"] == "tradable"


def resolve_adjustment_factor(
    batches: tuple[pa.RecordBatch, ...],
    *,
    instrument_id: str,
    effective_date: date,
    mode: str,
    decision_time: datetime,
) -> float:
    if mode not in {"raw", "qfq", "hfq"}:
        raise ValueError("复权模式必须是 raw、qfq 或 hfq。")
    row = resolve_point_in_time(
        "cn_a_adjustment_factors",
        batches,
        identity={"instrument_id": instrument_id, "effective_date": effective_date},
        decision_time=decision_time,
    )
    return _number(row, f"{mode}_factor")
