from dataclasses import dataclass

from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY
from app.datahub.catalog.stock_research import (
    STOCK_RESEARCH_DATA_ITEM_SPECS,
    STOCK_RESEARCH_PROVIDER_API_SPECS,
    DataItemSpec,
)
from app.schemas.datahub import (
    DataDatasetCatalogItemRead,
    DataDimensionProviderMappingRead,
    DataDimensionSchemaFieldRead,
    DataProviderCapabilityRead,
    DataProviderCatalogFieldRead,
    DataProviderCatalogItemRead,
    DataProviderRawApiRead,
)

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
DATA_PRODUCT_PIPELINE_CAPABILITY_NOTE = (
    "通过统一数据产品 Pipeline 异步执行 Raw 留存、标准化、质量门与 Snapshot 发布。"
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
        execution_mode="queued",
        notes=DATA_PRODUCT_PIPELINE_CAPABILITY_NOTE,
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
        execution_mode="queued",
        notes=DATA_PRODUCT_PIPELINE_CAPABILITY_NOTE,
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
