from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY
from app.datahub.catalog.stock_research import (
    STOCK_RESEARCH_DATA_ITEM_SPECS,
    STOCK_RESEARCH_PROVIDER_API_SPECS,
    DataItemSpec,
)
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    AshareDatasetJobResult,
    run_ashare_dataset_job,
)
from app.datahub.jobs.daily_bars import (
    DailyBarDataJobRequest,
    DailyBarDataJobResult,
    DailyBarFetcher,
    run_daily_bar_data_job,
)
from app.datahub.jobs.trading_statuses import (
    TRADING_STATUS_DATASET_CODE,
    TradingStatusDataJobError,
    TradingStatusDataJobRequest,
    TradingStatusDataJobResult,
    TradingStatusFetcher,
    run_trading_status_data_job,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import (
    build_provider_client,
    initialize_dynamic_provider_config,
    run_provider_health_check,
)
from app.db.session import get_db
from app.models import (
    DataItemRecord,
    DataJob,
    DataLineageEvent,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    EtfHoldingSnapshot,
    GicsClassificationImport,
    Instrument,
    User,
)
from app.schemas.datahub import (
    AshareBootstrapRunRead,
    AshareBootstrapRunRequest,
    AshareBootstrapStatusRead,
    AshareBootstrapStepRead,
    DataDatasetCatalogItemRead,
    DataDimensionCatalogRead,
    DataDimensionCategoryRead,
    DataDimensionItemRead,
    DataDimensionProviderMappingRead,
    DataDimensionQualitySummaryRead,
    DataDimensionSchemaFieldRead,
    DataDimensionSourceRead,
    DataDimensionSourceSelectionUpdate,
    DataDimensionStatusCountsRead,
    DataItemRecordListRead,
    DataItemRecordRead,
    DataJobRead,
    DataJobRunRequest,
    DataJobSummaryRead,
    DataJobWorkbenchRead,
    DataLineageEventRead,
    DataOverviewDatasetRead,
    DataOverviewRead,
    DataOverviewSummaryRead,
    DataProviderCapabilityRead,
    DataProviderCatalogFieldRead,
    DataProviderCatalogItemRead,
    DataProviderCatalogRead,
    DataProviderConfigUpdate,
    DataProviderHealthRead,
    DataProviderRawApiRead,
    DataProviderWithHealthRead,
    DataQualityIssueRead,
    DataSourceSelectionBulkRead,
    DataSourceSelectionRead,
    EtfHoldingSnapshotImportRequest,
    EtfHoldingSnapshotRead,
    GicsClassificationImportRead,
    GicsClassificationImportRequest,
)
from app.services.etf_holdings import (
    EtfHoldingImportError,
    import_etf_holding_snapshot,
)
from app.services.gics_classifications import (
    GicsClassificationImportError,
    import_gics_classifications,
)

router = APIRouter(prefix="/data", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]
WorkbenchLimit = Annotated[int, Query(ge=1, le=100)]
ATTENTION_DIMENSION_STATUSES = {"blocked", "degraded", "failed", "stale"}


@dataclass(frozen=True)
class TushareRuntimeConfig:
    token_configured: bool
    base_url: str


BOOTSTRAP_STEPS = [
    ("provider_check", "Provider 检查", None),
    ("cn_a_instruments", "A 股证券主数据", "cn_a_instruments"),
    ("cn_a_trade_calendar", "A 股交易日历", "cn_a_trade_calendar"),
    ("cn_a_trading_statuses", "A 股停复牌状态", "cn_a_trading_statuses"),
    ("cn_a_daily_bars", "A 股日 K", "cn_a_daily_bars"),
    ("cn_a_adj_factors", "A 股复权因子", "cn_a_adj_factors"),
    ("cn_a_corporate_actions", "A 股公司行动", "cn_a_corporate_actions"),
    ("cn_a_finance_basic", "A 股基础财务", "cn_a_finance_basic"),
]

STOCK_RESEARCH_API_BY_CODE = {api.code: api for api in STOCK_RESEARCH_PROVIDER_API_SPECS}

STOCK_INVESTMENT_RAW_API_GROUPS = {
    "股票基础",
    "股票行情",
    "公司与财务",
    "资金与交易结构",
    "股东与治理",
    "新闻公告",
    "指数与行业",
    "市场情绪",
    "宏观经济",
    "外汇",
    "债券利率",
    "债券行情",
}


def dataset_catalog_item(item: DataItemSpec) -> DataDatasetCatalogItemRead:
    return DataDatasetCatalogItemRead(
        code=item.code,
        name=item.name,
        market=dataset_market(item),
        category=item.group,
        description=item.description,
        recommended_providers=recommended_providers_for_item(item),
    )


def dataset_market(item: DataItemSpec) -> str | None:
    if item.code.startswith("cn_a_"):
        return "CN_A"
    if item.code.startswith("cn_"):
        return "CN"
    return None


def recommended_providers_for_item(item: DataItemSpec) -> list[str]:
    providers: list[str] = []
    for api_code in item.provider_api_codes:
        api = STOCK_RESEARCH_API_BY_CODE.get(api_code)
        if api is not None and api.provider_code not in providers:
            providers.append(api.provider_code)
    return providers


def stock_investment_raw_apis_for_provider(provider_code: str) -> list[DataProviderRawApiRead]:
    raw_apis: list[DataProviderRawApiRead] = []
    for api in STOCK_RESEARCH_PROVIDER_API_SPECS:
        if api.provider_code != provider_code or api.group not in STOCK_INVESTMENT_RAW_API_GROUPS:
            continue
        raw_apis.append(
            DataProviderRawApiRead(
                provider_api=api.api_name,
                name=api.name,
                category=api.group,
                market=raw_api_market(api.group),
                status="available",
                execution_mode="raw_fetch",
                permission_level=api.permission_level,
                update_frequency=api.update_frequency,
                fields=list(api.fields),
                params=list(api.params),
                notes=api.notes,
            )
        )
    return sorted(raw_apis, key=lambda raw_api: (raw_api.category, raw_api.provider_api))


def raw_api_market(group: str) -> str | None:
    if group in {"股票基础", "股票行情", "公司与财务", "资金与交易结构", "股东与治理", "市场情绪"}:
        return "CN_A"
    if group in {"指数与行业", "新闻公告", "宏观经济"}:
        return "CN"
    if group == "外汇":
        return "FX"
    if group in {"债券利率", "债券行情"}:
        return "CN_BOND"
    return None


DATASET_CATALOG = [
    *[dataset_catalog_item(item) for item in STOCK_RESEARCH_DATA_ITEM_SPECS],
    DataDatasetCatalogItemRead(
        code="global_etf_holding_snapshots",
        name="ETF 正式持仓与申赎篮子",
        market="GLOBAL",
        category="基金与 ETF",
        description=(
            "保存发行人、交易所或监管披露中的 ETF 组合持仓与 PCF 申赎篮子证据；"
            "两种口径严格分离。"
        ),
        recommended_providers=["official_etf_disclosure"],
    ),
]


@dataclass(frozen=True)
class DataDimensionCatalog:
    code: str
    name: str
    description: str
    importance: str
    cadence: str
    update_trigger: str
    update_frequency: str
    dataset_codes: tuple[str, ...]
    schema_fields: tuple[DataDimensionSchemaFieldRead, ...]
    provider_mappings: tuple[DataDimensionProviderMappingRead, ...]
    primary_key: tuple[str, ...]
    time_field: str | None = None
    market: str | None = None
    schema_version: str = "v1"


@dataclass(frozen=True)
class DataDimensionCategoryCatalog:
    code: str
    name: str
    description: str
    item_codes: tuple[str, ...]


@dataclass(frozen=True)
class DatasetFreshness:
    status: str
    reason: str
    sla_hours: int | None
    stale_after_at: datetime | None


@dataclass(frozen=True)
class DataHubAggregationIndexes:
    dataset_by_code: dict[str, DataOverviewDatasetRead]
    jobs_by_dataset: dict[str, list[DataJob]]
    issues_by_dataset: dict[str, list[DataQualityIssue]]
    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]]


DATASET_SLA_HOURS = {
    "cn_a_instruments": 168,
    "cn_a_trade_calendar": 168,
    "cn_a_trading_statuses": 4,
    "cn_a_daily_bars": 36,
    "cn_a_adj_factors": 36,
    "cn_a_corporate_actions": 720,
    "cn_a_finance_basic": 720,
}


def schema_field(
    key: str,
    label: str,
    data_type: str,
    *,
    nullable: bool = False,
    description: str | None = None,
) -> DataDimensionSchemaFieldRead:
    return DataDimensionSchemaFieldRead(
        key=key,
        label=label,
        data_type=data_type,
        nullable=nullable,
        description=description,
    )


def tushare_mapping(
    provider_api: str,
    field_map: dict[str, str],
    *,
    status: str = "available",
) -> DataDimensionProviderMappingRead:
    return DataDimensionProviderMappingRead(
        provider_code="tushare",
        provider_name="TuShare Pro",
        provider_api=provider_api,
        status=status,
        field_map=field_map,
        notes="当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
    )


def akshare_mapping(
    provider_api: str,
    field_map: dict[str, str],
    *,
    status: str = "available",
) -> DataDimensionProviderMappingRead:
    return DataDimensionProviderMappingRead(
        provider_code="akshare",
        provider_name="AKShare",
        provider_api=provider_api,
        status=status,
        field_map=field_map,
        notes="公开数据源，适合作为补充、校验和备用执行来源。",
    )


def gics_mapping() -> DataDimensionProviderMappingRead:
    return DataDimensionProviderMappingRead(
        provider_code="sp_global_gics",
        provider_name="S&P Global GICS",
        provider_api="licensed_file_import",
        status="available",
        field_map={
            "identifier_type": "identifier_type",
            "identifier_value": "identifier_value",
            "gics_code": "code",
            "sector_name": "level_1_name",
            "industry_group_name": "level_2_name",
            "industry_name": "level_3_name",
            "sub_industry_name": "level_4_name",
            "effective_from": "valid_from",
            "effective_to": "valid_to",
        },
        notes=(
            "正式授权文件整批校验后写入；known_at 使用实际交付时间，"
            "不把晚到的历史分类回填到当时未知的投资决策。"
        ),
    )


AKSHARE_DIMENSION_MAPPINGS: dict[str, DataDimensionProviderMappingRead] = {
    "cn_a_instruments": akshare_mapping(
        "stock_info_a_code_name",
        {
            "code": "instrument_code",
            "name": "name",
        },
    ),
    "cn_a_trade_calendar": akshare_mapping(
        "tool_trade_date_hist_sina",
        {
            "trade_date": "trade_date",
        },
    ),
    "cn_a_daily_bars": akshare_mapping(
        "stock_zh_a_hist",
        {
            "股票代码": "instrument_code",
            "日期": "trade_date",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "收盘": "close",
            "成交量": "volume",
            "成交额": "amount",
        },
    ),
    "cn_a_adj_factors": akshare_mapping(
        "stock_zh_a_daily",
        {
            "股票代码": "instrument_code",
            "date": "trade_date",
            "adjust": "adjust_factor",
        },
    ),
    "cn_a_finance_basic": akshare_mapping(
        "stock_financial_analysis_indicator",
        {
            "股票代码": "instrument_code",
            "报告期": "period_end",
            "公告日期": "announce_date",
        },
    ),
    "cn_index_daily_bars": akshare_mapping(
        "index_zh_a_hist",
        {
            "指数代码": "index_code",
            "日期": "trade_date",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "收盘": "close",
            "成交量": "volume",
            "成交额": "amount",
        },
    ),
    "cn_macro_indicators": akshare_mapping(
        (
            "macro_china_pmi/macro_china_cpi/macro_china_ppi/"
            "macro_china_money_supply/macro_china_lpr/macro_china_gdp/"
            "macro_china_shrzgm"
        ),
        {
            "日期": "period",
            "月份": "period",
            "季度": "period",
            "value": "value",
        },
    ),
    "cn_stock_news": akshare_mapping(
        "stock_news_em",
        {
            "关键词": "instrument_code",
            "新闻标题": "title",
            "发布时间": "publish_time",
            "文章来源": "source",
            "新闻内容": "content",
            "新闻链接": "url",
        },
    ),
    "cn_stock_announcements": akshare_mapping(
        "stock_notice_report",
        {
            "代码": "instrument_code",
            "公告日期": "publish_time",
            "公告标题": "title",
            "公告链接": "url",
        },
    ),
    "cn_a_money_flow": akshare_mapping(
        "stock_fund_flow_individual/stock_individual_fund_flow_rank/stock_hsgt_fund_flow_summary_em",
        {
            "股票代码": "instrument_code",
            "日期": "trade_date",
            "主力净流入": "net_mf_amount",
        },
    ),
    "cn_a_dragon_tiger": akshare_mapping(
        "stock_lhb_detail_daily",
        {
            "代码": "instrument_code",
            "日期": "trade_date",
            "名称": "title",
            "净买额": "net_amount",
        },
    ),
    "cn_a_block_trades": akshare_mapping(
        "stock_dzjy_mrmx",
        {
            "证券代码": "instrument_code",
            "交易日期": "trade_date",
            "成交价": "price",
            "成交量": "volume",
        },
    ),
    "cn_market_sentiment": akshare_mapping(
        "stock_news_em",
        {
            "发布时间": "period",
            "新闻标题": "article_count",
            "关键词": "related_instrument_count",
            "文章来源": "source_count",
        },
    ),
}


IDENTITY_FIELD_MAP = {
    "ts_code": "instrument_code",
    "trade_date": "trade_date",
    "ann_date": "announce_date",
    "end_date": "period_end",
}

INSTRUMENT_SCHEMA = (
    schema_field("instrument_code", "标的代码", "string"),
    schema_field("symbol", "交易代码", "string", nullable=True),
    schema_field("name", "名称", "string"),
    schema_field("exchange", "交易所", "string", nullable=True),
    schema_field("asset_type", "资产类型", "string"),
    schema_field("list_date", "上市日期", "date", nullable=True),
    schema_field("delist_date", "退市日期", "date", nullable=True),
    schema_field("status", "状态", "string"),
)

BAR_SCHEMA = (
    schema_field("instrument_code", "标的代码", "string"),
    schema_field("trade_date", "交易日期", "date"),
    schema_field("open", "开盘价", "decimal", nullable=True),
    schema_field("high", "最高价", "decimal", nullable=True),
    schema_field("low", "最低价", "decimal", nullable=True),
    schema_field("close", "收盘价", "decimal", nullable=True),
    schema_field("volume", "成交量", "decimal", nullable=True),
    schema_field("amount", "成交额", "decimal", nullable=True),
)

FX_RATE_SCHEMA = (
    schema_field("provider_code", "数据源代码", "string"),
    schema_field("base_currency", "基础币种", "string"),
    schema_field("quote_currency", "计价币种", "string"),
    schema_field("rate_date", "汇率日期", "date"),
    schema_field("rate", "汇率", "decimal"),
    schema_field("source_reference", "来源说明", "string", nullable=True),
    schema_field("source_hash", "来源哈希", "string"),
    schema_field("known_at", "知识时间", "datetime"),
)

PERIOD_REPORT_SCHEMA = (
    schema_field("instrument_code", "标的代码", "string"),
    schema_field("period_end", "报告期", "date"),
    schema_field("announce_date", "公告日期", "date", nullable=True),
    schema_field("report_type", "报告类型", "string", nullable=True),
    schema_field("value_payload", "指标载荷", "json", nullable=True),
)

EVENT_SCHEMA = (
    schema_field("event_id", "事件 ID", "string"),
    schema_field("instrument_code", "标的代码", "string", nullable=True),
    schema_field("event_date", "事件日期", "date", nullable=True),
    schema_field("event_type", "事件类型", "string"),
    schema_field("title", "标题", "string", nullable=True),
    schema_field("value_payload", "事件载荷", "json", nullable=True),
)

MACRO_SCHEMA = (
    schema_field("indicator_code", "指标代码", "string"),
    schema_field("period", "统计期", "date"),
    schema_field("region", "地区", "string"),
    schema_field("value", "指标值", "decimal", nullable=True),
    schema_field("unit", "单位", "string", nullable=True),
)

TEXT_SCHEMA = (
    schema_field("document_id", "文档 ID", "string"),
    schema_field("publish_time", "发布时间", "datetime", nullable=True),
    schema_field("source", "来源", "string", nullable=True),
    schema_field("title", "标题", "string"),
    schema_field("content", "正文", "text", nullable=True),
    schema_field("related_instruments", "相关标的", "string_list", nullable=True),
)


def field_map_for(fields: tuple[DataDimensionSchemaFieldRead, ...]) -> dict[str, str]:
    result: dict[str, str] = {}
    for field in fields:
        provider_key = next(
            (key for key, value in IDENTITY_FIELD_MAP.items() if value == field.key),
            field.key,
        )
        result[provider_key] = field.key
    return result


def dimension(
    code: str,
    name: str,
    description: str,
    *,
    provider_api: str,
    schema_fields: tuple[DataDimensionSchemaFieldRead, ...],
    primary_key: tuple[str, ...],
    time_field: str | None,
    cadence: str,
    update_trigger: str | None = None,
    update_frequency: str | None = None,
    importance: str = "重要",
    dataset_codes: tuple[str, ...] | None = None,
    market: str | None = "CN_A",
    field_map: dict[str, str] | None = None,
    provider_mappings: tuple[DataDimensionProviderMappingRead, ...] | None = None,
) -> DataDimensionCatalog:
    resolved_dataset_codes = dataset_codes or (code,)
    return DataDimensionCatalog(
        code=code,
        name=name,
        description=description,
        importance=importance,
        cadence=cadence,
        update_trigger=update_trigger or default_update_trigger(cadence),
        update_frequency=update_frequency or cadence,
        dataset_codes=resolved_dataset_codes,
        schema_fields=schema_fields,
        provider_mappings=provider_mappings
        or tuple(
            [
                tushare_mapping(provider_api, field_map or field_map_for(schema_fields)),
                *[
                    AKSHARE_DIMENSION_MAPPINGS[dataset_code]
                    for dataset_code in resolved_dataset_codes
                    if dataset_code in AKSHARE_DIMENSION_MAPPINGS
                ],
            ]
        ),
        primary_key=primary_key,
        time_field=time_field,
        market=market,
    )


def default_update_trigger(cadence: str) -> str:
    if "实时" in cadence or "分钟" in cadence:
        return "实时/准实时拉取"
    if "事件" in cadence:
        return "事件触发"
    return "定时任务"


DATA_DIMENSION_CATALOG = [
    dimension(
        "security_master",
        "证券主数据",
        "统一标的代码、交易所、上市状态和资产类型，是研究、交易、复盘口径的基础。",
        provider_api="stock_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        importance="核心",
        dataset_codes=("cn_a_instruments",),
    ),
    dimension(
        "company_profile",
        "上市公司资料",
        "公司地域、行业、主营和法人等基本资料。",
        provider_api="stock_company",
        schema_fields=INSTRUMENT_SCHEMA
        + (schema_field("profile_payload", "公司资料", "json", nullable=True),),
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
    ),
    dimension(
        "management",
        "公司管理层",
        "董事、监事、高管任职和变动信息。",
        provider_api="stk_managers",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "share_capital",
        "股本结构",
        "总股本、流通股本和股本变动记录。",
        provider_api="daily_basic",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="日频/事件触发",
    ),
    dimension(
        "trading_calendar",
        "交易日历",
        "交易日、休市日、前后交易日和市场开放约束。",
        provider_api="trade_cal",
        schema_fields=(
            schema_field("exchange", "交易所", "string"),
            schema_field("trade_date", "交易日期", "date"),
            schema_field("is_open", "是否开市", "boolean"),
            schema_field("previous_trade_date", "上一交易日", "date", nullable=True),
            schema_field("next_trade_date", "下一交易日", "date", nullable=True),
        ),
        primary_key=("exchange", "trade_date"),
        time_field="trade_date",
        cadence="年度/按需更新",
        importance="核心",
        dataset_codes=("cn_a_trade_calendar",),
    ),
    dimension(
        "st_status",
        "ST 与风险警示",
        "ST、退市风险警示及风险警示板状态。",
        provider_api="namechange",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "suspension",
        "停复牌",
        "逐交易日正常交易、全天/日内停牌与复牌状态；严格订单提交要求同一当地交易日证据。",
        provider_api="suspend_d",
        schema_fields=(
            schema_field("instrument_code", "证券代码", "string"),
            schema_field("effective_at", "状态生效时间", "datetime"),
            schema_field("known_at", "系统知晓时间", "datetime"),
            schema_field("status", "交易状态", "string"),
            schema_field("reason", "状态依据", "string", nullable=True),
            schema_field("provider_code", "数据源", "string"),
        ),
        primary_key=("instrument_code", "provider_code", "effective_at", "known_at"),
        time_field="effective_at",
        cadence="日频/盘前与午间刷新",
        importance="核心",
        dataset_codes=("cn_a_trading_statuses",),
    ),
    dimension(
        "stock_connect_member",
        "沪深港通标的",
        "沪深股通和港股通可交易标的清单。",
        provider_api="hs_const",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="日频",
    ),
    dimension(
        "ipo_new_share",
        "IPO 新股",
        "新股发行、申购和上市基础信息。",
        provider_api="new_share",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "stock_name_history",
        "证券曾用名",
        "证券简称历史变更记录。",
        provider_api="namechange",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "price_volume",
        "价格成交量",
        "日线 OHLCV、成交额和跨市场历史行情，是中低频策略、交易检查和复盘的主时间轴。",
        provider_api="daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        importance="核心",
        dataset_codes=("cn_a_daily_bars",),
        field_map={
            "ts_code": "instrument_code",
            "trade_date": "trade_date",
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "vol": "volume",
            "amount": "amount",
        },
    ),
    dimension(
        "weekly_monthly_bar",
        "周月行情",
        "周线、月线和区间聚合行情。",
        provider_api="weekly/monthly",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="周频/月频",
    ),
    dimension(
        "intraday_bar",
        "分钟行情",
        "分钟级 OHLCV，用于交易检查和盘后复盘。",
        provider_api="stk_mins",
        schema_fields=BAR_SCHEMA + (schema_field("bar_time", "分钟时间", "datetime"),),
        primary_key=("instrument_code", "bar_time"),
        time_field="bar_time",
        cadence="分钟级",
    ),
    dimension(
        "adjustment",
        "复权因子",
        "复权因子和价格校正数据，用于收益率、回测和绩效归因口径一致。",
        provider_api="adj_factor",
        schema_fields=(
            schema_field("instrument_code", "标的代码", "string"),
            schema_field("trade_date", "交易日期", "date"),
            schema_field("adjust_factor", "复权因子", "decimal"),
        ),
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        importance="核心",
        dataset_codes=("cn_a_adj_factors",),
    ),
    dimension(
        "adjusted_bar",
        "复权行情",
        "前复权、后复权和不复权行情统一口径。",
        provider_api="pro_bar",
        schema_fields=BAR_SCHEMA + (schema_field("adjust_type", "复权类型", "string"),),
        primary_key=("instrument_code", "trade_date", "adjust_type"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "daily_indicator",
        "每日指标",
        "换手率、市盈率、市净率、总市值和流通市值等日频指标。",
        provider_api="daily_basic",
        schema_fields=BAR_SCHEMA
        + (
            schema_field("turnover_rate", "换手率", "decimal", nullable=True),
            schema_field("pe_ttm", "滚动市盈率", "decimal", nullable=True),
            schema_field("pb", "市净率", "decimal", nullable=True),
            schema_field("total_mv", "总市值", "decimal", nullable=True),
        ),
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_a_daily_indicators",),
    ),
    dimension(
        "limit_price",
        "涨跌停价格",
        "每日涨跌停价和涨跌停状态。",
        provider_api="stk_limit",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "call_auction",
        "集合竞价",
        "开盘和收盘集合竞价成交信息。",
        provider_api="stk_auction",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "top_list",
        "龙虎榜",
        "龙虎榜成交统计和机构席位交易明细。",
        provider_api="top_list",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="日频",
        dataset_codes=("cn_a_dragon_tiger",),
    ),
    dimension(
        "block_trade",
        "大宗交易",
        "大宗交易成交价、成交量、买卖方营业部。",
        provider_api="block_trade",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="日频",
        dataset_codes=("cn_a_block_trades",),
    ),
    dimension(
        "income_statement",
        "利润表",
        "收入、成本、利润和每股收益等利润表字段。",
        provider_api="income",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        importance="核心",
        dataset_codes=("cn_a_financial_statements",),
    ),
    dimension(
        "balance_sheet",
        "资产负债表",
        "资产、负债、所有者权益和资本结构字段。",
        provider_api="balancesheet",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        importance="核心",
        dataset_codes=("cn_a_financial_statements",),
    ),
    dimension(
        "cash_flow_statement",
        "现金流量表",
        "经营、投资、筹资现金流字段。",
        provider_api="cashflow",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        importance="核心",
        dataset_codes=("cn_a_financial_statements",),
    ),
    dimension(
        "financial_indicator",
        "财务指标",
        "ROE、毛利率、资产负债率和成长性等指标。",
        provider_api="fina_indicator",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        importance="核心",
        dataset_codes=("cn_a_finance_basic",),
    ),
    dimension(
        "forecast",
        "业绩预告",
        "业绩预告类型、变动范围和披露日期。",
        provider_api="forecast",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "express_report",
        "业绩快报",
        "业绩快报摘要和主要财务指标。",
        provider_api="express",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="事件触发",
    ),
    dimension(
        "dividend",
        "分红送转",
        "分红、送股、转增和除权除息安排。",
        provider_api="dividend",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
        importance="核心",
        dataset_codes=("cn_a_corporate_actions",),
    ),
    dimension(
        "business_composition",
        "主营构成",
        "按产品、行业、地区拆分的主营业务收入和成本。",
        provider_api="fina_mainbz",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
    ),
    dimension(
        "disclosure_schedule",
        "披露日历",
        "财报预约披露和实际披露日期。",
        provider_api="disclosure_date",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "audit_opinion",
        "审计意见",
        "财报审计意见类型和审计机构。",
        provider_api="fina_audit",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="年频",
    ),
    dimension(
        "money_flow",
        "个股资金流",
        "主力、大单、中单、小单资金净流入。",
        provider_api="moneyflow",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_a_money_flow",),
    ),
    dimension(
        "money_flow_industry",
        "行业资金流",
        "行业和板块资金流向。",
        provider_api="moneyflow_ind_ths",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "margin_trading",
        "融资融券",
        "融资余额、融券余额和交易明细。",
        provider_api="margin/margin_detail",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "northbound_top10",
        "陆股通成交",
        "沪深股通十大成交和持股明细。",
        provider_api="hsgt_top10",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_a_money_flow",),
    ),
    dimension(
        "shareholder_count",
        "股东人数",
        "股东户数、户均持股和变化趋势。",
        provider_api="stk_holdernumber",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="低频更新",
    ),
    dimension(
        "top_shareholder",
        "十大股东",
        "十大股东和十大流通股东持仓。",
        provider_api="top10_holders/top10_floatholders",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频",
    ),
    dimension(
        "pledge",
        "股权质押",
        "股权质押统计和明细。",
        provider_api="pledge_stat/pledge_detail",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "repurchase",
        "股票回购",
        "回购方案、进度和金额。",
        provider_api="repurchase",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "restricted_unlock",
        "限售解禁",
        "限售股解禁日期、规模和类型。",
        provider_api="share_float",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "holder_trade",
        "股东增减持",
        "重要股东增持、减持和计划。",
        provider_api="stk_holdertrade",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
    ),
    dimension(
        "gics_classification",
        "GICS 公司分类",
        "全球公司 GICS 四级行业分类及历史生效区间，用于行业暴露、约束和归因。",
        provider_api="licensed_file_import",
        schema_fields=(
            schema_field("instrument_id", "永久证券 ID", "string"),
            schema_field("level", "分类层级", "integer"),
            schema_field("code", "GICS 代码", "string"),
            schema_field("name", "GICS 名称", "string"),
            schema_field("valid_from", "生效日期", "date"),
            schema_field("valid_to", "失效日期", "date", nullable=True),
            schema_field("known_at", "系统可知时间", "datetime"),
            schema_field("scheme_version", "分类版本", "string"),
        ),
        primary_key=("instrument_id", "level", "valid_from", "source_hash"),
        time_field="valid_from",
        cadence="随授权交付更新",
        update_trigger="授权文件到达后人工复核导入",
        importance="核心",
        dataset_codes=("global_gics_classifications",),
        market=None,
        provider_mappings=(gics_mapping(),),
    ),
    dimension(
        "index_master",
        "指数主数据",
        "指数代码、名称、发布方和市场属性。",
        provider_api="index_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
    ),
    dimension(
        "index_daily_bar",
        "指数行情",
        "指数日线、周线、月线行情。",
        provider_api="index_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_index_daily_bars",),
    ),
    dimension(
        "index_member_weight",
        "指数成分权重",
        "指数成分股和权重，用于基准、行业和组合归因。",
        provider_api="index_weight",
        schema_fields=(
            schema_field("index_code", "指数代码", "string"),
            schema_field("instrument_code", "成分代码", "string"),
            schema_field("trade_date", "生效日期", "date"),
            schema_field("weight", "权重", "decimal", nullable=True),
        ),
        primary_key=("index_code", "instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="月频/按需更新",
        dataset_codes=("cn_index_weights",),
    ),
    dimension(
        "index_daily_indicator",
        "指数每日指标",
        "大盘指数估值、成交和市场统计指标。",
        provider_api="index_dailybasic",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "sw_industry_classification",
        "申万行业分类",
        "申万行业层级和行业代码。",
        provider_api="index_classify",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
    ),
    dimension(
        "sw_industry_member",
        "申万行业成分",
        "申万行业成分股归属。",
        provider_api="index_member",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="低频更新",
        dataset_codes=("cn_sw_industry_membership",),
    ),
    dimension(
        "sw_industry_daily_bar",
        "申万行业行情",
        "申万行业指数日线行情。",
        provider_api="sw_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "citic_industry_member",
        "中信行业成分",
        "中信行业成分股归属。",
        provider_api="ci_index_member",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="低频更新",
    ),
    dimension(
        "market_daily_stat",
        "市场交易统计",
        "沪深市场每日成交、上涨下跌和估值统计。",
        provider_api="daily_info",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
    ),
    dimension(
        "fund_master",
        "基金主数据",
        "基金代码、类型、管理人、托管人和成立日期。",
        provider_api="fund_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "fund_company",
        "基金管理人",
        "基金公司基本资料。",
        provider_api="fund_company",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "fund_manager",
        "基金经理",
        "基金经理任职和履历。",
        provider_api="fund_manager",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "fund_nav",
        "基金净值",
        "基金单位净值、累计净值和复权净值。",
        provider_api="fund_nav",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_fund_nav",),
        market="CN",
    ),
    dimension(
        "fund_share",
        "基金份额规模",
        "基金份额和规模变动。",
        provider_api="fund_share",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "fund_dividend",
        "基金分红",
        "基金分红方案和权益登记。",
        provider_api="fund_div",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
        market="CN",
    ),
    dimension(
        "fund_portfolio",
        "基金持仓",
        "基金持仓股票、债券和资产配置。",
        provider_api="fund_portfolio",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频",
        market="CN",
    ),
    dimension(
        "etf_daily_bar",
        "ETF 日线",
        "ETF 日线行情。",
        provider_api="fund_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "etf_intraday_bar",
        "ETF 分钟线",
        "ETF 分钟行情。",
        provider_api="fund_mins",
        schema_fields=BAR_SCHEMA + (schema_field("bar_time", "分钟时间", "datetime"),),
        primary_key=("instrument_code", "bar_time"),
        time_field="bar_time",
        cadence="分钟级",
        market="CN",
    ),
    dimension(
        "etf_share",
        "ETF 份额",
        "ETF 份额和规模。",
        provider_api="fund_share",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "etf_tracking_index",
        "ETF 跟踪指数",
        "ETF 跟踪指数和业绩基准。",
        provider_api="fund_basic",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="低频更新",
        market="CN",
        dataset_codes=("cn_etf_tracking_index",),
    ),
    dimension(
        "convertible_bond_master",
        "可转债主数据",
        "可转债基础条款和发行信息。",
        provider_api="cb_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "convertible_bond_daily_bar",
        "可转债行情",
        "可转债日线行情。",
        provider_api="cb_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "convertible_bond_conversion",
        "转股信息",
        "转股价变动、转股结果和赎回条款。",
        provider_api="cb_price_chg/cb_share",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
        market="CN",
    ),
    dimension(
        "convertible_bond_rating",
        "可转债评级",
        "可转债债项评级和评级机构。",
        provider_api="cb_rating",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="事件触发",
        market="CN",
    ),
    dimension(
        "bond_repo_daily_bar",
        "债券回购行情",
        "债券回购日行情和报价。",
        provider_api="repo_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "treasury_yield_curve",
        "国债收益率曲线",
        "国债收益率期限结构，是利率环境和估值折现的核心输入。",
        provider_api="yc_cb",
        schema_fields=(
            schema_field("curve_code", "曲线代码", "string"),
            schema_field("trade_date", "日期", "date"),
            schema_field("tenor", "期限", "string"),
            schema_field("yield_rate", "收益率", "decimal", nullable=True),
        ),
        primary_key=("curve_code", "trade_date", "tenor"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("cn_bond_rates",),
        market="CN",
    ),
    dimension(
        "shibor_rate",
        "Shibor 利率",
        "Shibor 利率和报价。",
        provider_api="shibor",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "lpr_rate",
        "LPR 利率",
        "贷款市场报价利率。",
        provider_api="lpr",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        market="CN",
    ),
    dimension(
        "global_finance_event",
        "全球财经事件",
        "财经事件日历和影响等级。",
        provider_api="eco_cal",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="日频",
        market=None,
    ),
    dimension(
        "futures_contract",
        "期货合约",
        "期货合约基础信息。",
        provider_api="fut_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "futures_daily_bar",
        "期货行情",
        "期货日线行情。",
        provider_api="fut_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "futures_settlement",
        "期货结算参数",
        "结算价、保证金和涨跌停参数。",
        provider_api="fut_settle",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "futures_position_rank",
        "期货持仓排名",
        "期货会员持仓排名。",
        provider_api="fut_holding",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "futures_warehouse_receipt",
        "期货仓单",
        "仓单日报和库存变化。",
        provider_api="fut_wsr",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "futures_index_bar",
        "期货指数",
        "南华等期货指数行情。",
        provider_api="index_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "option_contract",
        "期权合约",
        "期权合约基础条款。",
        provider_api="opt_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="CN",
    ),
    dimension(
        "option_daily_bar",
        "期权行情",
        "期权日线行情。",
        provider_api="opt_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "gold_spot_daily_bar",
        "黄金现货",
        "上海黄金现货日行情。",
        provider_api="sge_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "hk_security_master",
        "港股主数据",
        "港股证券基础信息。",
        provider_api="hk_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="HK",
    ),
    dimension(
        "hk_daily_bar",
        "港股行情",
        "港股日线行情。",
        provider_api="hk_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("hk_daily_bars",),
        market="HK",
    ),
    dimension(
        "hk_adjust_factor",
        "港股复权因子",
        "港股复权因子。",
        provider_api="hk_adj_factor",
        schema_fields=(
            schema_field("instrument_code", "标的代码", "string"),
            schema_field("trade_date", "交易日期", "date"),
            schema_field("adjust_factor", "复权因子", "decimal"),
        ),
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="HK",
    ),
    dimension(
        "hk_income_statement",
        "港股财务",
        "港股财务三表和财务指标。",
        provider_api="hk_income",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        market="HK",
    ),
    dimension(
        "us_security_master",
        "美股主数据",
        "美股证券基础信息。",
        provider_api="us_basic",
        schema_fields=INSTRUMENT_SCHEMA,
        primary_key=("instrument_code",),
        time_field=None,
        cadence="低频更新",
        market="US",
    ),
    dimension(
        "us_daily_bar",
        "美股行情",
        "美股日线行情。",
        provider_api="us_daily",
        schema_fields=BAR_SCHEMA,
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        dataset_codes=("us_daily_bars",),
        market="US",
    ),
    dimension(
        "us_adjust_factor",
        "美股复权因子",
        "美股复权因子。",
        provider_api="us_adj_factor",
        schema_fields=(
            schema_field("instrument_code", "标的代码", "string"),
            schema_field("trade_date", "交易日期", "date"),
            schema_field("adjust_factor", "复权因子", "decimal"),
        ),
        primary_key=("instrument_code", "trade_date"),
        time_field="trade_date",
        cadence="日频",
        market="US",
    ),
    dimension(
        "us_income_statement",
        "美股财务",
        "美股财务三表和财务指标。",
        provider_api="us_income",
        schema_fields=PERIOD_REPORT_SCHEMA,
        primary_key=("instrument_code", "period_end"),
        time_field="period_end",
        cadence="季频/年频",
        market="US",
    ),
    dimension(
        "fx_rates",
        "外汇行情",
        "用于多币种估值、收益归因和风险矩阵的不可变 point-in-time 汇率版本。",
        provider_api="fredgraph.csv",
        schema_fields=FX_RATE_SCHEMA,
        primary_key=(
            "provider_code",
            "base_currency",
            "quote_currency",
            "rate_date",
            "source_hash",
        ),
        time_field="rate_date",
        cadence="工作日数据/每周发布",
        update_trigger="每周一发布后自动或按需同步",
        update_frequency="每周一次；首次使用回补两年",
        dataset_codes=("global_fx_rates",),
        market=None,
        provider_mappings=(
            DataDimensionProviderMappingRead(
                provider_code="fred_h10",
                provider_name="Federal Reserve H.10（FRED）",
                provider_api="fredgraph.csv?id=DEXCHUS/DEXHKUS",
                status="available",
                field_map={
                    "observation_date": "rate_date",
                    "DEXCHUS": "rate",
                    "DEXHKUS": "rate",
                    "DEXCHUS/DEXHKUS": "rate",
                },
                notes=(
                    "USD/CNY、USD/HKD 为官方直接值；HKD/CNY 由同日两条官方值派生，"
                    "保留 source_hash 与逐条血缘。"
                ),
            ),
        ),
    ),
    dimension(
        "macro_calendar",
        "宏观日历",
        "中国经济数据发布日程。",
        provider_api="cn_gdp_forecast",
        schema_fields=EVENT_SCHEMA,
        primary_key=("event_id",),
        time_field="event_date",
        cadence="日频",
        market="CN",
    ),
    dimension(
        "cn_gdp",
        "GDP",
        "国内生产总值及分项。",
        provider_api="cn_gdp",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="季频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "cn_cpi",
        "CPI",
        "居民消费价格指数。",
        provider_api="cn_cpi",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "cn_ppi",
        "PPI",
        "工业生产者价格指数。",
        provider_api="cn_ppi",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "cn_pmi",
        "PMI",
        "采购经理指数。",
        provider_api="cn_pmi",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "cn_money_supply",
        "货币供应",
        "M0、M1、M2 等货币供应量。",
        provider_api="cn_m",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "cn_social_financing",
        "社会融资",
        "社会融资规模增量和结构。",
        provider_api="sf_month",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频",
        dataset_codes=("cn_macro_indicators",),
        market="CN",
    ),
    dimension(
        "us_treasury_rate",
        "美国利率曲线",
        "美国国债收益率和实际利率曲线。",
        provider_api="us_tycr",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="日频",
        dataset_codes=("global_macro",),
        market="US",
    ),
    dimension(
        "macro_indicator",
        "宏观指标",
        "跨市场宏观指标入口，统一承载国内和海外宏观序列。",
        provider_api="cn_gdp/cn_cpi/cn_pmi",
        schema_fields=MACRO_SCHEMA,
        primary_key=("indicator_code", "period"),
        time_field="period",
        cadence="月频/季频",
        dataset_codes=("global_macro",),
        market=None,
    ),
    dimension(
        "announcements",
        "公告与披露",
        "上市公司公告、定期报告和监管披露，用于事件识别、基本面更新和复盘解释。",
        provider_api="anns",
        schema_fields=(
            schema_field("announcement_id", "公告 ID", "string"),
            schema_field("instrument_code", "标的代码", "string", nullable=True),
            schema_field("publish_time", "发布时间", "datetime", nullable=True),
            schema_field("title", "标题", "string"),
            schema_field("url", "原文链接", "string", nullable=True),
            schema_field("content", "正文", "text", nullable=True),
        ),
        primary_key=("announcement_id",),
        time_field="publish_time",
        cadence="事件触发",
        dataset_codes=("cn_stock_announcements",),
        market=None,
    ),
    dimension(
        "news_flash",
        "新闻快讯",
        "新闻短讯和市场快讯。",
        provider_api="news",
        schema_fields=TEXT_SCHEMA,
        primary_key=("document_id",),
        time_field="publish_time",
        cadence="事件触发",
        dataset_codes=("cn_stock_news",),
        market=None,
    ),
    dimension(
        "research_report",
        "研究报告",
        "券商研究报告和机构观点。",
        provider_api="report_rc",
        schema_fields=TEXT_SCHEMA,
        primary_key=("document_id",),
        time_field="publish_time",
        cadence="事件触发",
        market=None,
    ),
    dimension(
        "policy_document",
        "政策文件",
        "政策库、监管文件和重要政策文本。",
        provider_api="major_news",
        schema_fields=TEXT_SCHEMA,
        primary_key=("document_id",),
        time_field="publish_time",
        cadence="事件触发",
        market=None,
    ),
    dimension(
        "interactive_qa",
        "投资者互动问答",
        "上证 e 互动和深证易互动问答。",
        provider_api="irm_qa_sh/irm_qa_sz",
        schema_fields=TEXT_SCHEMA,
        primary_key=("document_id",),
        time_field="publish_time",
        cadence="事件触发",
        market=None,
    ),
    dimension(
        "central_bank_report",
        "央行报告",
        "央行货币政策执行报告等长文本。",
        provider_api="major_news",
        schema_fields=TEXT_SCHEMA,
        primary_key=("document_id",),
        time_field="publish_time",
        cadence="低频更新",
        market=None,
    ),
]

DATA_DIMENSION_BY_CODE = {dimension.code: dimension for dimension in DATA_DIMENSION_CATALOG}

DATA_DIMENSION_CATEGORY_CATALOG = [
    DataDimensionCategoryCatalog(
        code="stock",
        name="股票基础",
        description="定义股票标的、上市主体、交易资格和公司基础状态的数据。",
        item_codes=(
            "security_master",
            "company_profile",
            "management",
            "share_capital",
            "trading_calendar",
            "st_status",
            "suspension",
            "stock_connect_member",
            "ipo_new_share",
            "stock_name_history",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="stock_market",
        name="股票行情",
        description="用于研究、交易检查和复盘的价格、成交、复权、估值和交易行为数据。",
        item_codes=(
            "price_volume",
            "weekly_monthly_bar",
            "intraday_bar",
            "adjustment",
            "adjusted_bar",
            "daily_indicator",
            "limit_price",
            "call_auction",
            "top_list",
            "block_trade",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="stock_fundamental",
        name="股票基本面",
        description="解释公司质量、盈利能力、资产负债、现金流和披露节奏的低频数据。",
        item_codes=(
            "income_statement",
            "balance_sheet",
            "cash_flow_statement",
            "financial_indicator",
            "forecast",
            "express_report",
            "dividend",
            "business_composition",
            "disclosure_schedule",
            "audit_opinion",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="capital_behavior",
        name="资金与行为",
        description="反映资金流、融资融券、股东结构和重要交易行为的数据。",
        item_codes=(
            "money_flow",
            "money_flow_industry",
            "margin_trading",
            "northbound_top10",
            "shareholder_count",
            "top_shareholder",
            "pledge",
            "repurchase",
            "restricted_unlock",
            "holder_trade",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="index_industry",
        name="指数与行业",
        description="用于构建基准、行业暴露、风格归因和市场统计的数据。",
        item_codes=(
            "gics_classification",
            "index_master",
            "index_daily_bar",
            "index_member_weight",
            "index_daily_indicator",
            "sw_industry_classification",
            "sw_industry_member",
            "sw_industry_daily_bar",
            "citic_industry_member",
            "market_daily_stat",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="fund_etf",
        name="基金与 ETF",
        description="用于基金配置、ETF 替代资产、基金持仓和净值复盘的数据。",
        item_codes=(
            "fund_master",
            "fund_company",
            "fund_manager",
            "fund_nav",
            "fund_share",
            "fund_dividend",
            "fund_portfolio",
            "etf_daily_bar",
            "etf_intraday_bar",
            "etf_share",
            "etf_tracking_index",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="bond_rate",
        name="债券与利率",
        description="用于利率环境、折现估值、可转债研究和债券资产配置的数据。",
        item_codes=(
            "convertible_bond_master",
            "convertible_bond_daily_bar",
            "convertible_bond_conversion",
            "convertible_bond_rating",
            "bond_repo_daily_bar",
            "treasury_yield_curve",
            "shibor_rate",
            "lpr_rate",
            "global_finance_event",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="derivative_commodity",
        name="衍生品与商品",
        description="用于期货、期权和商品现货观察的数据。",
        item_codes=(
            "futures_contract",
            "futures_daily_bar",
            "futures_settlement",
            "futures_position_rank",
            "futures_warehouse_receipt",
            "futures_index_bar",
            "option_contract",
            "option_daily_bar",
            "gold_spot_daily_bar",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="cross_market",
        name="跨市场",
        description="覆盖港股、美股和外汇的跨市场研究、估值和折算数据。",
        item_codes=(
            "hk_security_master",
            "hk_daily_bar",
            "hk_adjust_factor",
            "hk_income_statement",
            "us_security_master",
            "us_daily_bar",
            "us_adjust_factor",
            "us_income_statement",
            "fx_rates",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="macro",
        name="宏观",
        description="用于仓位约束、市场环境解释和跨资产研究的国内外宏观序列。",
        item_codes=(
            "macro_calendar",
            "cn_gdp",
            "cn_cpi",
            "cn_ppi",
            "cn_pmi",
            "cn_money_supply",
            "cn_social_financing",
            "us_treasury_rate",
            "macro_indicator",
        ),
    ),
    DataDimensionCategoryCatalog(
        code="text_event",
        name="资讯与文本",
        description="用于事件识别、复盘解释、NLP 和基本面跟踪的文本数据。",
        item_codes=(
            "announcements",
            "news_flash",
            "research_report",
            "policy_document",
            "interactive_qa",
            "central_bank_report",
        ),
    ),
]


DATASET_CATALOG_BY_CODE = {dataset.code: dataset for dataset in DATASET_CATALOG}
SUPPORTED_DATA_DIMENSION_DATASET_CODES = set(DATASET_CATALOG_BY_CODE)
STOCK_RESEARCH_DIMENSION_CATEGORY_CODES = {
    "stock",
    "stock_market",
    "stock_fundamental",
    "capital_behavior",
    "index_industry",
    "macro",
    "text_event",
}


def config_field(
    key: str,
    label: str,
    field_type: str,
    *,
    required: bool = False,
    secret: bool = False,
    default: object | None = None,
    description: str | None = None,
) -> DataProviderCatalogFieldRead:
    return DataProviderCatalogFieldRead(
        key=key,
        label=label,
        field_type=field_type,
        required=required,
        secret=secret,
        default=default,
        description=description,
    )


def provider_capability(
    dataset: str,
    *,
    status: str,
    role: str,
    provider_api: str | None,
    execution_mode: str,
    notes: str | None = None,
) -> DataProviderCapabilityRead:
    catalog_item = DATASET_CATALOG_BY_CODE[dataset]
    return DataProviderCapabilityRead(
        dataset=dataset,
        market=catalog_item.market,
        category=catalog_item.category,
        status=status,
        role=role,
        provider_api=provider_api,
        execution_mode=execution_mode,
        notes=notes,
    )


AVAILABLE_CAPABILITY_NOTE = "已接入标准化同步任务，可立即执行或排队运行。"
AVAILABLE_RAW_CAPABILITY_NOTE = (
    "已接入原始抓取、标准化 adapter 和通用数据项落库，由队列 worker 执行。"
)
PLANNED_CAPABILITY_NOTE = "已纳入数据源能力规划，等待适配器和标准化同步任务接入。"
EXECUTE_NOW_STOCK_RESEARCH_DATASETS = {
    "cn_a_instruments",
    "cn_a_trade_calendar",
    "cn_a_trading_statuses",
    "cn_a_daily_bars",
    "cn_a_adj_factors",
    "cn_a_corporate_actions",
    "cn_a_finance_basic",
}


def stock_research_planned_capabilities(
    provider_code: str,
    role: str,
) -> list[DataProviderCapabilityRead]:
    capabilities: list[DataProviderCapabilityRead] = []
    for item in STOCK_RESEARCH_DATA_ITEM_SPECS:
        if item.code in EXECUTE_NOW_STOCK_RESEARCH_DATASETS:
            continue
        provider_apis = [
            STOCK_RESEARCH_API_BY_CODE[api_code].api_name
            for api_code in item.provider_api_codes
            if (
                api_code in STOCK_RESEARCH_API_BY_CODE
                and STOCK_RESEARCH_API_BY_CODE[api_code].provider_code == provider_code
            )
        ]
        if not provider_apis:
            continue
        is_available = is_stock_research_provider_dataset_available(item.code, provider_code)
        capabilities.append(
            provider_capability(
                item.code,
                status="available" if is_available else "planned",
                role=role,
                provider_api="/".join(provider_apis),
                execution_mode="queued",
                notes=AVAILABLE_RAW_CAPABILITY_NOTE if is_available else PLANNED_CAPABILITY_NOTE,
            )
        )
    return capabilities


def is_stock_research_provider_dataset_available(dataset: str, provider_code: str) -> bool:
    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY.get(dataset)
    return adapter is not None and provider_code in adapter.normalizers


TUSHARE_CAPABILITIES = [
    provider_capability(
        "cn_a_instruments",
        status="available",
        role="primary",
        provider_api="stock_basic",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_trade_calendar",
        status="available",
        role="primary",
        provider_api="trade_cal",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_trading_statuses",
        status="available",
        role="primary",
        provider_api="suspend_d",
        execution_mode="execute_now",
        notes=("按成功返回的每日完整停复牌清单生成显式交易状态；订单严格路径要求同交易日证据。"),
    ),
    provider_capability(
        "cn_a_daily_bars",
        status="available",
        role="primary",
        provider_api="daily",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_adj_factors",
        status="available",
        role="primary",
        provider_api="adj_factor",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_corporate_actions",
        status="available",
        role="primary",
        provider_api="dividend",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_finance_basic",
        status="available",
        role="primary",
        provider_api="fina_indicator",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    *stock_research_planned_capabilities("tushare", "primary"),
]

AKSHARE_CAPABILITIES = [
    provider_capability(
        "cn_a_instruments",
        status="available",
        role="fallback",
        provider_api="stock_info_a_code_name",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_trade_calendar",
        status="available",
        role="fallback",
        provider_api="tool_trade_date_hist_sina",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_daily_bars",
        status="available",
        role="fallback",
        provider_api="stock_zh_a_hist",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_adj_factors",
        status="available",
        role="fallback",
        provider_api="stock_zh_a_daily",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    provider_capability(
        "cn_a_finance_basic",
        status="available",
        role="fallback",
        provider_api="stock_financial_analysis_indicator",
        execution_mode="execute_now",
        notes=AVAILABLE_CAPABILITY_NOTE,
    ),
    *stock_research_planned_capabilities("akshare", "fallback"),
]

GICS_CAPABILITIES = [
    provider_capability(
        "global_gics_classifications",
        status="available",
        role="primary",
        provider_api="licensed_file_import",
        execution_mode="reviewed_import",
        notes=(
            "接收 GICS Direct / History 正式授权导出，执行永久标识解析、"
            "有效区间和整批原子校验；系统不保存原始授权文件。"
        ),
    ),
]

ETF_DISCLOSURE_CAPABILITIES = [
    provider_capability(
        "global_etf_holding_snapshots",
        status="available",
        role="primary",
        provider_api="official_file_import",
        execution_mode="reviewed_import",
        notes=(
            "接收发行人每日组合持仓、监管定期报告或交易所/管理人 PCF；"
            "只有通过权重与永久身份质量门禁的实际组合持仓可进入行业穿透。"
        ),
    ),
]


def available_capability_datasets(
    capabilities: list[DataProviderCapabilityRead],
) -> list[str]:
    return [capability.dataset for capability in capabilities if capability.status == "available"]


PROVIDER_CATALOG = [
    DataProviderCatalogItemRead(
        code="official_etf_disclosure",
        name="ETF 正式披露",
        provider_type="official_disclosure",
        homepage="https://www.sec.gov/investment/exchange-traded-funds-small-entity-compliance-guide",
        auth_type="official_publication",
        description=(
            "面向交易所、基金管理人、发行人网站和监管报表的受控导入入口，"
            "用于 ETF 实际组合穿透与申赎篮子核验。"
        ),
        supported_datasets=available_capability_datasets(
            ETF_DISCLOSURE_CAPABILITIES
        ),
        capabilities=ETF_DISCLOSURE_CAPABILITIES,
        raw_apis=[],
        config_schema=[],
        notes=(
            "PCF 是申购赎回对价，不等同于基金实际组合；美国透明 ETF 的发行人"
            "每日组合持仓和基金定期报告也必须按各自披露日期保存。"
        ),
    ),
    DataProviderCatalogItemRead(
        code="sp_global_gics",
        name="S&P Global GICS",
        provider_type="licensed",
        homepage="https://www.marketplace.spglobal.com/en/datasets/gics-%2890%29",
        auth_type="licensed_subscription",
        description=(
            "面向正式 GICS Direct / History 交付的受控导入入口，"
            "用于全球股票行业暴露、风险预算与绩效归因。"
        ),
        supported_datasets=available_capability_datasets(GICS_CAPABILITIES),
        capabilities=GICS_CAPABILITIES,
        raw_apis=[],
        config_schema=[
            config_field(
                "license_reference",
                "授权参考",
                "text",
                required=True,
                description="填写合同号、订阅号或供应商交付单参考；导入时必须完全匹配。",
            ),
            config_field(
                "delivery_channel",
                "交付渠道",
                "text",
                default="manual_export",
                description="例如 manual_export、SFTP 或 cloud_delivery，仅作为来源证据。",
            ),
        ],
        notes=(
            "GICS 是 S&P Global 与 MSCI 的授权分类体系；不要上传无权使用、"
            "转授权或再分发的数据。"
        ),
    ),
    DataProviderCatalogItemRead(
        code="tushare",
        name="TuShare Pro",
        provider_type="primary",
        homepage="https://tushare.pro",
        auth_type="token",
        description=("国内量化常用数据平台，通过 tushare Python SDK 接入股票投研相关数据。"),
        supported_datasets=available_capability_datasets(TUSHARE_CAPABILITIES),
        capabilities=TUSHARE_CAPABILITIES,
        raw_apis=stock_investment_raw_apis_for_provider("tushare"),
        config_schema=[
            config_field(
                "api_token",
                "Token",
                "password",
                required=True,
                secret=True,
                description="优先使用数据源动态配置；首次初始化可从 TUSHARE_TOKEN 读取。",
            ),
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
        ],
    ),
    DataProviderCatalogItemRead(
        code="akshare",
        name="AKShare",
        provider_type="public",
        homepage="https://akshare.akfamily.xyz",
        auth_type="none",
        description="开源财经数据接口库，整合公开数据源，适合作为国内数据补充与交叉校验来源。",
        supported_datasets=available_capability_datasets(AKSHARE_CAPABILITIES),
        capabilities=AKSHARE_CAPABILITIES,
        raw_apis=stock_investment_raw_apis_for_provider("akshare"),
        config_schema=[],
        notes="公开源接口可能随上游网页变化，建议作为补充或备用源。",
    ),
]

PROVIDER_CATALOG_BY_CODE = {provider.code: provider for provider in PROVIDER_CATALOG}
SUPPORTED_PROVIDER_CODES = tuple(PROVIDER_CATALOG_BY_CODE)


def get_tushare_runtime_config() -> TushareRuntimeConfig:
    settings = get_settings()
    return TushareRuntimeConfig(
        token_configured=bool(settings.tushare_token),
        base_url=settings.tushare_base_url,
    )


def get_daily_bar_provider() -> DailyBarFetcher:
    return TushareProvider.from_settings(get_settings())


def get_ashare_dataset_provider() -> AshareDatasetFetcher:
    return TushareProvider.from_settings(get_settings())


def ensure_tushare_provider_record(db: Session) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    if provider is None:
        provider = DataProviderRecord(
            code="tushare",
            name="TuShare Pro",
            provider_type="primary",
            config=default_config_from_catalog("tushare"),
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.name = "TuShare Pro"
    provider.provider_type = provider.provider_type or "primary"
    provider.config = build_provider_config("tushare", provider.config, {})
    provider.is_active = True
    db.flush()
    return provider


def upsert_tushare_health(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
) -> DataProviderHealth:
    now = now_china()
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    status_value = "OK" if runtime_config.token_configured else "DEGRADED"
    message = (
        "TuShare token 已配置。"
        if runtime_config.token_configured
        else "TUSHARE_TOKEN 未配置，无法执行真实 TuShare 同步。"
    )
    details = {
        "provider_type": "primary",
        "token_configured": runtime_config.token_configured,
        "base_url": runtime_config.base_url,
    }
    if health is None:
        health = DataProviderHealth(
            provider_code="tushare",
            status=status_value,
            message=message,
            checked_at=now,
            last_success_at=now if runtime_config.token_configured else None,
            last_failure_at=None if runtime_config.token_configured else now,
            failure_reason=None if runtime_config.token_configured else message,
            latency_ms=0,
            details=details,
        )
        db.add(health)
        db.flush()
        return health

    health.status = status_value
    health.message = message
    health.checked_at = now
    health.last_success_at = now if runtime_config.token_configured else health.last_success_at
    health.last_failure_at = None if runtime_config.token_configured else now
    health.failure_reason = None if runtime_config.token_configured else message
    health.latency_ms = 0
    health.details = details
    db.flush()
    return health


def default_config_from_catalog(code: str) -> dict[str, object]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return {}
    default_config = {
        field.key: field.default
        for field in catalog_item.config_schema
        if field.default is not None
    }
    return initialize_dynamic_provider_config(code, default_config)


def get_provider_display_defaults(code: str) -> tuple[str, str]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return code, "custom"
    return catalog_item.name, catalog_item.provider_type


def ensure_provider_record_from_catalog(db: Session, code: str) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is not None:
        return provider

    name, provider_type = get_provider_display_defaults(code)
    provider = DataProviderRecord(
        code=code,
        name=name,
        provider_type=provider_type,
        config=default_config_from_catalog(code),
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def build_selection_read(
    selection: DataSourceSelection,
    provider_by_code: dict[str, DataProviderRecord],
) -> DataSourceSelectionRead:
    provider = provider_by_code.get(selection.provider_code)
    return DataSourceSelectionRead(
        id=selection.id,
        dataset=selection.dataset,
        market=selection.market,
        provider_code=selection.provider_code,
        provider_name=provider.name if provider else selection.provider_code,
        priority=selection.priority,
        is_enabled=selection.is_enabled,
        purpose=selection.purpose,
        config=selection.config,
        notes=selection.notes,
        updated_at=selection.updated_at,
    )


def provider_secret_keys(code: str) -> set[str]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return set()
    return {field.key for field in catalog_item.config_schema if field.secret}


def secret_configured(value: object | None) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def configured_secret_keys(code: str, config: dict[str, object]) -> list[str]:
    secret_keys = provider_secret_keys(code)
    return sorted(key for key in secret_keys if secret_configured(config.get(key)))


def safe_provider_config(code: str, config: dict[str, object]) -> dict[str, object]:
    secret_keys = provider_secret_keys(code)
    filtered = filter_provider_config_fields(code, config)
    return {key: value for key, value in filtered.items() if key not in secret_keys}


def build_provider_read(
    provider: DataProviderRecord,
    health: DataProviderHealth | None,
) -> DataProviderWithHealthRead:
    config = provider.config or {}
    operational_status, next_action = provider_operational_state(provider, health)
    return DataProviderWithHealthRead(
        id=provider.id,
        code=provider.code,
        name=provider.name,
        provider_type=provider.provider_type,
        config=safe_provider_config(provider.code, config),
        configured_secret_keys=configured_secret_keys(provider.code, config),
        is_active=provider.is_active,
        operational_status=operational_status,
        next_action=next_action,
        health=DataProviderHealthRead.model_validate(health) if health else None,
    )


def provider_operational_state(
    provider: DataProviderRecord,
    health: DataProviderHealth | None,
) -> tuple[str, str]:
    if not provider.is_active:
        return "inactive", "该数据源已停用，请保存配置重新启用后再测试连接。"
    if health is None:
        return "untested", "配置已保存，请执行测试连接。"

    status_value = health.status.upper()
    suggested_action = health_suggested_action(health)
    if status_value in {"FAILED", "ERROR", "DOWN"}:
        return "failed", suggested_action or "查看失败原因，修正配置后重新测试。"
    if status_value in {"STALE", "DEGRADED", "WARNING"}:
        return "degraded", suggested_action or "数据源需要关注，建议重新测试或切换备用源。"
    if status_value in {"OK", "HEALTHY", "READY"}:
        return "ready", suggested_action or "可作为数据项主源或备用源。"
    return "unknown", suggested_action or "请查看探活证据后决定下一步处置。"


def health_suggested_action(health: DataProviderHealth) -> str | None:
    details = health.details if isinstance(health.details, dict) else {}
    action = details.get("suggested_action")
    if isinstance(action, str) and action.strip():
        return action.strip()
    return None


@router.get(
    "/provider-catalog",
    response_model=DataProviderCatalogRead,
    summary="查看可配置数据源目录",
    description="返回系统内置的数据源候选、配置字段和内部同步数据目录。",
)
def get_provider_catalog(current_user: CurrentUser) -> DataProviderCatalogRead:
    return DataProviderCatalogRead(providers=PROVIDER_CATALOG, datasets=DATASET_CATALOG)


@router.get(
    "/etf-holdings/snapshots",
    response_model=list[EtfHoldingSnapshotRead],
    summary="查看 ETF 正式持仓与申赎篮子导入记录",
    description="返回来源证据、质量覆盖和穿透准入结论，不返回原始披露文件。",
)
def get_etf_holding_snapshots(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[EtfHoldingSnapshotRead]:
    snapshots = list(
        db.scalars(
            select(EtfHoldingSnapshot)
            .order_by(EtfHoldingSnapshot.created_at.desc())
            .limit(limit)
        )
    )
    return [_etf_holding_snapshot_read(db, item) for item in snapshots]


@router.post(
    "/etf-holdings/snapshots",
    response_model=EtfHoldingSnapshotRead,
    status_code=status.HTTP_201_CREATED,
    summary="导入 ETF 正式披露持仓或 PCF",
    description=(
        "整批校验证券身份、披露时间、权重、数量和来源记录；实际组合与 PCF "
        "使用不同口径，PCF 永远不会冒充实际持仓进入风险穿透。"
    ),
)
def post_etf_holding_snapshot(
    payload: EtfHoldingSnapshotImportRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> EtfHoldingSnapshotRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员或交易员可以导入 ETF 正式披露文件。",
        )
    try:
        result = import_etf_holding_snapshot(
            db,
            imported_by_user_id=current_user.id,
            payload=payload,
        )
    except EtfHoldingImportError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    db.commit()
    db.refresh(result)
    return _etf_holding_snapshot_read(db, result)


def _etf_holding_snapshot_read(
    db: Session,
    snapshot: EtfHoldingSnapshot,
) -> EtfHoldingSnapshotRead:
    instrument = db.get(Instrument, snapshot.etf_instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ETF 持仓快照引用的证券主数据不存在。",
        )
    return EtfHoldingSnapshotRead(
        id=snapshot.id,
        imported_by_user_id=snapshot.imported_by_user_id,
        etf_instrument_id=snapshot.etf_instrument_id,
        etf_market=instrument.market.code,
        etf_symbol=instrument.symbol,
        etf_name=instrument.name,
        provider_code=snapshot.provider_code,
        source_type=cast(
            Literal[
                "daily_portfolio_holdings",
                "periodic_portfolio_report",
                "creation_redemption_basket",
            ],
            snapshot.source_type,
        ),
        source_reference=snapshot.source_reference,
        source_document_id=snapshot.source_document_id,
        source_file_name=snapshot.source_file_name,
        file_hash=snapshot.file_hash,
        as_of=snapshot.as_of,
        published_at=snapshot.published_at,
        status=cast(Literal["completed", "rejected"], snapshot.status),
        row_count=snapshot.row_count,
        resolved_component_count=snapshot.resolved_component_count,
        total_weight=snapshot.total_weight,
        resolved_weight_coverage=snapshot.resolved_weight_coverage,
        lookthrough_eligible=snapshot.lookthrough_eligible,
        findings=snapshot.findings,
        created_at=snapshot.created_at,
    )


@router.get(
    "/gics/imports",
    response_model=list[GicsClassificationImportRead],
    summary="查看 GICS 授权文件导入记录",
    description="仅返回批次摘要、来源证据和质量发现，不返回原始授权文件内容。",
)
def get_gics_imports(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[GicsClassificationImportRead]:
    imports = list(
        db.scalars(
            select(GicsClassificationImport)
            .order_by(GicsClassificationImport.created_at.desc())
            .limit(limit)
        )
    )
    return [GicsClassificationImportRead.model_validate(item) for item in imports]


@router.post(
    "/gics/imports",
    response_model=GicsClassificationImportRead,
    status_code=status.HTTP_201_CREATED,
    summary="导入 GICS 正式授权分类文件",
    description=(
        "校验授权参考、永久证券标识、四级代码和有效区间；任一行失败时整批拒绝，"
        "且原始 CSV 不会持久化。"
    ),
)
def post_gics_import(
    payload: GicsClassificationImportRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> GicsClassificationImportRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员或交易员可以导入 GICS 授权分类文件。",
        )
    try:
        result = import_gics_classifications(
            db,
            imported_by_user_id=current_user.id,
            payload=payload,
        )
    except GicsClassificationImportError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    db.commit()
    db.refresh(result)
    return GicsClassificationImportRead.model_validate(result)


@router.get(
    "/overview",
    response_model=DataOverviewRead,
    summary="查看 DataHub 控制面概览",
    description="按两级数据维度聚合数据源选择、最近任务、质量问题和当前状态。",
)
def get_data_overview(current_user: CurrentUser, db: DbSession) -> DataOverviewRead:
    providers, provider_by_code, health_by_provider, selections, jobs, open_issues = (
        load_datahub_overview_inputs(db)
    )
    del providers
    datasets = [
        build_overview_dataset(
            dataset,
            provider_by_code=provider_by_code,
            health_by_provider=health_by_provider,
            selections=selections,
            jobs=jobs,
            open_issues=open_issues,
        )
        for dataset in DATASET_CATALOG
    ]
    dimensions = build_dimension_catalog(
        datasets,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=selections,
        jobs=jobs,
        open_issues=open_issues,
    ).categories
    summary = DataOverviewSummaryRead(
        dataset_count=len(datasets),
        data_dimension_count=sum(len(category.items) for category in dimensions),
        data_source_count=len(
            {
                source.code
                for category in dimensions
                for item in category.items
                for source in item.sources
            }
        ),
        ready_dataset_count=sum(1 for dataset in datasets if dataset.status == "ready"),
        degraded_dataset_count=sum(1 for dataset in datasets if dataset.status == "degraded"),
        stale_dataset_count=sum(1 for dataset in datasets if dataset.status == "stale"),
        failed_dataset_count=sum(1 for dataset in datasets if dataset.status == "failed"),
        open_quality_issue_count=len(open_issues),
        running_job_count=sum(1 for job in jobs if job.status == "running"),
    )
    return DataOverviewRead(summary=summary, datasets=datasets, dimensions=dimensions)


@router.get(
    "/dimensions",
    response_model=DataDimensionCatalogRead,
    summary="查看内部数据维度目录",
    description="返回中低频量化可能用到的两级数据维度和可选数据源状态。",
)
def get_data_dimensions(
    current_user: CurrentUser,
    db: DbSession,
    q: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    importance: str | None = None,
    quality_status: str | None = None,
    issue_type: str | None = None,
) -> DataDimensionCatalogRead:
    providers, provider_by_code, health_by_provider, selections, jobs, open_issues = (
        load_datahub_overview_inputs(db)
    )
    del providers
    datasets = [
        build_overview_dataset(
            dataset,
            provider_by_code=provider_by_code,
            health_by_provider=health_by_provider,
            selections=selections,
            jobs=jobs,
            open_issues=open_issues,
        )
        for dataset in DATASET_CATALOG
    ]
    catalog = build_dimension_catalog(
        datasets,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=selections,
        jobs=jobs,
        open_issues=open_issues,
    )
    return filter_dimension_catalog(
        catalog,
        q=q,
        category=category,
        status_filter=status_filter,
        importance=importance,
        quality_status=quality_status,
        issue_type=issue_type,
    )


def filter_dimension_catalog(
    catalog: DataDimensionCatalogRead,
    *,
    q: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    importance: str | None = None,
    quality_status: str | None = None,
    issue_type: str | None = None,
) -> DataDimensionCatalogRead:
    normalized_query = q.strip().lower() if q else ""
    normalized_status = status_filter.strip().lower() if status_filter else ""
    normalized_importance = importance.strip() if importance else ""
    normalized_quality_status = quality_status.strip().lower() if quality_status else ""
    normalized_issue_type = issue_type.strip() if issue_type else ""
    categories: list[DataDimensionCategoryRead] = []

    for dimension_category in catalog.categories:
        if category and dimension_category.code != category:
            continue
        items = [
            item
            for item in dimension_category.items
            if dimension_matches_filters(
                item,
                query=normalized_query,
                status_filter=normalized_status,
                importance=normalized_importance,
                quality_status=normalized_quality_status,
                issue_type=normalized_issue_type,
            )
        ]
        if items:
            categories.append(
                DataDimensionCategoryRead(
                    code=dimension_category.code,
                    name=dimension_category.name,
                    description=dimension_category.description,
                    items=items,
                )
            )
    total_count = catalog.total_count or count_dimension_items(catalog.categories)
    return DataDimensionCatalogRead(
        categories=categories,
        total_count=total_count,
        filtered_count=count_dimension_items(categories),
        status_counts=build_dimension_status_counts(categories),
    )


def dimension_matches_filters(
    item: DataDimensionItemRead,
    *,
    query: str,
    status_filter: str,
    importance: str,
    quality_status: str,
    issue_type: str,
) -> bool:
    if status_filter == "attention" and item.status not in ATTENTION_DIMENSION_STATUSES:
        return False
    if status_filter and status_filter != "attention" and item.status != status_filter:
        return False
    if importance and item.importance != importance:
        return False
    if quality_status and not dimension_matches_quality_status(item, quality_status):
        return False
    if issue_type and issue_type not in item.quality_summary.issue_types:
        return False
    if not query:
        return True
    return query in dimension_search_text(item)


def dimension_matches_quality_status(item: DataDimensionItemRead, quality_status: str) -> bool:
    if quality_status == "with_issues":
        return item.quality_summary.open_issue_count > 0
    if quality_status == "blocking":
        return item.quality_summary.blocking
    if quality_status == "clean":
        return item.quality_summary.open_issue_count == 0
    return True


def count_dimension_items(categories: list[DataDimensionCategoryRead]) -> int:
    return sum(len(category.items) for category in categories)


def build_dimension_status_counts(
    categories: list[DataDimensionCategoryRead],
) -> DataDimensionStatusCountsRead:
    items = [item for category in categories for item in category.items]
    return DataDimensionStatusCountsRead(
        total=len(items),
        ready=sum(1 for item in items if item.status == "ready"),
        attention=sum(1 for item in items if item.status in ATTENTION_DIMENSION_STATUSES),
        not_configured=sum(1 for item in items if item.status == "not_configured"),
    )


def dimension_search_text(item: DataDimensionItemRead) -> str:
    parts = [
        item.code,
        item.name,
        item.description,
        item.importance,
        item.cadence,
        item.status,
        item.status_reason,
        item.update_trigger,
        item.update_frequency,
        item.primary_provider_name or "",
        *item.dataset_codes,
        *item.dataset_names,
        item.quality_summary.worst_severity or "",
        item.quality_summary.suggested_action,
        *item.quality_summary.issue_types,
        *item.quality_summary.affected_datasets,
        *item.quality_summary.affected_symbols,
    ]
    for field in item.schema_fields:
        parts.extend([field.key, field.label, field.data_type, field.description or ""])
    for mapping in item.provider_mappings:
        parts.extend(
            [
                mapping.provider_code,
                mapping.provider_name,
                mapping.provider_api,
                mapping.status,
                mapping.notes or "",
                *mapping.field_map.keys(),
                *mapping.field_map.values(),
            ]
        )
    return " ".join(parts).lower()


@router.put(
    "/dimensions/{dimension_code}/source-selections",
    response_model=DataSourceSelectionBulkRead,
    summary="保存数据维度的数据源选择",
    description="按二级数据维度保存数据源优先级，内部映射到该维度需要的同步数据。",
)
def put_dimension_source_selections(
    dimension_code: str,
    payload: DataDimensionSourceSelectionUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataSourceSelectionBulkRead:
    dimension = DATA_DIMENSION_BY_CODE.get(dimension_code)
    if dimension is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据维度。")

    supported_provider_codes = {mapping.provider_code for mapping in dimension.provider_mappings}
    saved: list[DataSourceSelection] = []
    for dataset_code in dimension.dataset_codes:
        catalog_dataset = DATASET_CATALOG_BY_CODE.get(dataset_code)
        market = catalog_dataset.market if catalog_dataset is not None else dimension.market

        existing_selections = list(
            db.scalars(
                select(DataSourceSelection).where(
                    DataSourceSelection.dataset == dataset_code,
                    DataSourceSelection.market == market,
                )
            )
        )
        for selection in existing_selections:
            if selection.provider_code not in payload.provider_codes:
                selection.is_enabled = False

        priority = 1
        for provider_code in payload.provider_codes:
            if provider_code not in supported_provider_codes:
                continue
            ensure_provider_record_from_catalog(db, provider_code)
            existing_selection = next(
                (item for item in existing_selections if item.provider_code == provider_code),
                None,
            )
            if existing_selection is None:
                selection = DataSourceSelection(
                    dataset=dataset_code,
                    market=market,
                    provider_code=provider_code,
                )
                db.add(selection)
                existing_selections.append(selection)
            else:
                selection = existing_selection
            selection.priority = priority
            selection.is_enabled = True
            selection.purpose = "primary" if priority == 1 else "fallback"
            selection.config = selection.config or {}
            saved.append(selection)
            priority += 1

    if not saved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="所选数据源不支持该数据维度。",
        )

    db.commit()
    for selection in saved:
        db.refresh(selection)

    provider_by_code = {
        provider.code: provider for provider in db.scalars(select(DataProviderRecord)).all()
    }
    return DataSourceSelectionBulkRead(
        items=[build_selection_read(selection, provider_by_code) for selection in saved]
    )


def load_datahub_overview_inputs(
    db: Session,
) -> tuple[
    list[DataProviderRecord],
    dict[str, DataProviderRecord],
    dict[str, DataProviderHealth],
    list[DataSourceSelection],
    list[DataJob],
    list[DataQualityIssue],
]:
    providers = list(db.scalars(select(DataProviderRecord)).all())
    provider_by_code = {provider.code: provider for provider in providers}
    health_by_provider = {
        health.provider_code: health for health in db.scalars(select(DataProviderHealth)).all()
    }
    selections = list(
        db.scalars(
            select(DataSourceSelection).order_by(
                DataSourceSelection.dataset,
                DataSourceSelection.market,
                DataSourceSelection.priority,
            )
        )
    )
    jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at.desc())).all())
    open_issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(DataQualityIssue.status == "OPEN")
            .order_by(DataQualityIssue.created_at.desc())
        )
    )
    return providers, provider_by_code, health_by_provider, selections, jobs, open_issues


def build_overview_dataset(
    dataset: DataDatasetCatalogItemRead,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> DataOverviewDatasetRead:
    dataset_selections = [
        selection
        for selection in selections
        if selection.dataset == dataset.code
        and (dataset.market is None or selection.market == dataset.market)
        and selection.is_enabled
    ]
    dataset_selections.sort(key=lambda selection: selection.priority)
    primary_selection = dataset_selections[0] if dataset_selections else None
    fallback_selections = dataset_selections[1:]
    latest_job = next((job for job in jobs if job.dataset == dataset.code), None)
    latest_success_job = next(
        (job for job in jobs if job.dataset == dataset.code and job.status == "completed"),
        None,
    )
    freshness = resolve_dataset_freshness(dataset.code, latest_success_job)
    dataset_issues = [issue for issue in open_issues if issue.dataset == dataset.code]
    status, status_reason = resolve_dataset_status(
        primary_selection=primary_selection,
        primary_provider=(
            provider_by_code.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        primary_health=(
            health_by_provider.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        latest_job=latest_job,
        freshness=freshness,
        open_issues=dataset_issues,
    )

    return DataOverviewDatasetRead(
        code=dataset.code,
        name=dataset.name,
        market=dataset.market,
        category=dataset.category,
        status=status,
        status_reason=status_reason,
        primary_provider_code=primary_selection.provider_code if primary_selection else None,
        primary_provider_name=provider_name(
            provider_by_code,
            primary_selection.provider_code if primary_selection else None,
        ),
        fallback_provider_codes=[selection.provider_code for selection in fallback_selections],
        fallback_provider_names=[
            provider_name(provider_by_code, selection.provider_code) or selection.provider_code
            for selection in fallback_selections
        ],
        latest_job=DataJobRead.model_validate(latest_job) if latest_job else None,
        latest_success_at=latest_success_job.finished_at if latest_success_job else None,
        latest_data_at=latest_data_marker(latest_success_job),
        freshness_status=freshness.status,
        freshness_reason=freshness.reason,
        sla_hours=freshness.sla_hours,
        stale_after_at=freshness.stale_after_at,
        open_quality_issue_count=len(dataset_issues),
        worst_quality_severity=worst_quality_severity(dataset_issues),
        quality_issue_types=sorted({issue.issue_type for issue in dataset_issues}),
    )


def build_dimension_catalog(
    datasets: list[DataOverviewDatasetRead],
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> DataDimensionCatalogRead:
    indexes = build_datahub_aggregation_indexes(
        datasets=datasets,
        jobs=jobs,
        open_issues=open_issues,
        selections=selections,
    )
    categories = []
    for category in DATA_DIMENSION_CATEGORY_CATALOG:
        if category.code not in STOCK_RESEARCH_DIMENSION_CATEGORY_CODES:
            continue
        items = [
            build_dimension_item(
                dimension,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
                indexes=indexes,
            )
            for item_code in category.item_codes
            if (dimension := DATA_DIMENSION_BY_CODE.get(item_code)) is not None
            and dimension_has_supported_dataset(dimension)
        ]
        if not items:
            continue
        categories.append(
            DataDimensionCategoryRead(
                code=category.code,
                name=category.name,
                description=category.description,
                items=items,
            )
        )
    return DataDimensionCatalogRead(
        categories=categories,
        total_count=count_dimension_items(categories),
        filtered_count=count_dimension_items(categories),
        status_counts=build_dimension_status_counts(categories),
    )


def dimension_has_supported_dataset(dimension: DataDimensionCatalog) -> bool:
    return any(
        dataset_code in SUPPORTED_DATA_DIMENSION_DATASET_CODES
        for dataset_code in dimension.dataset_codes
    )


def build_datahub_aggregation_indexes(
    *,
    datasets: list[DataOverviewDatasetRead],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
    selections: list[DataSourceSelection],
) -> DataHubAggregationIndexes:
    jobs_by_dataset: dict[str, list[DataJob]] = {}
    for job in jobs:
        jobs_by_dataset.setdefault(job.dataset, []).append(job)

    issues_by_dataset: dict[str, list[DataQualityIssue]] = {}
    for issue in open_issues:
        issues_by_dataset.setdefault(issue.dataset, []).append(issue)

    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]] = {}
    for selection in selections:
        selections_by_dataset.setdefault((selection.dataset, selection.market), []).append(
            selection
        )

    return DataHubAggregationIndexes(
        dataset_by_code={dataset.code: dataset for dataset in datasets},
        jobs_by_dataset=jobs_by_dataset,
        issues_by_dataset=issues_by_dataset,
        selections_by_dataset=selections_by_dataset,
    )


def build_dimension_item(
    dimension: DataDimensionCatalog,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    indexes: DataHubAggregationIndexes,
) -> DataDimensionItemRead:
    latest_job = latest_dimension_job_from_index(dimension, indexes.jobs_by_dataset)
    dimension_jobs = dimension_jobs_from_index(dimension, indexes.jobs_by_dataset)
    linked_datasets = [
        indexes.dataset_by_code[dataset_code]
        for dataset_code in dimension.dataset_codes
        if dataset_code in indexes.dataset_by_code
    ]
    dimension_issues = dimension_issues_from_index(dimension, indexes.issues_by_dataset)
    dimension_selections = dimension_selections_from_index(
        dimension,
        indexes.selections_by_dataset,
    )
    status, status_reason = resolve_dimension_status(
        dimension=dimension,
        linked_datasets=linked_datasets,
        selections=dimension_selections,
        jobs=dimension_jobs,
        open_issues=dimension_issues,
    )
    primary_dataset = next(
        (dataset for dataset in linked_datasets if dataset.primary_provider_code),
        None,
    )
    primary_provider_name_value = (
        primary_dataset.primary_provider_name if primary_dataset is not None else None
    )
    fallback_provider_codes = unique_codes(
        provider_code
        for dataset in linked_datasets
        for provider_code in dataset.fallback_provider_codes
    )
    sources = build_dimension_sources(
        dimension,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=dimension_selections,
    )
    (
        recommended_action,
        recommended_action_label,
        recommended_action_reason,
        can_sync,
        sync_disabled_reason,
    ) = build_dimension_action_summary(
        item_status=status,
        primary_provider_name=primary_provider_name_value,
        open_issue_count=len(dimension_issues),
        latest_job=latest_job,
        linked_datasets=linked_datasets,
    )
    if dimension.code == "gics_classification":
        recommended_action = "reviewed_import"
        recommended_action_label = "前往 GICS 授权导入"
        recommended_action_reason = (
            "GICS 必须通过数据源管理中的授权文件工作台导入，不能创建通用抓取任务。"
        )
        can_sync = False
        sync_disabled_reason = (
            "该数据项采用授权文件整批复核导入。请前往“数据源管理 → S&P Global GICS”。"
        )
    return DataDimensionItemRead(
        code=dimension.code,
        name=dimension.name,
        description=dimension.description,
        importance=dimension.importance,
        cadence=dimension.cadence,
        status=status,
        status_reason=status_reason,
        dataset_codes=list(dimension.dataset_codes),
        dataset_names=[
            DATASET_CATALOG_BY_CODE[dataset_code].name
            if dataset_code in DATASET_CATALOG_BY_CODE
            else dataset_code
            for dataset_code in dimension.dataset_codes
        ],
        primary_provider_code=(
            primary_dataset.primary_provider_code if primary_dataset is not None else None
        ),
        primary_provider_name=primary_provider_name_value,
        fallback_provider_codes=fallback_provider_codes,
        fallback_provider_names=[
            provider_name(provider_by_code, provider_code) or provider_code
            for provider_code in fallback_provider_codes
        ],
        latest_job=DataJobRead.model_validate(latest_job) if latest_job else None,
        open_quality_issue_count=len(dimension_issues),
        quality_summary=build_dimension_quality_summary(
            dimension=dimension,
            issues=dimension_issues,
            status=status,
        ),
        recommended_action=recommended_action,
        recommended_action_label=recommended_action_label,
        recommended_action_reason=recommended_action_reason,
        can_sync=can_sync,
        sync_disabled_reason=sync_disabled_reason,
        source_health_summary=build_dimension_source_health_summary(
            primary_provider_name=primary_provider_name_value,
            sources=sources,
        ),
        latest_updated_at=latest_dimension_update_at_from_index(
            dimension,
            indexes.jobs_by_dataset,
        ),
        update_trigger=dimension.update_trigger,
        update_frequency=dimension.update_frequency,
        schema_version=dimension.schema_version,
        primary_key=list(dimension.primary_key),
        time_field=dimension.time_field,
        schema_fields=list(dimension.schema_fields),
        provider_mappings=list(dimension.provider_mappings),
        sources=sources,
    )


def build_dimension_action_summary(
    *,
    item_status: str,
    primary_provider_name: str | None,
    open_issue_count: int,
    latest_job: DataJob | None,
    linked_datasets: list[DataOverviewDatasetRead],
) -> tuple[str, str, str, bool, str | None]:
    del linked_datasets
    if not primary_provider_name or item_status == "not_configured":
        return (
            "configure_source",
            "配置主源",
            "当前数据项尚未配置主数据源。",
            False,
            "请先配置主数据源。",
        )
    if item_status in {"blocked", "failed"}:
        return (
            "check_source",
            "检查数据源",
            "当前数据项存在阻断或失败状态，请先查看数据源健康和最近失败任务。",
            False,
            "当前状态不适合直接同步，请先处理失败原因。",
        )
    if open_issue_count > 0 or item_status in {"degraded", "stale"}:
        return (
            "sync",
            "补跑同步",
            "存在待处理质量问题，建议补跑受影响数据集。",
            True,
            None,
        )
    if latest_job and latest_job.status not in {"completed", "queued", "running"}:
        return (
            "review_latest_job",
            "复查任务",
            "最近同步任务没有成功完成，请查看任务错误后重试。",
            True,
            None,
        )
    return ("none", "无需处理", "当前数据项可用。", True, None)


def build_dimension_source_health_summary(
    *,
    primary_provider_name: str | None,
    sources: list[DataDimensionSourceRead],
) -> str:
    if not primary_provider_name:
        return "尚未配置主数据源。"
    source_parts = []
    for source in sources:
        role_text = "主源" if source.role == "primary" else "备用源"
        if source.health_status is None:
            status_text = "未探测"
        elif source.health_status.upper() in {"FAILED", "ERROR", "DOWN"}:
            status_text = "需检查"
        else:
            status_text = "可用"
        source_parts.append(f"{role_text} {source.name} {status_text}")
    if source_parts:
        return "，".join(source_parts) + "。"
    return f"主源 {primary_provider_name} 已配置。"


def build_dimension_quality_summary(
    *,
    dimension: DataDimensionCatalog,
    issues: list[DataQualityIssue],
    status: str,
) -> DataDimensionQualitySummaryRead:
    worst_severity = worst_quality_severity(issues)
    return DataDimensionQualitySummaryRead(
        open_issue_count=len(issues),
        worst_severity=worst_severity,
        issue_types=sorted({issue.issue_type for issue in issues}),
        affected_datasets=sorted({issue.dataset for issue in issues}),
        affected_symbols=sorted({issue.symbol for issue in issues if issue.symbol}),
        latest_issue_at=latest_quality_issue_date(issues),
        suggested_action=suggest_dimension_quality_action(
            dimension=dimension,
            issues=issues,
            status=status,
        ),
        blocking=status in {"blocked", "failed"} or worst_severity in {"critical", "error"},
    )


def latest_quality_issue_date(issues: list[DataQualityIssue]) -> date | None:
    issue_dates = [issue.issue_date for issue in issues if issue.issue_date is not None]
    if issue_dates:
        return max(issue_dates)
    created_dates = [issue.created_at.date() for issue in issues if issue.created_at is not None]
    return max(created_dates) if created_dates else None


def suggest_dimension_quality_action(
    *,
    dimension: DataDimensionCatalog,
    issues: list[DataQualityIssue],
    status: str,
) -> str:
    if not dimension.dataset_codes or status == "not_configured":
        return "configure_source"
    if status in {"blocked", "failed"} and not issues:
        return "check_source"
    if any(
        issue.issue_type in {"STALE_DATA", "MISSING_DAILY_BAR", "MISSING_TRADE_DATE"}
        for issue in issues
    ):
        return "sync"
    if issues:
        return "resolve_issue"
    return "none"


def unique_codes(codes: Iterable[str]) -> list[str]:
    result: list[str] = []
    for code in codes:
        if code not in result:
            result.append(code)
    return result


def dimension_jobs_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> list[DataJob]:
    return [
        job
        for dataset_code in dimension.dataset_codes
        for job in jobs_by_dataset.get(dataset_code, [])
    ]


def dimension_issues_from_index(
    dimension: DataDimensionCatalog,
    issues_by_dataset: dict[str, list[DataQualityIssue]],
) -> list[DataQualityIssue]:
    return [
        issue
        for dataset_code in dimension.dataset_codes
        for issue in issues_by_dataset.get(dataset_code, [])
    ]


def dimension_selections_from_index(
    dimension: DataDimensionCatalog,
    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]],
) -> list[DataSourceSelection]:
    selections: list[DataSourceSelection] = []
    seen_keys: set[tuple[str, str | None]] = set()
    for dataset_code in dimension.dataset_codes:
        catalog_dataset = DATASET_CATALOG_BY_CODE.get(dataset_code)
        market_candidates = unique_codes(
            market
            for market in [
                catalog_dataset.market if catalog_dataset is not None else None,
                dimension.market,
                None,
            ]
            if market is not None
        )
        for market in [*market_candidates, None]:
            key = (dataset_code, market)
            if key in seen_keys:
                continue
            selections.extend(selections_by_dataset.get(key, []))
            seen_keys.add(key)
        for key, indexed_selections in selections_by_dataset.items():
            if key[0] != dataset_code or key in seen_keys:
                continue
            selections.extend(indexed_selections)
            seen_keys.add(key)
    return selections


def latest_dimension_job_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> DataJob | None:
    jobs = dimension_jobs_from_index(dimension, jobs_by_dataset)
    return max(jobs, key=lambda job: job.created_at, default=None)


def latest_dimension_job(
    dimension: DataDimensionCatalog,
    jobs: list[DataJob],
) -> DataJob | None:
    dataset_codes = set(dimension.dataset_codes)
    return next((job for job in jobs if job.dataset in dataset_codes), None)


def resolve_dimension_status(
    *,
    dimension: DataDimensionCatalog,
    linked_datasets: list[DataOverviewDatasetRead],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> tuple[str, str]:
    active_dataset_codes = {
        selection.dataset
        for selection in selections
        if selection.dataset in dimension.dataset_codes and selection.is_enabled
    }
    active_dataset_codes.update(
        job.dataset for job in jobs if job.dataset in dimension.dataset_codes
    )
    active_dataset_codes.update(
        issue.dataset for issue in open_issues if issue.dataset in dimension.dataset_codes
    )
    active_dataset_codes.update(
        dataset.code
        for dataset in linked_datasets
        if dataset.primary_provider_code or dataset.fallback_provider_codes
    )
    if not active_dataset_codes:
        active_dataset_codes.update(
            dataset.code for dataset in linked_datasets if dataset.primary_provider_code
        )

    active_datasets = [
        dataset for dataset in linked_datasets if dataset.code in active_dataset_codes
    ]
    if not active_datasets:
        return "not_configured", "尚未选择主数据源。"

    ranked_statuses = [
        (dimension_status_rank(dataset.status), dataset.status, dataset.status_reason)
        for dataset in active_datasets
    ]
    _rank, status, reason = min(ranked_statuses, key=lambda item: item[0])
    return status, reason


def dimension_status_rank(status: str) -> int:
    ranks = {
        "failed": 0,
        "blocked": 1,
        "degraded": 2,
        "stale": 3,
        "syncing": 4,
        "not_configured": 5,
        "ready": 6,
    }
    return ranks.get(status, 99)


def latest_dimension_update_at(
    dimension: DataDimensionCatalog,
    jobs: list[DataJob],
) -> datetime | None:
    dataset_codes = set(dimension.dataset_codes)
    completed_times = [
        job.finished_at
        for job in jobs
        if job.dataset in dataset_codes
        and job.status == "completed"
        and job.finished_at is not None
    ]
    return max(completed_times) if completed_times else None


def latest_dimension_update_at_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> datetime | None:
    completed_times = [
        job.finished_at
        for job in dimension_jobs_from_index(dimension, jobs_by_dataset)
        if job.status == "completed" and job.finished_at is not None
    ]
    return max(completed_times) if completed_times else None


def build_dimension_sources(
    dimension: DataDimensionCatalog,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
) -> list[DataDimensionSourceRead]:
    dataset_codes = set(dimension.dataset_codes)
    supported_provider_codes = {mapping.provider_code for mapping in dimension.provider_mappings}
    dataset_selections = [
        selection
        for selection in selections
        if selection.dataset in dataset_codes
        and selection.is_enabled
        and selection.provider_code in supported_provider_codes
    ]
    dataset_selections.sort(key=lambda selection: (selection.priority, selection.provider_code))
    sources: list[DataDimensionSourceRead] = []
    seen_codes: set[str] = set()
    for index, selection in enumerate(dataset_selections):
        if selection.provider_code in seen_codes:
            continue
        role = selection.purpose or ("primary" if index == 0 else "fallback")
        sources.append(
            build_dimension_source(
                selection.provider_code,
                role=role,
                configured=True,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
            )
        )
        seen_codes.add(selection.provider_code)

    for mapping in dimension.provider_mappings:
        provider_code = mapping.provider_code
        if provider_code in seen_codes:
            continue
        sources.append(
            build_dimension_source(
                provider_code,
                role="recommended",
                configured=False,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
            )
        )
        seen_codes.add(provider_code)
    return sources


def build_dimension_source(
    provider_code: str,
    *,
    role: str,
    configured: bool,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
) -> DataDimensionSourceRead:
    health = health_by_provider.get(provider_code)
    return DataDimensionSourceRead(
        code=provider_code,
        name=provider_name(provider_by_code, provider_code) or provider_code,
        role=role,
        configured=configured,
        health_status=health.status if health else None,
    )


def provider_name(
    provider_by_code: dict[str, DataProviderRecord],
    provider_code: str | None,
) -> str | None:
    if provider_code is None:
        return None
    provider = provider_by_code.get(provider_code)
    if provider is not None:
        return provider.name
    catalog_provider = PROVIDER_CATALOG_BY_CODE.get(provider_code)
    return catalog_provider.name if catalog_provider else provider_code


def resolve_dataset_status(
    *,
    primary_selection: DataSourceSelection | None,
    primary_provider: DataProviderRecord | None,
    primary_health: DataProviderHealth | None,
    latest_job: DataJob | None,
    freshness: DatasetFreshness,
    open_issues: list[DataQualityIssue],
) -> tuple[str, str]:
    if primary_selection is None:
        return "not_configured", "尚未选择主数据源。"
    if primary_provider is None:
        return "blocked", "主数据源尚未注册。"
    if not primary_provider.is_active:
        return "blocked", "主数据源已停用。"
    if (
        primary_provider.code == "tushare"
        and primary_health is None
        and not provider_has_saved_tushare_token(primary_provider)
        and not get_settings().tushare_token
    ):
        return "blocked", "TuShare Token 未配置，请先在数据源管理中保存。"
    if primary_health and primary_health.status.upper() in {"FAILED", "ERROR", "DOWN"}:
        return (
            "failed",
            primary_health.failure_reason or primary_health.message or "主数据源不可用。",
        )
    if latest_job and latest_job.status == "running":
        return "syncing", "数据同步正在执行。"
    if latest_job and latest_job.status == "failed":
        return "failed", latest_job.error_message or "最近一次同步失败。"
    severities = {issue.severity.lower() for issue in open_issues}
    if "critical" in severities or "error" in severities:
        return "failed", "存在待处理严重质量问题。"
    if severities:
        return "degraded", "存在待处理质量问题。"
    if freshness.status == "stale":
        return "stale", freshness.reason
    if primary_health and primary_health.status.upper() in {"DEGRADED", "STALE", "WARNING"}:
        return (
            "degraded",
            primary_health.failure_reason or primary_health.message or "数据源需要关注。",
        )
    if freshness.status == "unknown":
        return (
            "degraded",
            "主数据源已配置，但暂无成功同步记录，请先执行首次同步。",
        )
    return "ready", "同步数据已就绪。"


def resolve_dataset_freshness(
    dataset_code: str,
    latest_success_job: DataJob | None,
) -> DatasetFreshness:
    sla_hours = DATASET_SLA_HOURS.get(dataset_code)
    if sla_hours is None:
        return DatasetFreshness(
            status="not_tracked",
            reason="当前数据项未配置 SLA。",
            sla_hours=None,
            stale_after_at=None,
        )
    if latest_success_job is None or latest_success_job.finished_at is None:
        return DatasetFreshness(
            status="unknown",
            reason="暂无成功同步记录。",
            sla_hours=sla_hours,
            stale_after_at=None,
        )

    stale_after_at = latest_success_job.finished_at + timedelta(hours=sla_hours)
    current_time = comparable_datetime(now_china(), stale_after_at)
    if current_time > stale_after_at:
        return DatasetFreshness(
            status="stale",
            reason=f"最近成功同步已超过 {sla_hours} 小时 SLA。",
            sla_hours=sla_hours,
            stale_after_at=stale_after_at,
        )
    return DatasetFreshness(
        status="fresh",
        reason=f"最近成功同步在 {sla_hours} 小时 SLA 内。",
        sla_hours=sla_hours,
        stale_after_at=stale_after_at,
    )


def comparable_datetime(left: datetime, right: datetime) -> datetime:
    if left.tzinfo is not None and right.tzinfo is None:
        return left.replace(tzinfo=None)
    if left.tzinfo is None and right.tzinfo is not None:
        return left.replace(tzinfo=right.tzinfo)
    return left


def worst_quality_severity(issues: list[DataQualityIssue]) -> str | None:
    priority = {"critical": 0, "error": 1, "warning": 2, "info": 3}
    severities = {issue.severity.lower() for issue in issues}
    if not severities:
        return None
    return min(severities, key=lambda severity: priority.get(severity, 99))


def latest_data_marker(job: DataJob | None) -> str | None:
    if job is None:
        return None
    for key in ("end", "trade_date", "date", "period_end"):
        value = job.params.get(key)
        if isinstance(value, str) and value:
            return value
    if job.finished_at is not None:
        return job.finished_at.date().isoformat()
    return None


@router.get(
    "/providers",
    response_model=list[DataProviderWithHealthRead],
    summary="列出数据源",
    description="返回数据源注册信息和最近一次健康检查结果。",
)
def list_data_providers(
    current_user: CurrentUser,
    db: DbSession,
    enabled: bool | None = None,
) -> list[DataProviderWithHealthRead]:
    statement = (
        select(DataProviderRecord)
        .where(DataProviderRecord.code.in_(SUPPORTED_PROVIDER_CODES))
        .order_by(DataProviderRecord.code)
    )
    if enabled is not None:
        statement = statement.where(DataProviderRecord.is_active.is_(enabled))
    providers = list(db.scalars(statement))
    health_by_provider = {
        health.provider_code: health for health in db.scalars(select(DataProviderHealth)).all()
    }
    return [
        build_provider_read(provider, health_by_provider.get(provider.code))
        for provider in providers
    ]


@router.put(
    "/providers/{code}/config",
    response_model=DataProviderWithHealthRead,
    summary="保存数据源字段配置",
    description="创建或更新数据源注册信息、启用状态和连接字段配置。",
)
def put_provider_config(
    code: str,
    payload: DataProviderConfigUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderWithHealthRead:
    if code not in PROVIDER_CATALOG_BY_CODE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")
    provider = ensure_provider_record_from_catalog(db, code)
    default_name, default_type = get_provider_display_defaults(code)
    provider.name = payload.name or provider.name or default_name
    provider.provider_type = payload.provider_type or provider.provider_type or default_type
    provider.is_active = payload.is_active
    provider.config = build_provider_config(code, provider.config, payload.config)
    health = run_provider_health_check(db, provider=provider)
    db.commit()
    db.refresh(provider)
    db.refresh(health)
    return build_provider_read(provider, health)


def build_provider_config(
    code: str,
    current_config: dict[str, object] | None,
    payload_config: dict[str, object],
) -> dict[str, object]:
    base_config = {
        **default_config_from_catalog(code),
        **filter_provider_config_fields(code, current_config or {}),
    }
    incoming_config = filter_provider_config_fields(code, payload_config)
    if (
        code == "tushare"
        and incoming_config.get("api_token") == ""
        and base_config.get("api_token")
    ):
        incoming_config.pop("api_token")
    return initialize_dynamic_provider_config(code, {**base_config, **incoming_config})


def filter_provider_config_fields(
    code: str,
    config: dict[str, object],
) -> dict[str, object]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return dict(config)
    allowed_keys = {field.key for field in catalog_item.config_schema}
    return {key: value for key, value in config.items() if key in allowed_keys}


@router.post(
    "/providers/health-checks",
    response_model=list[DataProviderHealthRead],
    summary="批量执行数据源健康检查",
    description="按数据源目录注册缺失 provider，并依次执行轻量健康检查。",
)
def post_all_provider_health_checks(
    current_user: CurrentUser,
    db: DbSession,
) -> list[DataProviderHealthRead]:
    health_checks: list[DataProviderHealth] = []
    for catalog_provider in PROVIDER_CATALOG:
        provider = ensure_provider_record_from_catalog(db, catalog_provider.code)
        health_checks.append(run_provider_health_check(db, provider=provider))

    db.commit()
    for health in health_checks:
        db.refresh(health)
    return [DataProviderHealthRead.model_validate(health) for health in health_checks]


@router.post(
    "/providers/{code}/health-check",
    response_model=DataProviderHealthRead,
    summary="执行数据源健康检查",
    description="对已注册数据源执行轻量健康检查并保存结果。",
)
def post_provider_health_check(
    code: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderHealthRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is None:
        if code not in PROVIDER_CATALOG_BY_CODE:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")
        provider = ensure_provider_record_from_catalog(db, code)

    health = run_provider_health_check(db, provider=provider)
    db.commit()
    db.refresh(health)
    return DataProviderHealthRead.model_validate(health)


@router.get(
    "/jobs",
    response_model=list[DataJobRead],
    summary="列出数据任务",
    description="返回 DataHub 任务，可按状态、同步数据和数据源筛选。",
)
def list_data_jobs(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    limit: Limit = 100,
) -> list[DataJob]:
    statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit)
    if provider_code is not None:
        statement = statement.where(DataJob.provider_code == provider_code)
    if dataset is not None:
        statement = statement.where(DataJob.dataset == dataset)
    if status_filter is not None:
        statement = statement.where(DataJob.status == status_filter)
    return list(db.scalars(statement))


def build_data_job_workbench_conditions(
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if provider_code:
        conditions.append(DataJob.provider_code == provider_code)
    if dataset:
        conditions.append(DataJob.dataset == dataset)
    if status_filter:
        conditions.append(DataJob.status == status_filter)
    if job_type:
        conditions.append(DataJob.job_type == job_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                DataJob.job_code.ilike(pattern),
                DataJob.dataset.ilike(pattern),
                DataJob.provider_code.ilike(pattern),
                DataJob.error_message.ilike(pattern),
            )
        )
    return conditions


@router.get(
    "/jobs/workbench",
    response_model=DataJobWorkbenchRead,
    summary="查看数据任务运行工作台",
    description="返回可分页任务、过滤后总数和当前过滤范围内的运行摘要。",
)
def list_data_job_workbench(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    job_type: str | None = None,
    search: str | None = None,
    limit: WorkbenchLimit = 50,
    offset: Offset = 0,
) -> DataJobWorkbenchRead:
    conditions = build_data_job_workbench_conditions(
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        job_type=job_type,
        search=search,
    )

    total_statement = select(func.count(DataJob.id))
    items_statement = (
        select(DataJob).order_by(DataJob.created_at.desc()).limit(limit).offset(offset)
    )
    if conditions:
        total_statement = total_statement.where(*conditions)
        items_statement = items_statement.where(*conditions)

    total = db.scalar(total_statement) or 0
    items = list(db.scalars(items_statement))

    summary_statement = select(
        func.coalesce(
            func.sum(case((DataJob.status.in_(("running", "syncing")), 1), else_=0)),
            0,
        ).label("running_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "failed", 1), else_=0)),
            0,
        ).label("failed_count"),
        func.coalesce(
            func.sum(case((DataJob.status.in_(("queued", "pending")), 1), else_=0)),
            0,
        ).label("queued_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "completed", 1), else_=0)),
            0,
        ).label("completed_count"),
        func.max(case((DataJob.status == "completed", DataJob.finished_at), else_=None)).label(
            "latest_success_at"
        ),
    )
    if conditions:
        summary_statement = summary_statement.where(*conditions)
    summary_row = db.execute(summary_statement).one()._mapping

    return DataJobWorkbenchRead(
        items=[DataJobRead.model_validate(item) for item in items],
        total=total,
        summary=DataJobSummaryRead(
            running_count=int(summary_row["running_count"] or 0),
            failed_count=int(summary_row["failed_count"] or 0),
            queued_count=int(summary_row["queued_count"] or 0),
            completed_count=int(summary_row["completed_count"] or 0),
            latest_success_at=cast(datetime | None, summary_row["latest_success_at"]),
        ),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/bootstrap/ashare",
    response_model=AshareBootstrapStatusRead,
    summary="查看 A 股启动数据引导状态",
    description="返回 TuShare 配置状态、provider 注册状态和 A 股基础数据同步步骤。",
)
def get_ashare_bootstrap_status(
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
) -> AshareBootstrapStatusRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    runtime_config = resolve_tushare_runtime_config(runtime_config, provider)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    return build_ashare_bootstrap_status(
        db,
        runtime_config=runtime_config,
        provider=provider,
        health=health,
    )


@router.post(
    "/bootstrap/ashare/run",
    response_model=AshareBootstrapRunRead,
    summary="一键执行 A 股启动数据引导",
    description=(
        "按 provider 检查、证券主数据、交易日历、停复牌状态、日 K、"
        "复权因子、公司行动和基础财务顺序执行同步。"
    ),
)
def run_ashare_bootstrap(
    payload: AshareBootstrapRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> AshareBootstrapRunRead:
    provider = ensure_tushare_provider_record(db)
    runtime_config = resolve_tushare_runtime_config(runtime_config, provider)
    health = upsert_tushare_health(db, runtime_config=runtime_config)
    provider_step = AshareBootstrapStepRead(
        step_code="provider_check",
        label="Provider 检查",
        dataset=None,
        status="completed" if runtime_config.token_configured else "blocked",
        message=health.message,
    )
    if not runtime_config.token_configured:
        db.commit()
        return AshareBootstrapRunRead(
            provider_code=provider.code,
            tushare_token_configured=False,
            provider_health=DataProviderHealthRead.model_validate(health),
            steps=[provider_step, *build_pending_bootstrap_steps()],
        )

    daily_bar_provider, ashare_dataset_provider = resolve_execute_now_providers(
        provider,
        daily_bar_provider=daily_bar_provider,
        ashare_dataset_provider=ashare_dataset_provider,
    )
    steps: list[AshareBootstrapStepRead] = [provider_step]
    for run_payload in build_bootstrap_job_payloads(payload):
        result = run_execute_now_job(
            db,
            payload=run_payload,
            user_id=current_user.id,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        steps.append(
            AshareBootstrapStepRead(
                step_code=run_payload.dataset,
                label=label_for_bootstrap_step(run_payload.dataset),
                dataset=run_payload.dataset,
                status="completed",
                job_id=result.job_id,
                records_fetched=result.records_fetched,
                records_inserted=result.records_inserted,
                records_updated=result.records_updated,
            )
        )
    db.commit()
    db.refresh(health)
    return AshareBootstrapRunRead(
        provider_code=provider.code,
        tushare_token_configured=True,
        provider_health=DataProviderHealthRead.model_validate(health),
        steps=steps,
    )


def resolve_tushare_runtime_config(
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
) -> TushareRuntimeConfig:
    if provider is None or not provider_has_saved_tushare_token(provider):
        return runtime_config
    base_url = (provider.config or {}).get("base_url")
    configured_base_url = runtime_config.base_url
    if isinstance(base_url, str) and base_url.strip():
        configured_base_url = base_url.strip()
    return TushareRuntimeConfig(
        token_configured=True,
        base_url=configured_base_url,
    )


def build_ashare_bootstrap_status(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
    health: DataProviderHealth | None,
) -> AshareBootstrapStatusRead:
    return AshareBootstrapStatusRead(
        provider_code="tushare",
        provider_registered=provider is not None,
        provider_active=bool(provider and provider.is_active),
        provider_ready=bool(provider and provider.is_active and runtime_config.token_configured),
        tushare_token_configured=runtime_config.token_configured,
        tushare_base_url=runtime_config.base_url,
        provider_health=DataProviderHealthRead.model_validate(health) if health else None,
        steps=build_bootstrap_status_steps(
            db,
            provider=provider,
            runtime_config=runtime_config,
            health=health,
        ),
    )


def build_bootstrap_status_steps(
    db: Session,
    *,
    provider: DataProviderRecord | None,
    runtime_config: TushareRuntimeConfig,
    health: DataProviderHealth | None,
) -> list[AshareBootstrapStepRead]:
    steps: list[AshareBootstrapStepRead] = []
    for step_code, label, dataset in BOOTSTRAP_STEPS:
        if dataset is None:
            if provider is None or not provider.is_active:
                provider_status = "pending"
                message = "等待注册并启用 TuShare provider。"
            elif not runtime_config.token_configured:
                provider_status = "blocked"
                message = "TUSHARE_TOKEN 未配置。"
            else:
                provider_status = "completed"
                message = (
                    health.message if health and health.message else "TuShare provider 已就绪。"
                )
            steps.append(
                AshareBootstrapStepRead(
                    step_code=step_code,
                    label=label,
                    dataset=None,
                    status=provider_status,
                    message=message,
                )
            )
            continue
        latest_job = db.scalar(
            select(DataJob)
            .where(DataJob.provider_code == "tushare", DataJob.dataset == dataset)
            .order_by(DataJob.created_at.desc())
            .limit(1)
        )
        steps.append(step_from_latest_job(step_code=step_code, label=label, job=latest_job))
    return steps


def step_from_latest_job(
    *,
    step_code: str,
    label: str,
    job: DataJob | None,
) -> AshareBootstrapStepRead:
    if job is None:
        return AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=step_code,
            status="pending",
        )
    return AshareBootstrapStepRead(
        step_code=step_code,
        label=label,
        dataset=job.dataset,
        status=job.status,
        job_id=job.id,
        records_fetched=job.records_fetched,
        records_inserted=job.records_inserted,
        records_updated=job.records_updated,
        message=job.error_message,
    )


def build_pending_bootstrap_steps() -> list[AshareBootstrapStepRead]:
    return [
        AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=dataset,
            status="blocked",
            message="等待 TUSHARE_TOKEN 配置。",
        )
        for step_code, label, dataset in BOOTSTRAP_STEPS[1:]
    ]


def build_bootstrap_job_payloads(
    payload: AshareBootstrapRunRequest,
) -> list[DataJobRunRequest]:
    symbols = payload.symbols
    date_params: dict[str, object] = {
        "start": payload.start.isoformat(),
        "end": payload.end.isoformat(),
    }
    trading_status_start = max(
        payload.start,
        payload.end - timedelta(days=6),
    )
    trading_status_date_params: dict[str, object] = {
        "start": trading_status_start.isoformat(),
        "end": payload.end.isoformat(),
    }
    return [
        DataJobRunRequest(
            job_code="bootstrap_cn_a_instruments_sync",
            provider_code="tushare",
            dataset="cn_a_instruments",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_trade_calendar_sync",
            provider_code="tushare",
            dataset="cn_a_trade_calendar",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_trading_statuses_sync",
            provider_code="tushare",
            dataset="cn_a_trading_statuses",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params=trading_status_date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_daily_bars_sync",
            provider_code="tushare",
            dataset="cn_a_daily_bars",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_adj_factors_sync",
            provider_code="tushare",
            dataset="cn_a_adj_factors",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_corporate_actions_sync",
            provider_code="tushare",
            dataset="cn_a_corporate_actions",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_finance_basic_sync",
            provider_code="tushare",
            dataset="cn_a_finance_basic",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
    ]


def label_for_bootstrap_step(dataset: str) -> str:
    for step_code, label, _dataset in BOOTSTRAP_STEPS:
        if step_code == dataset:
            return label
    return dataset


@router.post(
    "/jobs/run",
    response_model=DataJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="创建数据任务",
    description="创建一个等待执行的数据任务，后续由 worker 或 CLI 消费。",
)
def run_data_job(
    payload: DataJobRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> DataJobRead:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == payload.provider_code)
    )
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")
    if not provider.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="数据源未启用。")

    if payload.execute_now:
        if payload.provider_code not in {"akshare", "tushare"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="当前只支持立即执行 tushare 或 akshare A 股数据任务。",
            )
        daily_bar_provider, ashare_dataset_provider = resolve_execute_now_providers(
            provider,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        run_result = run_execute_now_job(
            db,
            payload=payload,
            user_id=current_user.id,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        return load_executed_job(db, run_result.job_id)

    queued_params, queued_lineage = build_queued_job_params_and_lineage(
        payload,
        created_by=current_user.id,
    )
    job = DataJob(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market,
        symbols=payload.symbols,
        job_type=payload.job_type,
        status="queued",
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=queued_params,
        lineage=queued_lineage,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return DataJobRead.model_validate(job)


def build_queued_job_params_and_lineage(
    payload: DataJobRunRequest,
    *,
    created_by: str,
) -> tuple[dict[str, object], dict[str, object]]:
    params = dict(payload.params)
    lineage: dict[str, object] = {"created_by": created_by}
    if payload.job_type != "raw_fetch":
        return params, lineage

    provider_apis = provider_apis_for_raw_payload(payload)
    if provider_apis:
        lineage["provider_api"] = provider_apis[0]
        lineage["provider_apis"] = provider_apis
    first_symbol = payload.symbols[0] if payload.symbols else None
    if first_symbol:
        apply_symbol_params(
            params,
            dataset=payload.dataset,
            provider_code=payload.provider_code,
            provider_api=provider_apis[0] if provider_apis else None,
            symbol=first_symbol,
        )
    lineage["provider_params_source"] = "derived_from_job_payload"
    return params, lineage


def provider_apis_for_raw_payload(payload: DataJobRunRequest) -> list[str]:
    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY.get(payload.dataset)
    provider_api_names = adapter.provider_apis.get(payload.provider_code) if adapter else None
    if not provider_api_names:
        return []
    return [api for api in provider_api_names.split("/") if api]


def apply_symbol_params(
    params: dict[str, object],
    *,
    dataset: str,
    provider_code: str,
    provider_api: str | None,
    symbol: str,
) -> None:
    if provider_code == "tushare":
        if dataset in {"cn_index_daily_bars", "cn_index_weights"}:
            params.setdefault("index_code", normalize_provider_symbol(symbol, keep_suffix=True))
            return
        if dataset == "cn_etf_tracking_index":
            params.setdefault("ts_code", normalize_provider_symbol(symbol, keep_suffix=True))
            return
        if dataset == "cn_sw_industry_membership":
            params.setdefault("ts_code", normalize_provider_symbol(symbol, keep_suffix=True))
            return
        if dataset.startswith("cn_a_") or dataset in {
            "cn_stock_announcements",
            "cn_a_money_flow",
            "cn_a_dragon_tiger",
            "cn_a_block_trades",
        }:
            params.setdefault("ts_code", normalize_provider_symbol(symbol, keep_suffix=True))
        return

    if provider_code == "akshare" and provider_api in {
        "index_zh_a_hist",
        "stock_news_em",
        "stock_notice_report",
        "stock_zh_a_hist",
        "stock_zh_a_daily",
        "stock_financial_analysis_indicator",
    }:
        params.setdefault("symbol", normalize_provider_symbol(symbol, keep_suffix=False))


def normalize_provider_symbol(symbol: str, *, keep_suffix: bool) -> str:
    normalized = symbol.strip().upper()
    if keep_suffix:
        return normalized
    return normalized.split(".", maxsplit=1)[0]


def resolve_execute_now_providers(
    provider: DataProviderRecord,
    *,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> tuple[DailyBarFetcher, AshareDatasetFetcher]:
    if provider.code == "tushare" and not provider_has_saved_tushare_token(provider):
        return daily_bar_provider, ashare_dataset_provider

    provider_client = build_provider_client(provider)
    if provider_client is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前数据源暂无可执行适配器。",
        )
    return cast(DailyBarFetcher, provider_client), cast(AshareDatasetFetcher, provider_client)


def provider_has_saved_tushare_token(provider: DataProviderRecord) -> bool:
    if provider.code != "tushare":
        return False
    token = (provider.config or {}).get("api_token")
    return isinstance(token, str) and bool(token.strip())


def parse_data_job_date_param(params: dict[str, object], key: str) -> date:
    value = params.get(key)
    if not isinstance(value, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        ) from exc


def run_async_daily_bar_job(
    db: Session,
    *,
    request: DailyBarDataJobRequest,
    provider: DailyBarFetcher,
) -> DailyBarDataJobResult:
    import asyncio

    return asyncio.run(run_daily_bar_data_job(db, request=request, provider=provider))


def run_execute_now_job(
    db: Session,
    *,
    payload: DataJobRunRequest,
    user_id: str | None,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> DailyBarDataJobResult | AshareDatasetJobResult | TradingStatusDataJobResult:
    tushare_only_datasets = {
        "cn_a_corporate_actions",
        "cn_a_trading_statuses",
    }
    if payload.dataset in tushare_only_datasets and payload.provider_code != "tushare":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A 股公司行动与停复牌状态当前仅支持通过 TuShare Pro 立即同步。",
        )
    if payload.dataset == "cn_a_daily_bars":
        start = parse_data_job_date_param(payload.params, "start")
        end = parse_data_job_date_param(payload.params, "end")
        run_result = run_async_daily_bar_job(
            db,
            request=DailyBarDataJobRequest(
                job_code=payload.job_code,
                provider_code=payload.provider_code,
                market=payload.market or "CN_A",
                symbols=payload.symbols,
                start=start,
                end=end,
            ),
            provider=daily_bar_provider,
        )
        db.commit()
        return run_result

    if payload.dataset == TRADING_STATUS_DATASET_CODE:
        start = parse_data_job_date_param(payload.params, "start")
        end = parse_data_job_date_param(payload.params, "end")
        try:
            import asyncio

            trading_status_result = asyncio.run(
                run_trading_status_data_job(
                    db,
                    request=TradingStatusDataJobRequest(
                        user_id=user_id,
                        job_code=payload.job_code,
                        start=start,
                        end=end,
                    ),
                    provider=cast(TradingStatusFetcher, ashare_dataset_provider),
                )
            )
        except TradingStatusDataJobError as exc:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": str(exc),
                    "job_id": exc.job_id,
                },
            ) from exc
        db.commit()
        return trading_status_result

    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
        "cn_a_finance_basic",
    }
    if payload.dataset not in supported_datasets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前只支持立即执行 A 股 DataHub 数据任务。",
        )

    request = AshareDatasetJobRequest(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market or "CN_A",
        symbols=payload.symbols,
        start=parse_optional_data_job_date_param(payload.params, "start"),
        end=parse_optional_data_job_date_param(payload.params, "end"),
    )
    try:
        import asyncio

        ashare_run_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=ashare_dataset_provider,
            )
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    db.commit()
    return ashare_run_result


def parse_optional_data_job_date_param(params: dict[str, object], key: str) -> date | None:
    if key not in params:
        return None
    return parse_data_job_date_param(params, key)


def load_executed_job(db: Session, job_id: str) -> DataJobRead:
    job = db.get(DataJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="数据任务执行后未找到任务记录。",
        )
    db.refresh(job)
    return DataJobRead.model_validate(job)


@router.get(
    "/quality/issues",
    response_model=list[DataQualityIssueRead],
    summary="列出数据质量问题",
    description="返回 DataHub 质量问题，可按状态、严重级别、同步数据和证券筛选。",
)
def list_quality_issues(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    symbol: str | None = None,
    limit: Limit = 100,
) -> list[DataQualityIssue]:
    statement = select(DataQualityIssue).order_by(DataQualityIssue.created_at.desc()).limit(limit)
    if status_filter is not None:
        statement = statement.where(DataQualityIssue.status == status_filter)
    if severity is not None:
        statement = statement.where(DataQualityIssue.severity == severity)
    if dataset is not None:
        statement = statement.where(DataQualityIssue.dataset == dataset)
    if symbol is not None:
        statement = statement.where(DataQualityIssue.symbol == symbol)
    return list(db.scalars(statement))


@router.post(
    "/quality/issues/{issue_id}/resolve",
    response_model=DataQualityIssueRead,
    summary="解决数据质量问题",
    description="将数据质量问题标记为已解决，并记录处理人和处理时间。",
)
def resolve_quality_issue(
    issue_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataQualityIssueRead:
    issue = db.get(DataQualityIssue, issue_id)
    if issue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据质量问题。")
    issue.status = "RESOLVED"
    issue.resolved_by = current_user.id
    issue.resolved_at = now_china()
    db.commit()
    db.refresh(issue)
    return DataQualityIssueRead.model_validate(issue)


@router.get(
    "/items/{data_item_code}/records",
    response_model=DataItemRecordListRead,
    summary="查询通用数据项记录",
    description=(
        "查询通用数据项的不可变标准化版本，返回生效、市场已知和系统入库时间，"
        "支持按数据源和通用 key 过滤。"
    ),
)
def list_data_item_records(
    data_item_code: str,
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    key: Annotated[list[str] | None, Query()] = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> DataItemRecordListRead:
    statement = (
        select(DataItemRecord)
        .where(DataItemRecord.data_item_code == data_item_code)
        .order_by(
            DataItemRecord.known_at.desc(),
            DataItemRecord.ingested_at.desc(),
            DataItemRecord.created_at.desc(),
        )
    )
    if provider_code is not None:
        statement = statement.where(DataItemRecord.provider_code == provider_code)

    key_filters = parse_data_item_key_filters(key or [])
    matched = [
        record
        for record in db.scalars(statement)
        if data_item_record_matches_key_filters(record, key_filters)
    ]
    paged = matched[offset : offset + limit]
    return DataItemRecordListRead(
        items=[DataItemRecordRead.model_validate(record) for record in paged],
        total=len(matched),
        limit=limit,
        offset=offset,
    )


def parse_data_item_key_filters(raw_filters: list[str]) -> dict[str, str]:
    filters: dict[str, str] = {}
    for raw_filter in raw_filters:
        if "=" not in raw_filter:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="key 参数格式应为 field=value。",
            )
        field, value = raw_filter.split("=", maxsplit=1)
        field = field.strip()
        if not field:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="key 参数字段名不能为空。",
            )
        filters[field] = value.strip()
    return filters


def data_item_record_matches_key_filters(
    record: DataItemRecord,
    key_filters: dict[str, str],
) -> bool:
    return all(
        str(record.record_key.get(field, "")) == value for field, value in key_filters.items()
    )


@router.get(
    "/lineage",
    response_model=list[DataLineageEventRead],
    summary="列出数据血缘事件",
    description="返回 DataHub 数据血缘记录，可按同步数据、数据源和目标表筛选。",
)
def list_lineage_events(
    current_user: CurrentUser,
    db: DbSession,
    dataset: str | None = None,
    source_provider: str | None = None,
    target_table: str | None = None,
    limit: Limit = 100,
) -> list[DataLineageEvent]:
    statement = select(DataLineageEvent).order_by(DataLineageEvent.created_at.desc()).limit(limit)
    if dataset is not None:
        statement = statement.where(DataLineageEvent.dataset == dataset)
    if source_provider is not None:
        statement = statement.where(DataLineageEvent.source_provider == source_provider)
    if target_table is not None:
        statement = statement.where(DataLineageEvent.target_table == target_table)
    return list(db.scalars(statement))
