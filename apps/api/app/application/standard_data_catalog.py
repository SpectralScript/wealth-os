"""WealthOS 只读标准数据产品目录。

目录只描述平台稳定提供的数据契约。外部包、来源 API 与字段归属在这里固定，
调用方不能临时切换来源；持久化数据按对象和固定自然分区生成 L1/L2 Canonical Parquet，
并通过不可变 Snapshot 复现读取条件。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from app.application.managed_source_catalog import FUTU_CONNECTOR, MANAGED_SOURCE_CONNECTORS

StandardDataScalar = str | int | float | bool


@dataclass(frozen=True, slots=True)
class StandardDataValueOption:
    value: StandardDataScalar
    label: str
    description: str | None = None


@dataclass(frozen=True, slots=True)
class StandardDataField:
    name: str
    display_name: str
    type: str
    description: str
    nullable: bool = False
    unit: str | None = None
    format: str | None = None
    example: StandardDataScalar | None = None
    pattern: str | None = None
    allowed_values: tuple[StandardDataValueOption, ...] = ()
    filter_operators: tuple[Literal["eq", "in", "contains", "gte", "lte"], ...] = ()


@dataclass(frozen=True, slots=True)
class StandardDataSourceBinding:
    connector_code: str
    package_name: str
    api_name: str
    role: Literal["primary", "component"]
    description: str
    documentation_url: str
    provides_fields: tuple[str, ...]
    source_replica_asset_key: str | None = None


@dataclass(frozen=True, slots=True)
class StandardDataExpirationPolicy:
    mode: str
    duration_seconds: int | None = None
    cutoff_time: str | None = None
    timezone: str | None = None
    weekdays: tuple[int, ...] = ()
    day_of_month: int | None = None


@dataclass(frozen=True, slots=True)
class StandardDataUpdatePolicy:
    storage_mode: Literal["persisted", "managed_observation", "registered_document"]
    trigger: Literal["on_request_materialized", "on_request_observed", "on_import"]
    cadence: str
    description: str
    expiration_policy: StandardDataExpirationPolicy | None
    storage_scope: str | None
    requires_object_ids: bool
    object_id_parameter: str | None


@dataclass(frozen=True, slots=True)
class StandardDataStorageStrategy:
    """单个 L2 标准项的业务键、物理布局和查缺方式。"""

    shape: Literal[
        "small_snapshot",
        "append_timeseries",
        "mutable_series",
        "revisioned_facts",
        "effective_intervals",
        "small_revisioned_series",
        "document_index",
    ]
    write_mode: Literal["snapshot_replace", "upsert_by_primary_key", "append_revision"]
    load_mode: Literal[
        "snapshot_replace",
        "append_partition",
        "mutable_window",
        "revision_append",
    ]
    primary_key_fields: tuple[str, ...]
    entity_key_fields: tuple[str, ...]
    time_field: str | None
    partition_timezone: str
    partition_granularity: Literal["none", "month", "year"]
    coverage_mode: Literal["snapshot", "partition"]
    logical_partition_fields: tuple[str, ...]
    physical_partition_fields: tuple[str, ...]
    logical_partition_rule: str
    physical_partition_rule: str
    lookup_index_fields: tuple[str, ...]
    l1_request_scope: Literal[
        "global_snapshot",
        "market_snapshot",
        "entity_range",
        "series_range",
    ]
    duplicate_detection: str
    missing_range_rule: str


@dataclass(frozen=True, slots=True)
class StandardDataItem:
    code: str
    name: str
    description: str
    category_path: tuple[str, ...]
    grain: str
    primary_key: tuple[str, ...]
    fields: tuple[StandardDataField, ...]
    sources: tuple[StandardDataSourceBinding, ...]
    update_policy: StandardDataUpdatePolicy
    fusion_strategy: str
    converter_ref: str

    @property
    def query_time_field(self) -> str | None:
        return STANDARD_DATA_TIME_FIELDS.get(self.code)

    @property
    def storage_strategy(self) -> StandardDataStorageStrategy | None:
        return STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE.get(self.code)


@dataclass(frozen=True, slots=True)
class StandardDataSourceReference:
    """标准数据项对固定来源 API 的引用。"""

    item_code: str
    item_name: str


# 标准数据目录固定采用“数据对象 → 市场或范围 → 数据主题”三级分类。
# 分类名称面向使用者，不跟随某个外部数据源的菜单或接口名称变化。
STANDARD_DATA_CATEGORY_PATHS = MappingProxyType(
    {
        "stock.a_share.basic": ("股票", "A 股", "基础数据"),
        "stock.a_share.market": ("股票", "A 股", "行情数据"),
        "stock.a_share.valuation": ("股票", "A 股", "估值数据"),
        "stock.a_share.adjustment": ("股票", "A 股", "复权数据"),
        "stock.a_share.financial": ("股票", "A 股", "财务数据"),
        "stock.a_share.corporate_action": ("股票", "A 股", "公司行为"),
        "stock.a_share.industry": ("股票", "A 股", "行业分类"),
        "index.china.market": ("指数", "中国指数", "行情数据"),
        "index.china.constituent": ("指数", "中国指数", "成分与权重"),
        "fund.public.basic": ("基金", "公募基金", "基础数据"),
        "fund.public.market": ("基金", "公募基金", "行情数据"),
        "macro.china.indicator": ("宏观经济", "中国", "经济指标"),
        "rate.china.interbank": ("利率", "中国", "银行间利率"),
    }
)


def _category(key: str) -> tuple[str, ...]:
    """从统一分类表读取路径，避免目录项各自拼写分类名称。"""

    return STANDARD_DATA_CATEGORY_PATHS[key]


def _field(
    name: str,
    display_name: str,
    type_: str,
    description: str,
    *,
    nullable: bool = False,
    unit: str | None = None,
    format_: str | None = None,
    example: StandardDataScalar | None = None,
    pattern: str | None = None,
    allowed_values: tuple[StandardDataValueOption, ...] = (),
    filter_operators: tuple[Literal["eq", "in", "contains", "gte", "lte"], ...] | None = None,
) -> StandardDataField:
    inferred_format, inferred_example, inferred_pattern = _field_shape(name, type_)
    operators = filter_operators or _default_filter_operators(type_, allowed_values)
    return StandardDataField(
        name=name,
        display_name=display_name,
        type=type_,
        description=description,
        nullable=nullable,
        unit=unit,
        format=format_ or inferred_format,
        example=example if example is not None else inferred_example,
        pattern=pattern or inferred_pattern,
        allowed_values=allowed_values,
        filter_operators=operators,
    )


def _option(
    value: StandardDataScalar,
    label: str,
    description: str | None = None,
) -> StandardDataValueOption:
    return StandardDataValueOption(value=value, label=label, description=description)


def _field_shape(name: str, type_: str) -> tuple[str | None, StandardDataScalar | None, str | None]:
    if type_ == "date":
        return "YYYY-MM-DD", "2026-07-31", r"^\d{4}-\d{2}-\d{2}$"
    if type_ == "datetime":
        return (
            "RFC3339",
            "2026-07-31T15:00:00+08:00",
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$",
        )
    if type_ == "boolean":
        return "boolean", True, None
    if type_ == "integer":
        return "integer", 1000, None
    if type_ in {"decimal", "float"}:
        return "number", 10.25, None
    if name in {"ts_code", "index_code"}:
        return "证券代码.交易所后缀", "000001.SZ", r"^\d{6}\.(?:SH|SZ|BJ|OF)$"
    if name == "symbol":
        return "六位数字代码", "000001", r"^\d{6}$"
    if name == "industry_code":
        return "行业代码", "801010.SI", r"^[A-Za-z0-9._-]{1,32}$"
    if name.endswith("_code"):
        return "code", "example_code", r"^[A-Za-z0-9._:-]{1,96}$"
    return "text", "示例", None


def _default_filter_operators(
    type_: str,
    allowed_values: tuple[StandardDataValueOption, ...],
) -> tuple[Literal["eq", "in", "contains", "gte", "lte"], ...]:
    if allowed_values or type_ == "boolean":
        return ("eq", "in")
    if type_ in {"date", "datetime", "decimal", "float", "integer"}:
        return ("eq", "in", "gte", "lte")
    return ("eq", "in", "contains")


def _source(
    connector: str,
    package: str,
    api: str,
    role: Literal["primary", "component"],
    description: str,
    url: str,
    *fields: str,
    source_replica_asset_key: str | None = None,
) -> StandardDataSourceBinding:
    return StandardDataSourceBinding(
        connector,
        package,
        api,
        role,
        description,
        url,
        tuple(fields),
        source_replica_asset_key,
    )


def _duration_label(seconds: int) -> str:
    if seconds % 86_400 == 0:
        return f"{seconds // 86_400} 天"
    if seconds % 3_600 == 0:
        return f"{seconds // 3_600} 小时"
    return f"{seconds} 秒"


def _expire_after(seconds: int) -> StandardDataExpirationPolicy:
    return StandardDataExpirationPolicy(mode="duration", duration_seconds=seconds)


def _expire_daily(
    cutoff_time: str,
    *,
    weekdays: tuple[int, ...] = (1, 2, 3, 4, 5),
) -> StandardDataExpirationPolicy:
    return StandardDataExpirationPolicy(
        mode="daily_cutoff",
        cutoff_time=cutoff_time,
        timezone="Asia/Shanghai",
        weekdays=weekdays,
    )


def _expire_weekly(weekday: int, cutoff_time: str) -> StandardDataExpirationPolicy:
    return StandardDataExpirationPolicy(
        mode="weekly_cutoff",
        cutoff_time=cutoff_time,
        timezone="Asia/Shanghai",
        weekdays=(weekday,),
    )


def _expire_monthly(day_of_month: int, cutoff_time: str) -> StandardDataExpirationPolicy:
    return StandardDataExpirationPolicy(
        mode="monthly_cutoff",
        cutoff_time=cutoff_time,
        timezone="Asia/Shanghai",
        day_of_month=day_of_month,
    )


def _expiration_label(policy: StandardDataExpirationPolicy) -> str:
    if policy.mode == "duration":
        assert policy.duration_seconds is not None
        return f"写入后 {_duration_label(policy.duration_seconds)}"
    assert policy.cutoff_time is not None
    if policy.mode == "daily_cutoff":
        day_label = "每个工作日" if policy.weekdays == (1, 2, 3, 4, 5) else "每天"
        return f"{day_label} {policy.cutoff_time}"
    if policy.mode == "weekly_cutoff":
        weekday_labels = {
            1: "周一",
            2: "周二",
            3: "周三",
            4: "周四",
            5: "周五",
            6: "周六",
            7: "周日",
        }
        return f"每{weekday_labels[policy.weekdays[0]]} {policy.cutoff_time}"
    assert policy.day_of_month is not None
    return f"每月 {policy.day_of_month} 日 {policy.cutoff_time}"


def _stored(
    source_cadence: str,
    expiration_policy: StandardDataExpirationPolicy,
    *,
    storage_scope: str = "global",
    requires_object_ids: bool = False,
    object_id_parameter: str | None = None,
) -> StandardDataUpdatePolicy:
    scope_labels = {
        "global": "整项数据",
        "exchange": "交易所",
        "instrument": "证券",
        "index": "指数",
        "fund": "基金",
        "market": "市场",
        "series": "指标或期限",
    }
    expiration_label = _expiration_label(expiration_policy)
    scope_label = scope_labels[storage_scope]
    target = "指定对象" if requires_object_ids else scope_label
    return StandardDataUpdatePolicy(
        storage_mode="persisted",
        trigger="on_request_materialized",
        cadence=f"按需物化 · 有效至{expiration_label}",
        description=(
            f"调用时先按{scope_label}检查标准数据的 Parquet 分区；在{expiration_label} 前直接复用。"
            f"只有{target}的固定自然分区缺失或过期时，才从原始数据副本补齐标准数据；原始数据副本可调用"
            "外部 API，并按完整分区物化后裁剪返回。"
            f"外部来源通常按“{source_cadence}”产生新数据。"
        ),
        expiration_policy=expiration_policy,
        storage_scope=storage_scope,
        requires_object_ids=requires_object_ids,
        object_id_parameter=object_id_parameter,
    )


_KNOWN_FIELDS = (
    _field("known_at", "来源可知时间", "datetime", "该条信息在外部来源中最早可知的时间。"),
    _field("ingested_at", "平台入库时间", "datetime", "标准数据写入 Parquet 分区的时间。"),
)

_EXCHANGE_OPTIONS = (
    _option("SSE", "上海证券交易所"),
    _option("SZSE", "深圳证券交易所"),
    _option("BSE", "北京证券交易所"),
)
_LIST_STATUS_OPTIONS = (
    _option("L", "上市"),
    _option("P", "暂停上市"),
    _option("D", "退市"),
    _option("G", "过会待上市"),
)
_STATEMENT_TYPE_OPTIONS = (
    _option("income", "利润表"),
    _option("balance_sheet", "资产负债表"),
    _option("cash_flow", "现金流量表"),
)
_CORPORATE_ACTION_OPTIONS = (
    _option("cash_dividend", "现金分红"),
    _option("stock_dividend", "送股或转增"),
    _option("cash_and_stock_dividend", "现金分红并送转"),
)
_FUND_MARKET_OPTIONS = (
    _option("E", "场内基金"),
    _option("O", "场外基金"),
)
_FUND_STATUS_OPTIONS = (
    _option("L", "存续"),
    _option("I", "发行中"),
    _option("D", "终止"),
)
_INTEREST_TENOR_OPTIONS = tuple(
    _option(value, value)
    for value in ("隔夜", "1周", "2周", "1月", "3月", "6月", "9月", "1年", "5年")
)


STANDARD_DATA_ITEMS: tuple[StandardDataItem, ...] = (
    StandardDataItem(
        code="cn_a_instruments",
        name="A 股证券基本信息",
        description=(
            "统一股票代码、名称、交易所、上市状态和上市日期，是其他 A 股标准数据关联证券的基础。"
        ),
        category_path=_category("stock.a_share.basic"),
        grain="每个带交易所后缀的 A 股代码一行。",
        primary_key=("ts_code",),
        fields=(
            _field(
                "effective_date",
                "资料生效日期",
                "date",
                "本次证券基础资料在平台内开始生效的日期。",
            ),
            _field(
                "ts_code",
                "证券代码",
                "string",
                "量化接口常用的代码.市场格式，例如 000001.SZ、600000.SH。",
            ),
            _field("symbol", "纯数字代码", "string", "不含交易所后缀的六位证券代码。"),
            _field("name", "证券简称", "string", "当前证券简称。"),
            _field(
                "exchange",
                "交易所",
                "string",
                "证券上市交易所。",
                format_="exchange-code",
                example="SSE",
                allowed_values=_EXCHANGE_OPTIONS,
            ),
            _field("market", "市场板块", "string", "主板、创业板、科创板等。", nullable=True),
            _field(
                "list_status",
                "上市状态",
                "string",
                "证券当前上市状态代码。",
                example="L",
                allowed_values=_LIST_STATUS_OPTIONS,
            ),
            _field("list_date", "上市日期", "date", "首次上市交易日期。", nullable=True),
            _field("delist_date", "退市日期", "date", "退市日期；仍上市时为空。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "stock_basic",
                "primary",
                "提供交易所、板块、上市状态与上市日期等完整基础资料。",
                "https://tushare.pro/document/2?doc_id=25",
                "ts_code",
                "symbol",
                "name",
                "exchange",
                "market",
                "list_status",
                "list_date",
                "delist_date",
            ),
        ),
        update_policy=_stored(
            "证券上市、退市或资料变化时",
            _expire_after(604_800),
        ),
        fusion_strategy="单一固定来源；全部字段由 TuShare stock_basic 提供。",
        converter_ref="cn_a_instruments_v2",
    ),
    StandardDataItem(
        code="cn_a_trade_calendar",
        name="A 股交易日历",
        description="说明每个自然日是否开市，并给出相邻交易日，用于调度任务和对齐行情。",
        category_path=_category("stock.a_share.basic"),
        grain="每个交易所、每个自然日一行。",
        primary_key=("exchange", "calendar_date"),
        fields=(
            _field(
                "exchange",
                "交易所",
                "string",
                "交易日历所属交易所。",
                format_="exchange-code",
                example="SSE",
                allowed_values=_EXCHANGE_OPTIONS,
            ),
            _field("calendar_date", "日期", "date", "自然日。"),
            _field("is_open", "是否开市", "boolean", "当天是否为正常交易日。"),
            _field(
                "previous_open_date", "上一交易日", "date", "当天之前最近的交易日。", nullable=True
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "trade_cal",
                "primary",
                "提供各交易所的开闭市日历和上一交易日。",
                "https://tushare.pro/document/2?doc_id=26",
                "exchange",
                "calendar_date",
                "is_open",
                "previous_open_date",
            ),
        ),
        update_policy=_stored(
            "交易日历发布或调整时",
            _expire_monthly(1, "07:00"),
            storage_scope="exchange",
            requires_object_ids=True,
            object_id_parameter="exchange",
        ),
        fusion_strategy="单一权威来源；按交易所分区写入并检查日期连续性。",
        converter_ref="cn_a_trade_calendar_v1",
    ),
    StandardDataItem(
        code="cn_a_daily_bars",
        name="A 股日行情",
        description="提供未复权开盘、最高、最低、收盘、成交量和成交额，是中低频回测的主要行情输入。",
        category_path=_category("stock.a_share.market"),
        grain="每只证券、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("trade_date", "交易日期", "date", "行情所属交易日。"),
            _field("open", "开盘价", "decimal", "当日开盘价。", unit="元"),
            _field("high", "最高价", "decimal", "当日最高价。", unit="元"),
            _field("low", "最低价", "decimal", "当日最低价。", unit="元"),
            _field("close", "收盘价", "decimal", "当日收盘价。", unit="元"),
            _field("volume", "成交量", "integer", "当日成交股数。", unit="股"),
            _field("amount", "成交额", "decimal", "当日成交金额。", unit="元"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "daily",
                "primary",
                "主行情来源，固定提供 OHLC、成交量和成交额。",
                "https://tushare.pro/document/2?doc_id=27",
                "ts_code",
                "trade_date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("18:30"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；全部日行情字段由 TuShare daily 提供。",
        converter_ref="cn_a_daily_bars_v2",
    ),
    StandardDataItem(
        code="cn_a_daily_valuation",
        name="A 股每日估值与交易指标",
        description="提供市值、换手率、市盈率、市净率和股息率，便于估值、规模和流动性选股。",
        category_path=_category("stock.a_share.valuation"),
        grain="每只证券、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("trade_date", "交易日期", "date", "指标所属交易日。"),
            _field(
                "close", "收盘价", "decimal", "每日指标使用的收盘价。", nullable=True, unit="元"
            ),
            _field(
                "turnover_rate", "换手率", "float", "流通股本口径换手率。", nullable=True, unit="%"
            ),
            _field(
                "turnover_rate_free",
                "自由流通换手率",
                "float",
                "自由流通股本口径换手率。",
                nullable=True,
                unit="%",
            ),
            _field(
                "volume_ratio", "量比", "float", "当日成交量相对近期均量的比值。", nullable=True
            ),
            _field("pe", "市盈率", "float", "总市值除以最近年度净利润。", nullable=True),
            _field(
                "pe_ttm", "滚动市盈率", "float", "总市值除以最近十二个月净利润。", nullable=True
            ),
            _field("pb", "市净率", "float", "总市值除以净资产。", nullable=True),
            _field("ps", "市销率", "float", "总市值除以最近年度营业收入。", nullable=True),
            _field(
                "ps_ttm", "滚动市销率", "float", "总市值除以最近十二个月营业收入。", nullable=True
            ),
            _field(
                "dv_ratio", "股息率", "float", "最近年度现金分红收益率。", nullable=True, unit="%"
            ),
            _field(
                "dv_ttm",
                "滚动股息率",
                "float",
                "最近十二个月现金分红收益率。",
                nullable=True,
                unit="%",
            ),
            _field(
                "total_share",
                "总股本",
                "decimal",
                "总股本，已从万股换算为股。",
                nullable=True,
                unit="股",
            ),
            _field(
                "float_share",
                "流通股本",
                "decimal",
                "流通股本，已从万股换算为股。",
                nullable=True,
                unit="股",
            ),
            _field(
                "free_share",
                "自由流通股本",
                "decimal",
                "自由流通股本，已从万股换算为股。",
                nullable=True,
                unit="股",
            ),
            _field("total_mv", "总市值", "decimal", "总股本对应市值。", nullable=True, unit="元"),
            _field(
                "circ_mv", "流通市值", "decimal", "流通股本对应市值。", nullable=True, unit="元"
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "daily_basic",
                "primary",
                "固定提供估值、市值、换手率和股息率字段。",
                "https://tushare.pro/document/2?doc_id=32",
                "ts_code",
                "trade_date",
                "close",
                "turnover_rate",
                "turnover_rate_free",
                "volume_ratio",
                "pe",
                "pe_ttm",
                "pb",
                "ps",
                "ps_ttm",
                "dv_ratio",
                "dv_ttm",
                "total_share",
                "float_share",
                "free_share",
                "total_mv",
                "circ_mv",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("18:45"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；市值由万元换算为元，股本由万股换算为股。",
        converter_ref="cn_a_daily_valuation_v3",
    ),
    StandardDataItem(
        code="cn_a_name_history",
        name="A 股证券名称与风险警示历史",
        description="保存证券简称的历史有效区间，并从 ST、*ST 名称识别可回溯的风险警示状态。",
        category_path=_category("stock.a_share.basic"),
        grain="每只证券、每段名称有效区间一行。",
        primary_key=("ts_code", "valid_from", "name"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("name", "证券简称", "string", "该有效区间内使用的证券简称。"),
            _field("valid_from", "有效开始日期", "date", "证券简称开始生效的日期。"),
            _field("valid_to", "有效结束日期", "date", "证券简称结束生效的日期。", nullable=True),
            _field("announcement_date", "公告日期", "date", "名称变更公告日期。", nullable=True),
            _field(
                "change_reason", "变更原因", "string", "来源披露的名称变更原因。", nullable=True
            ),
            _field("is_risk_warning", "风险警示", "boolean", "证券简称是否包含 ST 或 *ST 标识。"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "namechange",
                "primary",
                "提供证券历史名称及有效区间。",
                "https://tushare.pro/document/2?doc_id=100",
                "ts_code",
                "name",
                "valid_from",
                "valid_to",
                "announcement_date",
                "change_reason",
            ),
        ),
        update_policy=_stored(
            "证券名称或风险警示状态变化时",
            _expire_daily("20:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；风险警示只由来源名称按有效区间确定，不用当前名称回填历史。",
        converter_ref="cn_a_name_history_v2",
    ),
    StandardDataItem(
        code="cn_a_suspensions",
        name="A 股每日停复牌",
        description="保存每日停牌、复牌及日内停牌时段，用于构造可交易状态和阻断不可成交样本。",
        category_path=_category("stock.a_share.market"),
        grain="每只证券、每个停复牌事件日一行。",
        primary_key=("ts_code", "trade_date", "status"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("trade_date", "交易日期", "date", "停牌或复牌事件日期。"),
            _field(
                "status",
                "事件类型",
                "string",
                "S 表示停牌，R 表示复牌。",
                example="S",
                allowed_values=(_option("S", "停牌"), _option("R", "复牌")),
            ),
            _field(
                "intraday_window", "日内停牌时段", "string", "仅日内停牌时提供。", nullable=True
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "suspend_d",
                "primary",
                "提供按交易日展开的停复牌信息。",
                "https://tushare.pro/document/2?doc_id=214",
                "ts_code",
                "trade_date",
                "status",
                "intraday_window",
            ),
        ),
        update_policy=_stored(
            "交易所发布停复牌安排时",
            _expire_daily("18:30"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；停牌和复牌事件均保留，不以缺少事件推断证券可交易。",
        converter_ref="cn_a_suspensions_v1",
    ),
    StandardDataItem(
        code="cn_a_price_limits",
        name="A 股每日涨跌停价格",
        description="提供前收盘、涨停价和跌停价，用于 T+1 回测的成交可行性与涨跌停风险判断。",
        category_path=_category("stock.a_share.market"),
        grain="每只证券、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("trade_date", "交易日期", "date", "涨跌停价格所属交易日。"),
            _field(
                "pre_close", "前收盘价", "decimal", "上一交易日收盘价。", nullable=True, unit="元"
            ),
            _field("up_limit", "涨停价", "decimal", "当日涨停价格。", nullable=True, unit="元"),
            _field("down_limit", "跌停价", "decimal", "当日跌停价格。", nullable=True, unit="元"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "stk_limit",
                "primary",
                "提供每日涨跌停价格。",
                "https://tushare.pro/document/2?doc_id=183",
                "ts_code",
                "trade_date",
                "pre_close",
                "up_limit",
                "down_limit",
            ),
        ),
        update_policy=_stored(
            "每个交易日盘前",
            _expire_daily("09:00"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；只保存交易所价格边界，是否实际封板由行情派生判断。",
        converter_ref="cn_a_price_limits_v1",
    ),
    StandardDataItem(
        code="cn_a_money_flows",
        name="A 股每日资金流",
        description="按成交单规模提供买卖量、买卖额与净流入，用于流动性、拥挤度和资金动量特征。",
        category_path=_category("stock.a_share.market"),
        grain="每只证券、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("trade_date", "交易日期", "date", "资金流所属交易日。"),
            _field(
                "buy_small_volume",
                "小单买入量",
                "decimal",
                "小单主动买入量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "buy_small_amount",
                "小单买入额",
                "decimal",
                "小单主动买入额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "sell_small_volume",
                "小单卖出量",
                "decimal",
                "小单主动卖出量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "sell_small_amount",
                "小单卖出额",
                "decimal",
                "小单主动卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "buy_medium_volume",
                "中单买入量",
                "decimal",
                "中单主动买入量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "buy_medium_amount",
                "中单买入额",
                "decimal",
                "中单主动买入额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "sell_medium_volume",
                "中单卖出量",
                "decimal",
                "中单主动卖出量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "sell_medium_amount",
                "中单卖出额",
                "decimal",
                "中单主动卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "buy_large_volume",
                "大单买入量",
                "decimal",
                "大单主动买入量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "buy_large_amount",
                "大单买入额",
                "decimal",
                "大单主动买入额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "sell_large_volume",
                "大单卖出量",
                "decimal",
                "大单主动卖出量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "sell_large_amount",
                "大单卖出额",
                "decimal",
                "大单主动卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "buy_extra_large_volume",
                "特大单买入量",
                "decimal",
                "特大单主动买入量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "buy_extra_large_amount",
                "特大单买入额",
                "decimal",
                "特大单主动买入额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "sell_extra_large_volume",
                "特大单卖出量",
                "decimal",
                "特大单主动卖出量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "sell_extra_large_amount",
                "特大单卖出额",
                "decimal",
                "特大单主动卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "small_net_amount",
                "小单净额",
                "decimal",
                "小单买入额减卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "medium_net_amount",
                "中单净额",
                "decimal",
                "中单买入额减卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "large_net_amount",
                "大单净额",
                "decimal",
                "大单买入额减卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "extra_large_net_amount",
                "特大单净额",
                "decimal",
                "特大单买入额减卖出额。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "net_volume",
                "净流入量",
                "decimal",
                "来源按主动二级市场订单计算的总净流入量。",
                nullable=True,
                unit="手",
            ),
            _field(
                "net_amount",
                "净流入额",
                "decimal",
                "来源按主动二级市场订单计算的总净流入额。",
                nullable=True,
                unit="万元",
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "moneyflow",
                "primary",
                "提供按成交单规模拆分的每日资金流。",
                "https://tushare.pro/document/2?doc_id=170",
                "ts_code",
                "trade_date",
                "buy_small_volume",
                "buy_small_amount",
                "sell_small_volume",
                "sell_small_amount",
                "buy_medium_volume",
                "buy_medium_amount",
                "sell_medium_volume",
                "sell_medium_amount",
                "buy_large_volume",
                "buy_large_amount",
                "sell_large_volume",
                "sell_large_amount",
                "buy_extra_large_volume",
                "buy_extra_large_amount",
                "sell_extra_large_volume",
                "sell_extra_large_amount",
                "small_net_amount",
                "medium_net_amount",
                "large_net_amount",
                "extra_large_net_amount",
                "net_volume",
                "net_amount",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("19:30"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；各档净额由同档买入额减卖出额派生；总净流入量和总净流入额严格保留来源值，不由分档数据重算。",
        converter_ref="cn_a_money_flows_v2",
    ),
    StandardDataItem(
        code="cn_a_margin_details",
        name="A 股融资融券明细",
        description="保存证券级融资融券余额与发生额，用于杠杆、拥挤度和流动性风险特征。",
        category_path=_category("stock.a_share.market"),
        grain="每只两融标的、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("trade_date", "交易日期", "date", "两融明细所属交易日。"),
            _field("security_name", "证券简称", "string", "来源返回的证券简称。", nullable=True),
            _field(
                "financing_balance",
                "融资余额",
                "decimal",
                "当日融资余额。",
                nullable=True,
                unit="元",
            ),
            _field(
                "securities_lending_balance",
                "融券余额",
                "decimal",
                "当日融券余额。",
                nullable=True,
                unit="元",
            ),
            _field(
                "financing_buy",
                "融资买入额",
                "decimal",
                "当日融资买入额。",
                nullable=True,
                unit="元",
            ),
            _field(
                "financing_repayment",
                "融资偿还额",
                "decimal",
                "当日融资偿还额。",
                nullable=True,
                unit="元",
            ),
            _field(
                "securities_lending_sell_volume",
                "融券卖出量",
                "decimal",
                "当日融券卖出量；股票为股、基金为份、债券为手。",
                nullable=True,
                unit="股/份/手",
            ),
            _field(
                "securities_lending_repayment_volume",
                "融券偿还量",
                "decimal",
                "当日融券偿还量；股票为股、基金为份、债券为手。",
                nullable=True,
                unit="股/份/手",
            ),
            _field(
                "securities_lending_remaining_volume",
                "融券余量",
                "decimal",
                "当日融券余量；股票为股、基金为份、债券为手。",
                nullable=True,
                unit="股/份/手",
            ),
            _field(
                "margin_balance",
                "两融余额",
                "decimal",
                "融资与融券余额合计。",
                nullable=True,
                unit="元",
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "margin_detail",
                "primary",
                "提供沪深两市证券级融资融券明细。",
                "https://tushare.pro/document/2?doc_id=59",
                "ts_code",
                "trade_date",
                "security_name",
                "financing_balance",
                "securities_lending_balance",
                "financing_buy",
                "financing_repayment",
                "securities_lending_sell_volume",
                "securities_lending_repayment_volume",
                "securities_lending_remaining_volume",
                "margin_balance",
            ),
        ),
        update_policy=_stored(
            "每个交易日次日盘前",
            _expire_daily("09:00"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；金额保持人民币元，融券数量保留来源针对股票、基金或债券使用的股、份或手。",
        converter_ref="cn_a_margin_details_v2",
    ),
    StandardDataItem(
        code="exchange_margin_balances",
        name="沪深交易所融资余额",
        description="保存沪深交易所发布的每日融资余额，用于权益市场方向研究。",
        category_path=_category("stock.a_share.market"),
        grain="每个交易所、每个交易日、每个可用时点一行。",
        primary_key=("exchange", "trade_date", "known_at"),
        fields=(
            _field("exchange", "交易所", "string", "上海或深圳证券交易所代码。"),
            _field("trade_date", "交易日", "date", "余额所属的交易日。"),
            _field("financing_balance", "融资余额", "decimal", "当日融资余额。", unit="元"),
            _field("known_at", "数据可用时间", "datetime", "保守采用下一有报告交易日的日终。"),
        ),
        sources=(
            _source(
                "tushare", "TuShare", "margin", "primary",
                "提供沪深两市交易所级融资融券汇总。",
                "https://tushare.pro/document/2?doc_id=58",
                "exchange", "trade_date", "financing_balance",
            ),
        ),
        update_policy=_stored(
            "下一交易日",
            _expire_daily("09:10"),
            storage_scope="exchange",
            requires_object_ids=True,
            object_id_parameter="exchange_id",
        ),
        fusion_strategy="按交易所固定来源，金额统一为人民币元，使用下一有报告交易日可用时点。",
        converter_ref="wealth-quant.exchange-margin/v1",
    ),
    StandardDataItem(
        code="cn_a_share_float",
        name="A 股限售股解禁",
        description="保存限售股解禁公告、日期、数量和股东信息，用于流通盘变化与供给冲击特征。",
        category_path=_category("stock.a_share.corporate_action"),
        grain="每只证券、每个解禁日、每次公告、每位股东一行。",
        primary_key=("ts_code", "float_date", "announcement_date", "holder_name"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("float_date", "解禁日期", "date", "限售股份可流通日期。"),
            _field("announcement_date", "公告日期", "date", "解禁信息公告日期。"),
            _field(
                "float_share",
                "解禁股数",
                "decimal",
                "来源直接提供的解禁数量。",
                nullable=True,
                unit="股",
            ),
            _field(
                "float_ratio",
                "占总股本比例",
                "float",
                "解禁数量占总股本比例。",
                nullable=True,
                unit="%",
            ),
            _field("holder_name", "股东名称", "string", "解禁股份持有人。", nullable=True),
            _field("share_type", "股份类型", "string", "来源披露的限售股份类型。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "share_float",
                "primary",
                "提供限售股解禁明细。",
                "https://tushare.pro/document/2?doc_id=160",
                "ts_code",
                "announcement_date",
                "float_date",
                "float_share",
                "float_ratio",
                "holder_name",
                "share_type",
            ),
        ),
        update_policy=_stored(
            "解禁计划公告或修订时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；按公告版本和股东保留明细，不用后续公告覆盖历史。",
        converter_ref="cn_a_share_float_v2",
    ),
    StandardDataItem(
        code="cn_a_earnings_forecasts",
        name="A 股业绩预告",
        description="保存按公告时间可知的业绩预告区间，用于盈利变化与事件特征。",
        category_path=_category("stock.a_share.financial"),
        grain="每只证券、每个报告期、每次公告、每种预告类型一行。",
        primary_key=("ts_code", "period_end", "announcement_date", "forecast_type"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("period_end", "报告期", "date", "预告对应报告期。"),
            _field("announcement_date", "公告日期", "date", "预告公告日期。"),
            _field(
                "first_announcement_date",
                "首次公告日期",
                "date",
                "该报告期业绩预告的首次公告日期。",
                nullable=True,
            ),
            _field("forecast_type", "预告类型", "string", "预增、预减、扭亏等来源类型。"),
            _field(
                "profit_change_min",
                "利润变动下限",
                "float",
                "利润同比变动下限。",
                nullable=True,
                unit="%",
            ),
            _field(
                "profit_change_max",
                "利润变动上限",
                "float",
                "利润同比变动上限。",
                nullable=True,
                unit="%",
            ),
            _field(
                "net_profit_min",
                "净利润下限",
                "decimal",
                "预计归母净利润下限。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "net_profit_max",
                "净利润上限",
                "decimal",
                "预计归母净利润上限。",
                nullable=True,
                unit="万元",
            ),
            _field(
                "prior_net_profit",
                "上年同期净利润",
                "decimal",
                "上年同期归母净利润。",
                nullable=True,
                unit="万元",
            ),
            _field("summary", "预告摘要", "string", "业绩预告摘要。", nullable=True),
            _field("change_reason", "变动原因", "string", "业绩变动原因。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "forecast",
                "primary",
                "提供上市公司业绩预告。",
                "https://tushare.pro/document/2?doc_id=45",
                "ts_code",
                "period_end",
                "announcement_date",
                "first_announcement_date",
                "forecast_type",
                "profit_change_min",
                "profit_change_max",
                "net_profit_min",
                "net_profit_max",
                "prior_net_profit",
                "summary",
                "change_reason",
            ),
        ),
        update_policy=_stored(
            "业绩预告发布或修订时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；按公告日期保留预告版本，不以后续财报回填历史预告。",
        converter_ref="cn_a_earnings_forecasts_v2",
    ),
    StandardDataItem(
        code="cn_a_earnings_express",
        name="A 股业绩快报",
        description="保存正式财报前披露的核心业绩快报，并保留公告可知时间。",
        category_path=_category("stock.a_share.financial"),
        grain="每只证券、每个报告期、每次公告一行。",
        primary_key=("ts_code", "period_end", "known_at"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("period_end", "报告期", "date", "快报对应报告期。"),
            _field("announcement_date", "公告日期", "date", "快报公告日期。"),
            _field("revenue", "营业收入", "decimal", "营业收入。", nullable=True, unit="元"),
            _field(
                "operating_profit", "营业利润", "decimal", "营业利润。", nullable=True, unit="元"
            ),
            _field("total_profit", "利润总额", "decimal", "利润总额。", nullable=True, unit="元"),
            _field(
                "net_income",
                "净利润",
                "decimal",
                "来源披露的净利润。",
                nullable=True,
                unit="元",
            ),
            _field("total_assets", "总资产", "decimal", "期末总资产。", nullable=True, unit="元"),
            _field(
                "equity_parent",
                "归母权益",
                "decimal",
                "归属于母公司股东的权益。",
                nullable=True,
                unit="元",
            ),
            _field(
                "diluted_eps",
                "摊薄每股收益",
                "decimal",
                "摊薄每股收益。",
                nullable=True,
                unit="元/股",
            ),
            _field(
                "diluted_roe", "摊薄净资产收益率", "float", "摊薄 ROE。", nullable=True, unit="%"
            ),
            _field(
                "prior_net_profit_corrected",
                "上年同期修正后净利润",
                "decimal",
                "来源字段 yoy_net_profit，表示上年同期修正后净利润，并非同比增速。",
                nullable=True,
                unit="元",
            ),
            _field(
                "book_value_per_share",
                "每股净资产",
                "decimal",
                "期末每股净资产。",
                nullable=True,
                unit="元/股",
            ),
            _field(
                "revenue_yoy",
                "营业收入同比",
                "float",
                "营业收入同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "operating_profit_yoy",
                "营业利润同比",
                "float",
                "营业利润同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "total_profit_yoy",
                "利润总额同比",
                "float",
                "利润总额同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "net_profit_yoy",
                "净利润同比",
                "float",
                "来源字段 yoy_dedu_np 提供的归母净利润同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "eps_yoy", "每股收益同比", "float", "每股收益同比增速。", nullable=True, unit="%"
            ),
            _field(
                "roe_yoy",
                "净资产收益率同比",
                "float",
                "净资产收益率同比变动。",
                nullable=True,
                unit="%",
            ),
            _field(
                "total_assets_growth",
                "总资产增长率",
                "float",
                "总资产较期初增长率。",
                nullable=True,
                unit="%",
            ),
            _field(
                "equity_growth",
                "股东权益增长率",
                "float",
                "股东权益同比增长率。",
                nullable=True,
                unit="%",
            ),
            _field(
                "book_value_per_share_growth",
                "每股净资产增长率",
                "float",
                "每股净资产同比增长率。",
                nullable=True,
                unit="%",
            ),
            _field(
                "prior_revenue",
                "上年同期营业收入",
                "decimal",
                "上年同期营业收入。",
                nullable=True,
                unit="元",
            ),
            _field(
                "prior_operating_profit",
                "上年同期营业利润",
                "decimal",
                "上年同期营业利润。",
                nullable=True,
                unit="元",
            ),
            _field(
                "prior_total_profit",
                "上年同期利润总额",
                "decimal",
                "上年同期利润总额。",
                nullable=True,
                unit="元",
            ),
            _field(
                "prior_net_profit",
                "上年同期净利润",
                "decimal",
                "上年同期净利润。",
                nullable=True,
                unit="元",
            ),
            _field(
                "prior_eps",
                "上年同期每股收益",
                "decimal",
                "上年同期每股收益。",
                nullable=True,
                unit="元/股",
            ),
            _field(
                "opening_net_assets",
                "期初净资产",
                "decimal",
                "报告期初净资产。",
                nullable=True,
                unit="元",
            ),
            _field(
                "opening_book_value_per_share",
                "期初每股净资产",
                "decimal",
                "报告期初每股净资产。",
                nullable=True,
                unit="元/股",
            ),
            _field(
                "performance_summary", "业绩简要说明", "string", "业绩快报简要说明。", nullable=True
            ),
            _field("is_audited", "是否审计", "boolean", "业绩快报是否已经审计。", nullable=True),
            _field("remark", "备注", "string", "来源披露的补充备注。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "express",
                "primary",
                "提供上市公司业绩快报。",
                "https://tushare.pro/document/2?doc_id=46",
                "ts_code",
                "period_end",
                "announcement_date",
                "revenue",
                "operating_profit",
                "total_profit",
                "net_income",
                "total_assets",
                "equity_parent",
                "diluted_eps",
                "diluted_roe",
                "prior_net_profit_corrected",
                "book_value_per_share",
                "revenue_yoy",
                "operating_profit_yoy",
                "total_profit_yoy",
                "net_profit_yoy",
                "eps_yoy",
                "roe_yoy",
                "total_assets_growth",
                "equity_growth",
                "book_value_per_share_growth",
                "prior_revenue",
                "prior_operating_profit",
                "prior_total_profit",
                "prior_net_profit",
                "prior_eps",
                "opening_net_assets",
                "opening_book_value_per_share",
                "performance_summary",
                "is_audited",
                "remark",
            ),
        ),
        update_policy=_stored(
            "业绩快报发布或修订时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；按公告日期保留历史版本，并与正式财务报表分开。",
        converter_ref="cn_a_earnings_express_v2",
    ),
    StandardDataItem(
        code="cn_a_announcements",
        name="A 股上市公司公告索引",
        description="保存公告标题、发布时间和原文链接，为事件特征与研究证据提供时点正确的来源索引。",
        category_path=_category("stock.a_share.corporate_action"),
        grain="每只证券、每次公告发布时间、每个公告标题一行。",
        primary_key=("ts_code", "published_at", "title"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("announcement_date", "公告日期", "date", "公告所属自然日。"),
            _field("published_at", "发布时间", "datetime", "来源提供的公告发布时间。"),
            _field("security_name", "证券简称", "string", "公告披露时的证券简称。", nullable=True),
            _field("title", "公告标题", "string", "公告标题。"),
            _field("source_url", "原文链接", "string", "公告原文下载链接。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "anns_d",
                "primary",
                "提供上市公司全量公告标题、发布时间与原文链接。",
                "https://tushare.pro/document/2?doc_id=176",
                "ts_code",
                "announcement_date",
                "published_at",
                "title",
                "source_url",
            ),
        ),
        update_policy=_stored(
            "公告发布时",
            _expire_daily("22:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；只保存索引和原文链接，不复制公告正文。",
        converter_ref="cn_a_announcements_v1",
    ),
    StandardDataItem(
        code="cn_a_adjustment_factors",
        name="A 股复权因子",
        description="保存每只股票的历史复权因子，用于从未复权行情计算可复现的前复权或后复权价格。",
        category_path=_category("stock.a_share.adjustment"),
        grain="每只证券、每个因子生效日一行。",
        primary_key=("ts_code", "effective_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("effective_date", "生效日期", "date", "复权因子生效交易日。"),
            _field("raw_factor", "原始复权因子", "decimal", "TuShare 公布的累计复权因子。"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "adj_factor",
                "primary",
                "提供按证券和交易日计算的累计复权因子。",
                "https://tushare.pro/document/2?doc_id=28",
                "ts_code",
                "effective_date",
                "raw_factor",
            ),
        ),
        update_policy=_stored(
            "公司行动发生后",
            _expire_daily("19:00"),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="保留来源累计因子；前复权和后复权系数在派生数据中按查询基准日计算。",
        converter_ref="cn_a_adjustment_factors_v2",
    ),
    StandardDataItem(
        code="cn_a_financial_indicators",
        name="A 股财务指标",
        description="把盈利、成长、偿债、运营和现金流指标整理到同一张按公告时间可追溯的数据表。",
        category_path=_category("stock.a_share.financial"),
        grain="每只证券、每个报告期、每次公告版本一行。",
        primary_key=("ts_code", "period_end", "announcement_date"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("period_end", "报告期", "date", "财务报告期末日期。"),
            _field("announcement_date", "公告日期", "date", "该版本财务指标的公告日期。"),
            _field(
                "actual_announcement_date",
                "实际公告日期",
                "date",
                "实际披露日期；为空时使用公告日期确定可知时间。",
                nullable=True,
            ),
            _field(
                "report_type", "报告类型", "string", "TuShare 财务报告类型代码。", nullable=True
            ),
            _field("update_flag", "更新标识", "string", "来源版本更新标识。", nullable=True),
            _field(
                "roe", "净资产收益率", "float", "加权平均净资产收益率。", nullable=True, unit="%"
            ),
            _field(
                "roa",
                "总资产收益率",
                "float",
                "息税前利润口径总资产收益率。",
                nullable=True,
                unit="%",
            ),
            _field("roic", "投入资本回报率", "float", "投入资本回报率。", nullable=True, unit="%"),
            _field("gross_margin", "毛利率", "float", "销售毛利率。", nullable=True, unit="%"),
            _field("net_margin", "净利率", "float", "销售净利率。", nullable=True, unit="%"),
            _field(
                "debt_to_assets",
                "资产负债率",
                "float",
                "负债占资产的比例。",
                nullable=True,
                unit="%",
            ),
            _field("current_ratio", "流动比率", "float", "流动资产除以流动负债。", nullable=True),
            _field("quick_ratio", "速动比率", "float", "速动资产除以流动负债。", nullable=True),
            _field(
                "interest_coverage",
                "利息保障倍数",
                "float",
                "息税前利润相对利息支出的倍数。",
                nullable=True,
            ),
            _field(
                "operating_cashflow_to_revenue",
                "经营现金流收入比",
                "float",
                "经营现金流净额相对营业收入的比例。",
                nullable=True,
            ),
            _field(
                "operating_cashflow_to_profit",
                "经营现金流利润比",
                "float",
                "经营现金流净额相对经营利润的比例。",
                nullable=True,
            ),
            _field(
                "accounts_receivable_turnover",
                "应收账款周转率",
                "float",
                "应收账款周转效率。",
                nullable=True,
            ),
            _field("inventory_turnover", "存货周转率", "float", "存货周转效率。", nullable=True),
            _field("asset_turnover", "总资产周转率", "float", "总资产周转效率。", nullable=True),
            _field(
                "revenue_yoy",
                "营业收入同比",
                "float",
                "营业收入同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "net_profit_yoy",
                "净利润同比",
                "float",
                "归母净利润同比增速。",
                nullable=True,
                unit="%",
            ),
            _field(
                "profit_excluding_nonrecurring",
                "扣非净利润",
                "decimal",
                "扣除非经常性损益后的净利润。",
                nullable=True,
                unit="元",
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "fina_indicator",
                "primary",
                "提供口径一致的核心财务比率和同比增速。",
                "https://tushare.pro/document/2?doc_id=79",
                "ts_code",
                "period_end",
                "announcement_date",
                "roe",
                "roa",
                "roic",
                "gross_margin",
                "net_margin",
                "debt_to_assets",
                "current_ratio",
                "quick_ratio",
                "interest_coverage",
                "operating_cashflow_to_revenue",
                "operating_cashflow_to_profit",
                "accounts_receivable_turnover",
                "inventory_turnover",
                "asset_turnover",
                "revenue_yoy",
                "net_profit_yoy",
                "profit_excluding_nonrecurring",
            ),
        ),
        update_policy=_stored(
            "财报公告或修订时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="按公告日期保留历史版本，回测只能看到决策时点前已公告的版本。",
        converter_ref="cn_a_financial_indicators_v4",
    ),
    StandardDataItem(
        code="cn_a_financial_facts",
        name="A 股三大财务报表",
        description="把利润表、资产负债表和现金流量表转换为统一科目明细，并保留公告版本。",
        category_path=_category("stock.a_share.financial"),
        grain="每只证券、每个报告期、每种报表、每个科目、每次公告版本一行。",
        primary_key=("ts_code", "period_end", "statement_type", "line_item", "known_at"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("period_end", "报告期", "date", "报表期末日期。"),
            _field(
                "statement_type",
                "报表类型",
                "string",
                "财务事实所属标准报表。",
                example="income",
                allowed_values=_STATEMENT_TYPE_OPTIONS,
            ),
            _field("line_item", "标准科目", "string", "平台统一后的财务科目名称。"),
            _field("value", "科目金额", "decimal", "科目金额。", unit="元"),
            _field(
                "currency",
                "币种",
                "string",
                "ISO 4217 币种代码；当前固定为人民币。",
                format_="ISO-4217",
                example="CNY",
                pattern=r"^[A-Z]{3}$",
                allowed_values=(_option("CNY", "人民币"),),
            ),
            _field("published_at", "公告时间", "datetime", "该报表版本对外公告的时间。"),
            _field(
                "report_type", "报告类型", "string", "TuShare 财务报告类型代码。", nullable=True
            ),
            _field("update_flag", "更新标识", "string", "来源版本更新标识。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=tuple(
            _source(
                "tushare",
                "TuShare",
                api,
                "primary",
                description,
                url,
                "ts_code",
                "period_end",
                "published_at",
                "line_item",
                "value",
            )
            for api, description, url in (
                ("income", "提供利润表来源字段。", "https://tushare.pro/document/2?doc_id=33"),
                (
                    "balancesheet",
                    "提供资产负债表来源字段。",
                    "https://tushare.pro/document/2?doc_id=36",
                ),
                (
                    "cashflow",
                    "提供现金流量表来源字段。",
                    "https://tushare.pro/document/2?doc_id=44",
                ),
                (
                    "income_vip",
                    "按报告期批量提供利润表来源字段，研究入库须校验报告类型、公告日期与分页。",
                    "https://tushare.pro/document/2?doc_id=33",
                ),
                (
                    "balancesheet_vip",
                    "按报告期批量提供资产负债表来源字段，沿用同一标准科目及单位。",
                    "https://tushare.pro/document/2?doc_id=36",
                ),
                (
                    "cashflow_vip",
                    "按报告期批量提供现金流量表来源字段，保留公告时点和修订证据。",
                    "https://tushare.pro/document/2?doc_id=44",
                ),
            )
        ),
        update_policy=_stored(
            "财报公告或修订时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单证券和按报告期批量来源分别标准化，以标准科目名合并并保留公告时间。",
        converter_ref="cn_a_financial_facts_v4",
    ),
    StandardDataItem(
        code="cn_a_corporate_actions",
        name="A 股分红送股",
        description="记录现金分红、送转股和配股的公告日、登记日、除权日与实施结果。",
        category_path=_category("stock.a_share.corporate_action"),
        grain="每只证券、每次公司行动、每次公告版本一行。",
        primary_key=("ts_code", "period_end", "event_type", "announcement_date", "known_at"),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码，例如 000001.SZ。"),
            _field("period_end", "分配年度", "date", "分红送股方案对应的报告期末日期。"),
            _field(
                "event_type",
                "事件类型",
                "string",
                "公司行动的标准事件代码。",
                example="cash_dividend",
                allowed_values=_CORPORATE_ACTION_OPTIONS,
            ),
            _field("announcement_date", "公告日期", "date", "方案公告日期。"),
            _field("record_date", "股权登记日", "date", "确认权益持有人的日期。", nullable=True),
            _field("ex_date", "除权除息日", "date", "价格除权除息日期。", nullable=True),
            _field("pay_date", "派息日", "date", "现金发放日期。", nullable=True),
            _field(
                "cash_amount",
                "每股现金",
                "decimal",
                "税前每股现金分红。",
                nullable=True,
                unit="元/股",
            ),
            _field("share_ratio", "每股送转比例", "decimal", "每股送股或转增股数。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "dividend",
                "primary",
                "提供分红送股方案及关键实施日期。",
                "https://tushare.pro/document/2?doc_id=103",
                "ts_code",
                "period_end",
                "event_type",
                "announcement_date",
                "record_date",
                "ex_date",
                "pay_date",
                "cash_amount",
                "share_ratio",
            ),
        ),
        update_policy=_stored(
            "公司行动公告或实施信息变化时",
            _expire_daily("21:00", weekdays=()),
            storage_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；以公告版本保存，不以最新值覆盖历史。",
        converter_ref="cn_a_corporate_actions_v2",
    ),
    StandardDataItem(
        code="cn_index_master",
        name="中国指数基本信息",
        description="统一指数代码、名称、发布机构、基日和编制信息，为基准与行业指数选择提供主数据。",
        category_path=_category("index.china.market"),
        grain="每只指数一行。",
        primary_key=("index_code",),
        fields=(
            _field("index_code", "指数代码", "string", "带市场后缀的指数代码。"),
            _field("name", "指数简称", "string", "指数简称。"),
            _field("full_name", "指数全称", "string", "指数完整名称。", nullable=True),
            _field("market", "市场", "string", "指数所属市场。", nullable=True),
            _field("publisher", "发布机构", "string", "指数发布机构。", nullable=True),
            _field("index_type", "指数类型", "string", "来源提供的指数类型。", nullable=True),
            _field("category", "指数类别", "string", "来源提供的指数类别。", nullable=True),
            _field("base_date", "基日", "date", "指数基准日期。", nullable=True),
            _field("base_point", "基点", "decimal", "指数基准点位。", nullable=True),
            _field("list_date", "发布日期", "date", "指数发布日期。", nullable=True),
            _field("weight_rule", "加权方式", "string", "指数加权规则。", nullable=True),
            _field("description", "指数描述", "string", "指数编制说明摘要。", nullable=True),
            _field("expire_date", "终止日期", "date", "指数终止日期。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "index_basic",
                "primary",
                "提供国内主要市场指数基础信息。",
                "https://tushare.pro/document/2?doc_id=94",
                "index_code",
                "name",
                "publisher",
                "base_date",
            ),
        ),
        update_policy=_stored(
            "指数发布或资料变化时",
            _expire_after(604_800),
            storage_scope="market",
        ),
        fusion_strategy="单一固定来源；按 TuShare 市场枚举分批读取并统一指数代码。",
        converter_ref="cn_index_master_v1",
    ),
    StandardDataItem(
        code="cn_index_daily_bars",
        name="中国指数日行情",
        description="提供宽基、行业和主题指数的日频行情，用作业绩基准、市场状态和行业轮动输入。",
        category_path=_category("index.china.market"),
        grain="每只指数、每个交易日一行。",
        primary_key=("index_code", "trade_date"),
        fields=(
            _field("index_code", "指数代码", "string", "带市场后缀的指数代码。"),
            _field("trade_date", "交易日期", "date", "行情所属交易日。"),
            _field("open", "开盘点位", "decimal", "当日开盘点位。"),
            _field("high", "最高点位", "decimal", "当日最高点位。"),
            _field("low", "最低点位", "decimal", "当日最低点位。"),
            _field("close", "收盘点位", "decimal", "当日收盘点位。"),
            _field("volume", "成交量", "decimal", "指数对应成交量。", nullable=True),
            _field("amount", "成交额", "decimal", "指数对应成交额。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "index_daily",
                "primary",
                "固定提供指数历史日线字段。",
                "https://tushare.pro/document/2?doc_id=95",
                "index_code",
                "trade_date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("18:30"),
            storage_scope="index",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；代码和单位在转换器中统一。",
        converter_ref="cn_index_daily_bars_v1",
    ),
    StandardDataItem(
        code="cn_index_constituents",
        name="中国指数成分与权重",
        description="记录指数在每个调仓期包含哪些股票及其权重，避免回测误用当前成分。",
        category_path=_category("index.china.constituent"),
        grain="每只指数、每个生效日、每只成分证券一行。",
        primary_key=("index_code", "effective_date", "ts_code"),
        fields=(
            _field("index_code", "指数代码", "string", "指数代码。"),
            _field("effective_date", "生效日期", "date", "该组成与权重的生效日期。"),
            _field("ts_code", "成分证券代码", "string", "带交易所后缀的成分证券代码。"),
            _field("weight", "成分权重", "float", "成分在指数中的权重。", unit="%"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "index_weight",
                "primary",
                "按月提供指数成分及权重。",
                "https://tushare.pro/document/2?doc_id=96",
                "index_code",
                "effective_date",
                "ts_code",
                "weight",
            ),
        ),
        update_policy=_stored(
            "指数调仓或权重发布时",
            _expire_weekly(1, "07:30"),
            storage_scope="index",
            requires_object_ids=True,
            object_id_parameter="index_code",
        ),
        fusion_strategy="单一固定来源；每期成分与权重整批写入标准数据的 Parquet 分区。",
        converter_ref="cn_index_constituents_v2",
    ),
    StandardDataItem(
        code="cn_a_industry_memberships",
        name="A 股申万行业分类",
        description="提供申万行业层级和证券归属的历史区间，用于行业中性、分组比较和行业轮动。",
        category_path=_category("stock.a_share.industry"),
        grain="每套分类版本、每个行业、每只证券、每个有效区间一行。",
        primary_key=("classification_version", "industry_code", "ts_code", "valid_from"),
        fields=(
            _field(
                "classification_version",
                "分类版本",
                "string",
                "申万行业分类版本。",
                example="SW2021",
                allowed_values=(_option("SW2021", "申万行业分类 2021 版"),),
            ),
            _field("industry_code", "行业代码", "string", "申万行业代码。"),
            _field("industry_name", "行业名称", "string", "申万行业名称。"),
            _field(
                "level",
                "行业层级",
                "string",
                "申万行业分类层级。",
                example="L3",
                allowed_values=(
                    _option("L1", "一级行业"),
                    _option("L2", "二级行业"),
                    _option("L3", "三级行业"),
                ),
            ),
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("valid_from", "生效日期", "date", "归属开始生效日期。"),
            _field("valid_to", "失效日期", "date", "归属结束日期；当前有效时为空。", nullable=True),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "index_classify",
                "primary",
                "提供申万行业层级、代码和名称。",
                "https://tushare.pro/document/2?doc_id=181",
                "classification_version",
                "industry_code",
                "industry_name",
                "level",
            ),
            _source(
                "tushare",
                "TuShare",
                "index_member_all",
                "primary",
                "提供分级行业的证券成分和纳入、移出日期。",
                "https://tushare.pro/document/2?doc_id=335",
                "ts_code",
                "valid_from",
                "valid_to",
            ),
        ),
        update_policy=_stored(
            "行业分类或成员调整时",
            _expire_monthly(1, "08:00"),
            storage_scope="market",
        ),
        fusion_strategy="先读取分类层级，再按行业代码连接历史成员；两项固定 API 缺一不可。",
        converter_ref="cn_a_industry_memberships_v2",
    ),
    StandardDataItem(
        code="cn_fund_master",
        name="中国公募基金基本信息",
        description="统一场内外公募基金的代码、名称、类型、管理人、托管人和存续状态。",
        category_path=_category("fund.public.basic"),
        grain="每只基金一行。",
        primary_key=("ts_code",),
        fields=(
            _field(
                "ts_code",
                "基金代码",
                "string",
                "量化接口常用的代码.市场格式；场内基金使用 SH/SZ，场外基金使用 OF。",
            ),
            _field(
                "effective_date",
                "资料生效日期",
                "date",
                "本次基金基础资料在平台内开始生效的日期。",
            ),
            _field("name", "基金简称", "string", "基金简称。"),
            _field(
                "market",
                "交易市场",
                "string",
                "基金交易市场代码。",
                example="E",
                allowed_values=_FUND_MARKET_OPTIONS,
            ),
            _field(
                "fund_type",
                "基金类型",
                "string",
                "股票、债券、混合、货币或其他类型。",
                nullable=True,
            ),
            _field("management", "基金管理人", "string", "基金管理机构。", nullable=True),
            _field("custodian", "基金托管人", "string", "基金托管机构。", nullable=True),
            _field("found_date", "成立日期", "date", "基金成立日期。", nullable=True),
            _field(
                "status",
                "存续状态",
                "string",
                "基金当前状态代码。",
                example="L",
                allowed_values=_FUND_STATUS_OPTIONS,
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "fund_basic",
                "primary",
                "提供公募基金列表和主要基础资料。",
                "https://tushare.pro/document/2?doc_id=19",
                "ts_code",
                "name",
                "market",
                "fund_type",
                "management",
                "custodian",
                "found_date",
                "status",
            ),
        ),
        update_policy=_stored(
            "基金成立或状态变化时",
            _expire_daily("19:00"),
            storage_scope="market",
        ),
        fusion_strategy="单一固定来源；基金代码和状态转换为平台统一枚举。",
        converter_ref="cn_fund_master_v2",
    ),
    StandardDataItem(
        code="cn_fund_daily_bars",
        name="场内基金日行情",
        description="提供 ETF 等场内基金的日频价格和成交数据，适合资产配置与 ETF 轮动。",
        category_path=_category("fund.public.market"),
        grain="每只场内基金、每个交易日一行。",
        primary_key=("ts_code", "trade_date"),
        fields=(
            _field("ts_code", "基金代码", "string", "带交易所后缀的基金代码。"),
            _field("trade_date", "交易日期", "date", "行情所属交易日。"),
            _field("open", "开盘价", "decimal", "当日开盘价。", unit="元"),
            _field("high", "最高价", "decimal", "当日最高价。", unit="元"),
            _field("low", "最低价", "decimal", "当日最低价。", unit="元"),
            _field("close", "收盘价", "decimal", "当日收盘价。", unit="元"),
            _field("volume", "成交量", "decimal", "当日成交量。"),
            _field("amount", "成交额", "decimal", "当日成交额。", unit="元"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "fund_daily",
                "primary",
                "固定提供 ETF 收市后的历史日线行情。",
                "https://tushare.pro/document/2?doc_id=127",
                "ts_code",
                "trade_date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("18:45"),
            storage_scope="fund",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；成交金额统一换算为元。",
        converter_ref="cn_fund_daily_bars_v2",
    ),
    StandardDataItem(
        code="cn_fund_nav",
        name="中国公募基金净值",
        description="提供场内外公募基金单位净值、累计净值与资产规模，用于基金收益和资产配置分析。",
        category_path=_category("fund.public.market"),
        grain="每只基金、每个净值日期一行。",
        primary_key=("ts_code", "nav_date"),
        fields=(
            _field("ts_code", "基金代码", "string", "带市场后缀的基金代码。"),
            _field("nav_date", "净值日期", "date", "基金净值所属日期。"),
            _field("announcement_date", "公告日期", "date", "净值公告日期。", nullable=True),
            _field(
                "unit_nav", "单位净值", "decimal", "每份基金单位净值。", nullable=True, unit="元"
            ),
            _field(
                "accumulated_nav", "累计净值", "decimal", "累计单位净值。", nullable=True, unit="元"
            ),
            _field(
                "accumulated_dividend",
                "累计分红",
                "decimal",
                "每份累计分红。",
                nullable=True,
                unit="元",
            ),
            _field("net_assets", "净资产", "decimal", "基金净资产。", nullable=True, unit="元"),
            _field(
                "total_net_assets",
                "合计净资产",
                "decimal",
                "合并口径基金净资产。",
                nullable=True,
                unit="元",
            ),
            _field(
                "adjusted_nav",
                "复权净值",
                "decimal",
                "来源提供的复权净值。",
                nullable=True,
                unit="元",
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "fund_nav",
                "primary",
                "提供公募基金历史净值。",
                "https://tushare.pro/document/2?doc_id=119",
                "ts_code",
                "nav_date",
                "unit_nav",
                "accumulated_nav",
            ),
        ),
        update_policy=_stored(
            "基金净值披露后",
            _expire_daily("21:00", weekdays=()),
            storage_scope="fund",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；公告时间只用于可知时间，不改变净值所属日期。",
        converter_ref="cn_fund_nav_v1",
    ),
    StandardDataItem(
        code="cn_fund_adjustment_factors",
        name="场内基金复权因子",
        description="保存 ETF 等场内基金的历史复权因子，用于构造可复现的复权价格。",
        category_path=_category("fund.public.market"),
        grain="每只场内基金、每个因子生效日一行。",
        primary_key=("ts_code", "effective_date"),
        fields=(
            _field("ts_code", "基金代码", "string", "带交易所后缀的基金代码。"),
            _field("effective_date", "生效日期", "date", "复权因子生效交易日。"),
            _field("raw_factor", "原始复权因子", "decimal", "TuShare 公布的累计复权因子。"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "fund_adj",
                "primary",
                "提供场内基金历史复权因子。",
                "https://tushare.pro/document/2?doc_id=199",
                "ts_code",
                "effective_date",
                "raw_factor",
            ),
        ),
        update_policy=_stored(
            "基金分红或份额事件后",
            _expire_daily("19:00"),
            storage_scope="fund",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；前复权和后复权价格由原始因子在派生层计算。",
        converter_ref="cn_fund_adjustment_factors_v1",
    ),
    StandardDataItem(
        code="cn_macro_indicators",
        name="中国宏观月度指标",
        description="统一 GDP、CPI 和 PMI 等月度宏观指标，便于判断经济增长、通胀和景气阶段。",
        category_path=_category("macro.china.indicator"),
        grain="每个指标、每个统计期、每次发布版本一行。",
        primary_key=("indicator_code", "period", "published_at"),
        fields=(
            _field("indicator_code", "指标代码", "string", "平台统一指标代码。"),
            _field("indicator_name", "指标名称", "string", "面向使用者的指标名称。"),
            _field("period", "统计期", "date", "指标对应月份或季度的期末日期。"),
            _field("value", "指标值", "decimal", "指标数值。"),
            _field("unit", "单位", "string", "百分比、指数点或亿元等。"),
            _field("published_at", "发布时间", "datetime", "指标对外发布或包可获取的时间。"),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "cn_gdp",
                "primary",
                "提供中国 GDP 及其分项。",
                "https://tushare.pro/document/2?doc_id=227",
                "period",
                "value",
                "unit",
            ),
            _source(
                "tushare",
                "TuShare",
                "cn_cpi",
                "primary",
                "提供中国居民消费价格指数。",
                "https://tushare.pro/document/2?doc_id=228",
                "period",
                "value",
                "unit",
            ),
            _source(
                "tushare",
                "TuShare",
                "cn_pmi",
                "primary",
                "提供制造业、非制造业和综合 PMI。",
                "https://tushare.pro/document/2?doc_id=325",
                "period",
                "value",
                "unit",
            ),
        ),
        update_policy=_stored(
            "指标发布或修订时",
            _expire_after(259_200),
            storage_scope="global",
        ),
        fusion_strategy=(
            "TuShare GDP、CPI、PMI 三个 API 均为必需输入；不允许缺项、切源或运行时回退。"
        ),
        converter_ref="cn_macro_indicators_v2",
    ),
    StandardDataItem(
        code="interest_rates",
        name="中国银行间利率",
        description="统一不同市场、品种和期限的银行间利率，用于现金收益、融资成本和估值基准。",
        category_path=_category("rate.china.interbank"),
        grain="每条利率曲线、每个期限、每个有效日期一行。",
        primary_key=("curve_code", "tenor", "rate_date"),
        fields=(
            _field("curve_code", "曲线代码", "string", "由市场和品种组成的稳定代码。"),
            _field(
                "tenor",
                "期限",
                "string",
                "银行间利率期限。",
                example="隔夜",
                allowed_values=_INTEREST_TENOR_OPTIONS,
            ),
            _field("rate_date", "利率日期", "date", "利率有效日期。"),
            _field("rate", "年化利率", "decimal", "十进制年化利率。"),
            _field(
                "day_count",
                "计息基准",
                "string",
                "年化利率采用的计息日数约定。",
                example="ACT/365",
                allowed_values=(_option("ACT/365", "实际天数 / 365"),),
            ),
            *_KNOWN_FIELDS,
        ),
        sources=(
            _source(
                "tushare",
                "TuShare",
                "shibor",
                "primary",
                "提供每日 Shibor 各期限利率。",
                "https://tushare.pro/document/2?doc_id=149",
                "curve_code",
                "tenor",
                "rate_date",
                "rate",
            ),
            _source(
                "tushare",
                "TuShare",
                "shibor_lpr",
                "primary",
                "提供每日 LPR 利率。",
                "https://tushare.pro/document/2?doc_id=151",
                "curve_code",
                "tenor",
                "rate_date",
                "rate",
            ),
        ),
        update_policy=_stored(
            "每个工作日",
            _expire_daily("19:00"),
            storage_scope="global",
        ),
        fusion_strategy="使用 TuShare Shibor 与 LPR；百分数统一转换为十进制年化利率。",
        converter_ref="interest_rates_v2",
    ),
)


def _managed_item(
    code: str,
    name: str,
    connector: str,
    endpoint: str,
    grain: str,
    keys: tuple[str, ...],
    fields: tuple[StandardDataField, ...],
    *,
    category: tuple[str, str, str] = ("宏观经济", "全球", "公开观察"),
    documentation_url: str | None = None,
    alternate_endpoints: tuple[tuple[str, str], ...] = (),
) -> StandardDataItem:
    definition = MANAGED_SOURCE_CONNECTORS.get(connector)
    imported = definition is not None and definition.imported
    return StandardDataItem(
        code=code,
        name=name,
        category_path=category,
        description=(
            "登记原始发布者、文档与可用时间，经校验后进入业务证据库。"
            if imported
            else "通过已启用的固定来源读取，供行情与研究界面展示。"
        ),
        grain=grain,
        primary_key=keys,
        fields=fields,
        sources=tuple(
            StandardDataSourceBinding(
                connector_code=connector,
                package_name=definition.name if definition else "TuShare",
                api_name=api_name,
                role="primary",
                description="固定来源",
                documentation_url=api_url
                or (
                    definition.documentation_url if definition else "https://tushare.pro/document/2"
                ),
                provides_fields=tuple(field.name for field in fields),
            ) for api_name, api_url in ((endpoint, documentation_url), *alternate_endpoints)
        ),
        update_policy=StandardDataUpdatePolicy(
            storage_mode="registered_document" if imported else "managed_observation",
            trigger="on_import" if imported else "on_request_observed",
            cadence="按文件登记" if imported else "按数据可用时间更新",
            description=(
                "通过数据源授权和标准契约校验，保留原始来源与冻结证据。"
                if imported
                else "按数据源配置和标准口径隔离缓存。回测须另行冻结可追溯的输入。"
            ),
            expiration_policy=None,
            storage_scope=None,
            requires_object_ids=False,
            object_id_parameter=None,
        ),
        fusion_strategy="单一固定来源",
        converter_ref=f"{connector}.{code if alternate_endpoints else endpoint}/v1",
    )


_DATE = _field("date", "观察日期", "date", "数据对应日期。")
_OBSERVATION_DATE = _field("date", "观察日期", "date", "来源披露的观察期对应日期。")
_SYMBOL = _field("symbol", "标的代码", "string", "来源公开标识。")
_VALUE = _field("value", "观察值", "float", "按来源单位验证的数值。")
_SOURCE_UNIT = _field("unit", "计量单位", "string", "随指标记录的计量单位。")
_SERIES_CODE = _field("code", "指标代码", "string", "来源指标的稳定标识。")
_SERIES = (_SERIES_CODE, _OBSERVATION_DATE, _VALUE, _SOURCE_UNIT)
_YIELD_CURVE = (
    _DATE,
    _field("months", "期限", "integer", "以月为单位的国债期限。", unit="月"),
    _field("value", "到期收益率", "float", "债券收益率，百分数。", unit="%"),
)
_PRICE = _field("close", "收盘或观测价格", "float", "以标的报价单位计价。")
_KNOWLEDGE = ("研究资料", "外部证据", "原始披露")
_MARKET = ("行情", "中国市场", "运行观测")
_DISCLOSURE = (
    _field("publisher", "发布者", "string", "实际发布机构。"),
    _field("document_id", "文档标识", "string", "来源标识、原文地址或内容指纹。"),
    _field("published_at", "发布时间", "datetime", "首次公开或来源报告的发布时间。"),
    _field("available_at", "可用时间", "datetime", "系统当时可得的时间。"),
)
_FUTU_TRADE_DATE = _field("trade_date", "交易日期", "date", "标的市场当地交易日。")
_FUTU_OHLC = tuple(
    _field(key, label, "float", "按标的原报价单位展示。", nullable=True)
    for key, label in (("open", "开盘价"), ("high", "最高价"), ("low", "最低价"))
)
_FUTU_TRADES = (
    _field("previous_close", "昨收价", "float", "沿用接口和所选复权口径。", nullable=True),
    _field("volume", "成交量", "integer", "来源成交数量，股票以股计。", nullable=True),
    _field("amount", "成交额", "float", "沿用标的原报价币种。", nullable=True),
)
_FUTU_CATEGORY = ("行情", "跨市场", "运行观测")
_MANAGED_ITEMS = (
    _managed_item(
        "cn_auction_margin_securities",
        "沪深盘前两融标的核验",
        "tushare",
        "margin_secs",
        "按当日标的名单逐证券交叉核验风险警示，不代表券商授信或可融资额度。",
        ("symbol", "trade_date", "known_at"),
        (
            _SYMBOL,
            _field("trade_date", "交易日期", "date", "交易所标的名单生效日。"),
            _field("exchange", "交易所", "string", "沪市 SSE 或深市 SZSE。"),
            _field("name", "证券简称", "string", "生效日标的名称。"),
            _field("known_at", "接收时间", "datetime", "北京时间，仅用于当日实盘。"),
            _field("source_version", "来源版本", "string", "来源修订及转换版本。"),
        ),
        category=("行情", "中国市场", "股票"),
        documentation_url="https://tushare.pro/document/2?doc_id=326",
    ),
    _managed_item(
        "etf_auction_limits",
        "ETF 每日竞价价格边界",
        "tushare",
        "etf_limit",
        "按交易日期、ETF 代码和实际采集时间记录，供长青红利盘前检查。",
        ("symbol", "trade_date", "known_at"),
        (
            _SYMBOL,
            _field("trade_date", "交易日期", "date", "上海交易日。"),
            _field("pre_close", "参考前收", "decimal", "当日价格边界的参考价。", unit="元/份"),
            _field("up_limit", "涨停价", "decimal", "买入限价上界。", unit="元/份"),
            _field("down_limit", "跌停价", "decimal", "卖出限价下界。", unit="元/份"),
            _field("known_at", "接收时间", "datetime", "北京时间，禁止回填为盘前已知。"),
            _field("source_version", "来源版本", "string", "来源修订及转换版本。"),
        ),
        category=("行情", "中国市场", "ETF"),
        documentation_url="https://tushare.pro/document/2?doc_id=491",
    ),
    _managed_item(
        "futu_etf_auction",
        "国债 ETF 竞价行情和交易状态",
        FUTU_CONNECTOR,
        "snapshot",
        "仅沪市 511010，每个盘前快照一条，供长青红利委托核验。",
        ("symbol", "observed_at", "known_at"),
        (
            _SYMBOL,
            _FUTU_TRADE_DATE,
            _field("observed_at", "报价时间", "datetime", "来源更新时间转北京时间。"),
            _field("known_at", "接收时间", "datetime", "北京时间。"),
            _field("last", "最新价", "decimal", "有报价时的最新价。", unit="元/份", nullable=True),
            _field("suspension", "停牌", "boolean", "来源明确给出的停牌标志。"),
            _field("sec_status", "证券状态", "string", "来源证券状态原值。"),
            _field("source_version", "来源版本", "string", "来源修订及转换版本。"),
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/realtime/market-snapshot",
    ),
    _managed_item(
        "cn_fund_cash_events",
        "场内基金现金分红",
        "tushare",
        "fund_div",
        "每只场内基金每个除息日一条，重复公告按登记、派息日期和金额核对。",
        ("ts_code", "ex_date"),
        (
            _field("ts_code", "基金代码", "string", "带市场后缀的场内基金代码。"),
            _field("ann_date", "公告日", "date", "只允许使用登记日之前或当天披露的分红。"),
            _field("record_date", "登记日", "date", "按登记日收盘份额确认。"),
            _field("ex_date", "除息日", "date", "应收现金生效日。"),
            _field("pay_date", "派息日", "date", "派息到账日。"),
            _field("div_cash", "每份现金红利", "decimal", "每份人民币分红金额。", unit="元"),
        ),
        category=("基金", "公募基金", "分红"),
        documentation_url="https://tushare.pro/document/2?doc_id=120",
    ),
    _managed_item(
        "shareholder_counts",
        "股东户数披露",
        "tushare",
        "stk_holdernumber",
        "每只股票、每个统计日与公告日一条",
        ("symbol", "reporting_period_end", "announced_on"),
        (
            _SYMBOL,
            _field("reporting_period_end", "统计截止日", "date", "股东户数对应的实际截止日期。"),
            _field("announced_on", "公告日", "date", "来源披露的公告日期。"),
            _field(
                "holder_count",
                "股东户数",
                "integer",
                "披露的股东账户户数。",
                nullable=True,
                unit="户",
            ),
            _field("known_at", "可知时间", "datetime", "由来源公告和归档时间共同确定。"),
        ),
        category=("股票", "公司披露", "股东结构"),
        documentation_url="https://tushare.pro/document/2?doc_id=166",
    ),
    _managed_item(
        "ownership_disclosures",
        "股权结构与质押披露",
        "tushare",
        "top10_holders",
        "每只股票、每种披露、每个统计日与可知时点一条",
        ("symbol", "kind", "reporting_period_end", "known_at"),
        (
            _SYMBOL,
            _field("kind", "披露类型", "string", "前十大股东、董监高持股或股权质押。"),
            _field("reporting_period_end", "统计截止日", "date", "披露的持有或质押统计日期。"),
            _field("announced_on", "公告日", "date", "已公布的日期。", nullable=True),
            _field("known_at", "可知时间", "datetime", "根据公告日或实际采集时点确定。"),
        ),
        category=("股票", "公司披露", "股东结构"),
        documentation_url="https://tushare.pro/document/2?doc_id=61",
        alternate_endpoints=(
            ("stk_rewards", "https://tushare.pro/document/2?doc_id=194"),
            ("pledge_stat", "https://tushare.pro/document/2?doc_id=110"),
        ),
    ),
    _managed_item(
        "cross_market_observations",
        "跨市场交易会话与行情",
        "tushare",
        "index_global",
        "每序列、当地交易日、合约与可知版本一条记录",
        ("series_id", "period", "contract", "known_at"),
        (
            _field("series_id", "序列标识", "string", "固定收益率、指数、汇率或期货品种口径。"),
            _field("period", "当地观察日", "date", "原始交易日期，汇率沿用 GMT 日线标签。"),
            _field("contract", "实际期货合约", "string", "期货映射及实际结算合约，其他序列留空。"),
            _field("value", "标准观察值", "float", "按序列固定单位转换的数值。", nullable=True),
            _field(
                "reference_value",
                "前一交易日参考值",
                "float",
                "来源昨收或同一合约的昨结算价。",
                nullable=True,
            ),
            _field("market", "市场时钟", "string", "用于转换至统一时区的区域。"),
            _field("unit", "计量单位", "string", "序列固定单位。"),
            _field("session_end", "会话完成下界", "datetime", "该市场会话完成后的时间下界。"),
            _field("known_at", "可知时间", "datetime", "冻结版本允许进入研究样本的最早时点。"),
            _field("captured_at", "采集时间", "datetime", "原始归档的实际采集时间。"),
            _field("timing_basis", "时间证据", "string", "区分已完成会话与实际采集到的修订。"),
            _field("source_version", "原始版本", "string", "精确原始数据版本。"),
        ),
        category=("行情", "跨市场", "历史研究"),
        documentation_url="https://tushare.pro/document/1?doc_id=211",
        alternate_endpoints=tuple(
            (endpoint, f"https://tushare.pro/document/2?doc_id={doc}")
            for endpoint, doc in (
                ("us_tradecal", 253),
                ("hk_tradecal", 250),
                ("us_tycr", 219),
                ("vix_index", 498),
                ("us_trycr", 220),
                ("fx_midrate", 517),
                ("fx_daily", 179),
                ("shibor", 149),
                ("repo_daily", 256),
                ("fut_daily", 138),
                ("fut_mapping", 189),
            )
        ),
    ),
    _managed_item(
        "equity_index_futures_contract_terms",
        "股指期货实际合约期限",
        "tushare",
        "fut_basic",
        "每一实际合约及可用时点一条记录",
        ("contract", "known_at"),
        (
            _field("contract", "实际合约代码", "string", "中金所股指期货月合约代码。"),
            _field("listed_on", "上市日", "date", "合约可报价的首日。"),
            _field("last_trade_date", "最后交易日", "date", "来源公布的最后交易日。"),
            _field("known_at", "可用时间", "datetime", "采用上市日的中国日终。"),
        ),
        category=("期货", "股指期货", "合约信息"),
        documentation_url="https://tushare.pro/document/2?doc_id=135",
    ),
    _managed_item(
        "equity_index_futures_active_contracts",
        "股指期货主力合约映射",
        "tushare",
        "fut_mapping",
        "每个品种、交易日与可用时点一条记录",
        ("series", "trade_date", "known_at"),
        (
            _field("series", "期货品种", "string", "中金所主力序列代码。"),
            _field("trade_date", "交易日", "date", "主力映射所属交易日。"),
            _field("contract", "实际合约代码", "string", "该日主力映射到的月合约。"),
            _field("known_at", "可用时间", "datetime", "采用所属交易日的中国日终。"),
        ),
        category=("期货", "股指期货", "合约信息"),
        documentation_url="https://tushare.pro/document/2?doc_id=189",
    ),
    _managed_item(
        "macro_release_vintages",
        "宏观发布与修订原值",
        "research_file_import",
        "macro_release_evidence",
        "每指标、统计期与公布版次一条记录",
        ("series_id", "period", "known_at"),
        (
            _field("series_id", "指标标识", "string", "原始公布对应的固定指标。"),
            _field("period", "统计期末", "date", "发布数据对应的统计期或曲线日。"),
            _field("value", "标准原值", "float", "按来源固定单位转换后的公布值。"),
            _field("unit", "计量单位", "string", "指标固定单位。"),
            _field("published_on", "原始发布日期", "date", "实际原文公布日期。"),
            _field("published_at", "发布时间", "datetime", "来源精确时点。", nullable=True),
            _field("edition", "发布版次", "string", "首次发布或已公开修订。"),
            _field("evidence_url", "原始发布出处", "string", "可核验官方原文地址。"),
            _field("known_at", "可知时间", "datetime", "精确发布时间或发布日期的中国日终。"),
            _field("source_version", "原始版本", "string", "实际归档的发布证据版本。"),
        ),
        category=("宏观经济", "中国", "历史研究"),
        documentation_url="https://www.stats.gov.cn/",
    ),
    _managed_item(
        "etf_product_snapshots",
        "ETF 产品与跟踪基准",
        "tushare",
        "etf_basic",
        "每只 ETF、每个采集时点一条",
        ("symbol", "observation_date", "known_at"),
        (
            _SYMBOL,
            _field("observation_date", "采集日期", "date", "实际采集的中国日期。"),
            _field("benchmark_id", "基准代码", "string", "原始登记的指数代码。", nullable=True),
            _field("investment_channel", "投资通道", "string", "来源登记的境内或 QDII。"),
            _field("listing_status", "上市状态", "string", "采集时可见的上市状态。"),
            _field("listed_on", "上市日期", "date", "ETF 初次上市日。", nullable=True),
            _field("delisted_on", "退市日期", "date", "可核验的退市日。", nullable=True),
            _field("known_at", "可知时间", "datetime", "确认已获取该产品记录的采集时间。"),
            _field("source_version", "原始版本", "string", "固定的 ETF 产品原始记录。"),
        ),
        category=("行情", "中国市场", "ETF"),
        documentation_url="https://tushare.pro/document/2?doc_id=385",
    ),
    _managed_item(
        "etf_daily_sizes",
        "ETF 日度份额与净资产",
        "tushare",
        "etf_share_size",
        "每只 ETF、每个交易日和采集时点一条",
        ("symbol", "trade_date", "known_at"),
        (
            _SYMBOL,
            _field("trade_date", "交易日期", "date", "份额和规模实际对应的日期。"),
            _field(
                "outstanding_units",
                "总份额",
                "float",
                "交易所总份额。",
                unit="份",
                nullable=True,
            ),
            _field(
                "net_assets",
                "净资产规模",
                "float",
                "交易所公布的规模。",
                unit="元",
                nullable=True,
            ),
            _field("known_at", "可知时间", "datetime", "数据对应交易日之后的实际采集时间。"),
            _field("source_version", "原始版本", "string", "固定的交易所原始规模记录。"),
        ),
        category=("行情", "中国市场", "ETF"),
        documentation_url="https://tushare.pro/document/2?doc_id=408",
    ),
    _managed_item(
        "etf_iopv_quotes",
        "深市 ETF 同记录参考净值",
        "tushare",
        "rt_etf_sz_iopv",
        "每只 ETF、每个报价及采集时点一条",
        ("symbol", "trade_date", "quote_at", "known_at"),
        (
            _SYMBOL,
            _field("trade_date", "交易日期", "date", "报价的中国交易日。"),
            _field("quote_at", "报价时间", "datetime", "来源同一条行情的时间。"),
            _field(
                "price",
                "市场价格",
                "float",
                "同一条行情的最近价。",
                unit="元/份",
                nullable=True,
            ),
            _field("iopv", "参考净值", "float", "同一条行情的 IOPV。", unit="元/份", nullable=True),
            _field("known_at", "可知时间", "datetime", "系统实际获得这条报价的时间。"),
            _field("source_version", "原始版本", "string", "固定的交易所原始报价记录。"),
        ),
        category=("行情", "中国市场", "ETF"),
        documentation_url="https://tushare.pro/document/2?doc_id=454",
    ),
    _managed_item(
        "etf_equity_portfolio_snapshots",
        "ETF 股票持仓披露",
        "tushare",
        "fund_portfolio",
        "每只 ETF、每个报告期和披露版次一条",
        ("symbol", "reporting_period", "known_at"),
        (
            _SYMBOL,
            _field("reporting_period", "报告期末", "date", "持仓对应的定期报告期末。"),
            _field("published_on", "披露日期", "date", "原始公告日期。"),
            _field(
                "complete_equity_sleeve",
                "股票持仓完整",
                "boolean",
                "核验股票代码、市值及权重。完整持仓明细可用于因子计算。",
            ),
            _field("disclosed_weight_sum", "披露股票权重", "float", "持仓权重之和。", unit="比率"),
            _field(
                "members",
                "股票成分",
                "string",
                "固定版本的成分列表按 JSON 投影，含证券代码、市值（元）与股票部分内的权重比率。",
            ),
            _field("known_at", "可知时间", "datetime", "披露日终或修订的实际采集时点。"),
            _field("source_version", "原始版本", "string", "固定的持仓披露原始记录。"),
        ),
        category=("行情", "中国市场", "ETF"),
        documentation_url="https://tushare.pro/document/2?doc_id=121",
    ),
    _managed_item(
        "etf_fee_schedules",
        "ETF 合同费率",
        "research_file_import",
        "etf_fee_evidence",
        "每只 ETF、每段费率生效期和可知时间一条",
        ("symbol", "effective_from", "known_at"),
        (
            _SYMBOL,
            _field("effective_from", "生效日期", "date", "管理费和托管费约定生效日。"),
            _field("effective_to", "结束日期", "date", "区间结束日不计入。", nullable=True),
            _field("published_on", "公布日期", "date", "费率条款的实际公布日期。"),
            _field("source_url", "合同原文", "string", "费率对应的官方合同原文地址。"),
            _field("management_rate", "管理费率", "float", "年度管理费率。", unit="年比率"),
            _field("custody_rate", "托管费率", "float", "年度托管费率。", unit="年比率"),
            _field("known_at", "可知时间", "datetime", "合同费率公布日期的中国日终。"),
            _field("source_version", "原始版本", "string", "固定的合同证据版本。"),
        ),
        category=("研究资料", "外部证据", "ETF"),
    ),
    _managed_item(
        "futu_instrument_identity",
        "富途证券标识",
        FUTU_CONNECTOR,
        "stock_basicinfo",
        "每证券一条记录",
        ("symbol",),
        (
            _SYMBOL,
            _field("stock_id", "富途证券 ID", "integer", "富途分配的稳定证券标识。"),
            _field("kind", "品类", "string", "股票、场内基金或指数。"),
            _field("listed_on", "上市日期", "date", "证券市场当地上市日。", nullable=True),
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/basic-data/stock-basicinfo",
    ),
    _managed_item(
        "futu_trading_sessions",
        "富途交易日历",
        FUTU_CONNECTOR,
        "trading_days",
        "每市场每交易日一条记录",
        ("market", "day"),
        (
            _field("market", "市场", "string", "富途市场前缀。"),
            _field("day", "交易日期", "date", "标的市场当地交易日。"),
            _field("session_type", "交易日类型", "string", "全日、上午或下午交易。"),
            _field("trade_seconds", "交易总秒数", "integer", "富途日历提供的原始秒数。"),
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/basic-data/trading-days",
    ),
    _managed_item(
        "futu_minute_bars",
        "富途一分钟行情",
        FUTU_CONNECTOR,
        "history_kline",
        "每证券每分钟每复权口径一条记录",
        ("symbol", "bar_time", "adjustment"),
        (
            _SYMBOL,
            _FUTU_TRADE_DATE,
            _field("bar_time", "分钟时间", "datetime", "富途时间戳，统一输出 UTC。"),
            _field("adjustment", "复权口径", "string", "不复权、前复权或后复权。"),
            _field("received_at", "接收时间", "datetime", "本系统收到该记录的 UTC 时点。"),
            _field("endpoint", "来源接口", "string", "当前或历史 K 线接口。"),
            *(
                _field(key, label, "float", "按标的原报价单位及请求复权口径展示。")
                for key, label in (
                    ("open", "开盘价"),
                    ("high", "最高价"),
                    ("low", "最低价"),
                    ("close", "收盘价"),
                )
            ),
            *_FUTU_TRADES,
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/basic-data/history-kline",
        alternate_endpoints=(
            ("cur_kline", "https://open.futunn.com/zh-cn/api/quote/realtime/cur-kline"),
        ),
    ),
    _managed_item(
        "futu_market_snapshots",
        "富途行情快照",
        FUTU_CONNECTOR,
        "snapshot",
        "每证券每来源报价时点一条记录",
        ("symbol", "observed_at"),
        (
            _SYMBOL,
            _FUTU_TRADE_DATE,
            _field("name", "证券名称", "string", "优先使用来源提供的简体中文名称。", nullable=True),
            _field("observed_at", "来源观察时点", "datetime", "富途更新时间，统一输出 UTC。"),
            _field("last", "最新价格", "float", "按标的原报价单位展示。", nullable=True),
            *_FUTU_OHLC,
            *_FUTU_TRADES,
        ),
        category=("行情", "跨市场", "运行观测"),
        documentation_url="https://open.futunn.com/zh-cn/api/quote/realtime/market-snapshot",
    ),
    _managed_item(
        "futu_current_chart_bars",
        "富途盘中周期 K 线",
        FUTU_CONNECTOR,
        "cur_kline",
        "每证券每周期每复权口径的最新观测",
        ("symbol", "period", "bar_time", "adjustment"),
        (
            _SYMBOL,
            _FUTU_TRADE_DATE,
            _field("period", "周期", "string", "日、周、月、季或年。"),
            _field("bar_time", "来源 K 线时点", "datetime", "来源时间戳，统一输出 UTC。"),
            _field("adjustment", "复权口径", "string", "不复权或富途前复权。"),
            _field("received_at", "接收时间", "datetime", "本系统收到该观测的 UTC 时点。"),
            *(
                _field(key, label, "float", "沿用原报价单位和请求复权口径。")
                for key, label in (
                    ("open", "开盘价"),
                    ("high", "最高价"),
                    ("low", "最低价"),
                    ("close", "收盘价"),
                )
            ),
            *_FUTU_TRADES,
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/realtime/cur-kline",
    ),
    _managed_item(
        "futu_order_books",
        "富途实时买卖盘",
        FUTU_CONNECTOR,
        "order_book",
        "每标的、交易场所、买卖方向和价位的盘中观测",
        ("symbol", "received_at", "exchange", "side", "price"),
        (
            _SYMBOL,
            _field("exchange", "交易场所", "string", "空值表示来源提供的合单盘口。"),
            _field("side", "买卖方向", "string", "表示买入或卖出委托。"),
            _field("price", "委托价格", "float", "使用交易标的原币及未复权报价。"),
            _field("quantity", "档位数量", "float", "按来源数量精度还原。"),
            _field("order_count", "档位笔数", "integer", "实际下发时展示。", nullable=True),
            _field("observed_at", "交易所时点", "datetime", "来源毫秒时间戳。", nullable=True),
            _field("received_at", "接收时间", "datetime", "受管接口实际取得行情的时点。"),
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/realtime/order-book",
    ),
    _managed_item(
        "futu_recent_ticks",
        "富途盘中逐笔成交",
        FUTU_CONNECTOR,
        "rt_ticker",
        "每标的每来源成交序号一条盘中成交",
        ("symbol", "traded_at", "sequence"),
        (
            _SYMBOL,
            _field("sequence", "成交序号", "string", "按来源原值保留完整精度。"),
            _field("traded_at", "成交时间", "datetime", "来源毫秒时间戳。"),
            _field("price", "成交价", "float", "使用交易标的原币及未复权报价。"),
            _field("quantity", "成交数量", "float", "按来源成交量精度还原。"),
            _field("amount", "成交额", "float", "使用标的原币。", nullable=True),
            _field("side", "成交方向", "string", "按富途的买、卖、中性分类展示。"),
            _field("tick_type", "成交类型", "string", "富途逐笔成交类型。", nullable=True),
            _field("received_at", "接收时间", "datetime", "受管接口实际取得行情的时点。"),
        ),
        category=_FUTU_CATEGORY,
        documentation_url="https://open.futunn.com/zh-cn/api/quote/realtime/rt-ticker",
    ),
    _managed_item(
        "futu_daily_bars",
        "富途历史日 K 线",
        FUTU_CONNECTOR,
        "history_kline",
        "每证券每交易日每复权口径一条记录",
        ("symbol", "trade_date", "adjustment"),
        (
            _SYMBOL,
            _FUTU_TRADE_DATE,
            _field("adjustment", "复权口径", "string", "不复权、前复权或后复权。"),
            _field("bar_time", "来源日 K 时点", "datetime", "来源时间戳，统一输出 UTC。"),
            *(
                _field(key, label, "float", "按标的原报价单位及请求复权口径展示。")
                for key, label in (
                    ("open", "开盘价"),
                    ("high", "最高价"),
                    ("low", "最低价"),
                    ("close", "收盘价"),
                )
            ),
            *_FUTU_TRADES,
        ),
        category=("行情", "跨市场", "运行观测"),
        documentation_url="https://open.futunn.com/zh-cn/api/quote/basic-data/history-kline",
    ),
    _managed_item(
        "global_market_quotes",
        "全球资产公开报价",
        "sina_finance",
        "global_quotes",
        "每标的最新一条观测",
        ("code",),
        (
            _SERIES_CODE,
            _SOURCE_UNIT,
            _field("observed_at", "报价时间", "string", "来源报价时点。", nullable=True),
            _field("price", "最新价格", "float", "按来源报价单位展示。", nullable=True),
            _field(
                "change_pct", "涨跌幅", "float", "来源报价变动百分数。", nullable=True, unit="%"
            ),
        ),
    ),
    *(
        _managed_item(
            code, name, connector, endpoint, "每指标每观察期一条记录", ("code", "date"), _SERIES
        )
        for code, name, connector, endpoint in (
            ("ecb_reference_fx", "欧洲央行参考汇率", "ecb", "reference_fx"),
            ("ecb_policy_rates", "欧洲央行政策利率", "ecb", "policy_rates"),
            ("ecb_balance_sheet", "欧洲央行资产负债表", "ecb", "balance_sheet"),
            ("eia_oil_spot", "原油现货价格", "eia", "oil_spot"),
            ("ny_fed_reference_rates", "纽约联储参考利率", "ny_fed", "reference_rates"),
            ("fed_balance_sheet", "美联储资产负债表", "federal_reserve", "balance_sheet"),
        )
    ),
    *(
        _managed_item(
            code,
            name,
            connector,
            endpoint,
            "每日期每期限一条记录",
            ("date", "months"),
            _YIELD_CURVE,
        )
        for code, name, connector, endpoint in (
            ("cn_sovereign_curve", "中国国债收益率曲线", "china_bond", "sovereign_curve"),
            ("us_nominal_curve", "美国国债名义收益率曲线", "us_treasury", "nominal_curve"),
            ("us_real_curve", "美国国债实际收益率曲线", "us_treasury", "real_curve"),
            ("jp_sovereign_curve", "日本国债收益率曲线", "japan_mof", "sovereign_curve"),
        )
    ),
    *(
        _managed_item(code, name, "tushare", endpoint, grain, keys, fields, category=_MARKET)
        for code, name, endpoint, grain, keys, fields in (
            (
                "cn_a_intraday_quotes",
                "A 股盘中报价",
                "rt_k",
                "每证券每观测时点一条记录",
                ("symbol", "observed_at"),
                (_SYMBOL, _field("observed_at", "观察时点", "datetime", "行情采集时点。"), _PRICE),
            ),
            (
                "cn_a_risk_warning_flags",
                "A 股风险警示标记",
                "stock_st",
                "每证券每交易日一条记录",
                ("symbol", "date"),
                (
                    _SYMBOL,
                    _DATE,
                    _field("type", "风险警示类型", "string", "当日历史风险警示标签。"),
                ),
            ),
            (
                "cn_index_valuation_observations",
                "指数日度估值",
                "index_dailybasic",
                "每指数每交易日一条记录",
                ("symbol", "date"),
                (
                    _SYMBOL,
                    _DATE,
                    _field("pe", "市盈率", "float", "按来源估值口径。", nullable=True),
                ),
            ),
            (
                "cn_sw_index_observations",
                "申万行业指数日行情",
                "sw_daily",
                "每行业指数每交易日一条记录",
                ("symbol", "date"),
                (_SYMBOL, _DATE, _PRICE),
            ),
            (
                "cn_treasury_futures_observations",
                "国债期货日行情",
                "fut_daily",
                "每合约每交易日一条记录",
                ("symbol", "date"),
                (_SYMBOL, _DATE, _field("settlement", "结算价", "float", "交易所公布的日结算价。")),
            ),
            (
                "cn_analyst_forecast_observations",
                "分析师盈利预测",
                "report_rc",
                "每证券每份报告每预测期一条记录",
                ("symbol", "report_date", "report_title", "forecast_period"),
                (
                    _SYMBOL,
                    _field("report_date", "报告日期", "date", "预测报告发布日期。"),
                    _field("report_title", "报告标题", "string", "来源报告标题。"),
                    _field("forecast_period", "预测财务期", "string", "预测所属财务期。"),
                    _field(
                        "eps",
                        "预测每股收益",
                        "float",
                        "统一比较相同财务期。",
                        nullable=True,
                        unit="元/股",
                    ),
                ),
            ),
        )
    ),
    _managed_item(
        "wind_all_a_daily_bars",
        "万得全 A 日线",
        "wind_indices",
        "all_a_daily_bars",
        "每指数每交易日一条记录",
        ("symbol", "date"),
        (_SYMBOL, _DATE, _PRICE),
        category=_MARKET,
    ),
    _managed_item(
        "wind_all_a_profile",
        "万得全 A 指数资料",
        "wind_indices",
        "all_a_profile",
        "每指数一份资料",
        ("symbol",),
        (_SYMBOL,),
        category=_MARKET,
    ),
    _managed_item(
        "sse_b_share_reference",
        "沪市 B 股名称",
        "sse_public",
        "b_share_listing",
        "每证券一条资料",
        ("symbol",),
        (_SYMBOL, _field("name", "证券名称", "string", "交易所公布简称。")),
        category=_MARKET,
    ),
    _managed_item(
        "external_news_documents",
        "外部资讯与公告文件",
        "news_file_import",
        "news_csv",
        "每来源文档一条记录",
        ("publisher", "document_id"),
        _DISCLOSURE,
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "cn_policy_csrc_notices",
        "政策资金 · 证监会公开要闻",
        "csrc_public",
        "policy_notices",
        "每条证监会要闻一行",
        ("url",),
        (
            _field("url", "原文链接", "string", "证监会官网公开要闻原文链接。"),
            _field("title", "公告标题", "string", "官网要闻列表提供的标题。"),
            _field("published_at", "披露时间", "datetime", "官网要闻列表提供的北京时间。"),
        ),
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "cn_policy_stock_holders",
        "政策资金 · 个股前十大流通股东",
        "tushare",
        "top10_floatholders",
        "每只股票、报告期、公告日期及原文股东一行",
        ("symbol", "report_on", "disclosed_on", "holder"),
        (
            _SYMBOL,
            _field("report_on", "报告期末", "date", "前十大流通股东持股所属日期。"),
            _field("disclosed_on", "公告日期", "date", "披露该报告期数据的公告日期。"),
            _field("holder", "披露股东", "string", "上市公司报告披露的实名股东。"),
            _field("shares", "持股数", "decimal", "报告期末披露的持股数。", unit="股"),
            _field("float_ratio", "流通股占比", "decimal", "来源百分数转换为比率。", nullable=True),
        ),
        category=_KNOWLEDGE,
        documentation_url="https://tushare.pro/document/2?doc_id=62",
    ),
    _managed_item(
        "cn_policy_etf_shares",
        "政策资金 · 宽基 ETF 份额",
        "tushare",
        "fund_share",
        "每只基金和交易日一行",
        ("symbol", "trade_date"),
        (
            _SYMBOL,
            _field("trade_date", "变动日期", "date", "基金总份额对应交易日。"),
            _field(
                "shares",
                "基金份额",
                "decimal",
                "来源万份转换为份，保留缺值。",
                nullable=True,
                unit="份",
            ),
        ),
        category=_MARKET,
        documentation_url="https://tushare.pro/document/2?doc_id=207",
    ),
    _managed_item(
        "policy_capital_disclosures",
        "政策资金公开披露",
        "policy_public_disclosure",
        "verified_disclosures",
        "每核验文档一条记录",
        ("publisher", "document_id"),
        _DISCLOSURE,
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "policy_capital_evidence_import",
        "政策资金研究证据",
        "research_file_import",
        "policy_capital_packet",
        "每冻结研究文件一条记录",
        ("publisher", "document_id"),
        _DISCLOSURE,
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "market_reference_import",
        "市场主数据与交易制度文件",
        "research_file_import",
        "market_master_csv",
        "每组同源主数据文件一条记录",
        ("publisher", "document_id"),
        _DISCLOSURE,
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "market_validation_archive_input",
        "历史市场验证固定证据",
        "research_file_import",
        "market_validation_v1",
        "每固定实验输入一条记录",
        ("publisher", "document_id"),
        _DISCLOSURE,
        category=_KNOWLEDGE,
    ),
    _managed_item(
        "broker_statement_facts",
        "券商报表事实",
        "broker_statement_file",
        "broker_statement",
        "每账户每原始报表一条登记记录",
        ("broker_type", "account_id", "content_sha256"),
        (
            _field("broker_type", "券商", "string", "实际提供报表的券商。"),
            _field("account_id", "账本账户", "string", "持有报表的私有账本账户。"),
            _field("content_sha256", "报表指纹", "string", "原始导入内容的 SHA-256。"),
            _field(
                "contracts",
                "未清融资合约",
                "string",
                "券商对账日私有合约明细，按 FinancingContract 校验编号、证券、"
                "买入日、有效到期日、剩余本金（人民币元）与展期状态。",
                nullable=True,
                format_="JSON",
            ),
            _field(
                "unpaid_interest",
                "未付利息",
                "decimal",
                "券商对账日未付利息，仅用于所属账户还款核对。",
                nullable=True,
                unit="元",
            ),
        ),
        category=("账户数据", "券商报表", "实际流水"),
    ),
)
STANDARD_DATA_ITEMS += _MANAGED_ITEMS


def validate_standard_data_source_assignments(
    items: tuple[StandardDataItem, ...],
) -> None:
    """禁止标准数据运行时回退或交叉核验，仅允许固定来源或显式字段组合。"""

    for item in items:
        if not item.sources:
            raise ValueError(f"标准数据 {item.code} 必须声明来源 API。")
        identities = [(binding.connector_code, binding.api_name) for binding in item.sources]
        if len(identities) != len(set(identities)):
            raise ValueError(f"标准数据 {item.code} 的来源 API 不能重复。")
        connectors = {binding.connector_code for binding in item.sources}
        if not connectors <= {"tushare", "akshare", *MANAGED_SOURCE_CONNECTORS}:
            raise ValueError(f"标准数据 {item.code} 包含未受支持的数据源。")
        if len(connectors) == 1:
            if any(binding.role != "primary" for binding in item.sources):
                raise ValueError(f"标准数据 {item.code} 的单数据源绑定只能使用 primary 角色。")
            continue
        if connectors != {"tushare", "akshare"} or any(
            binding.role != "component" for binding in item.sources
        ):
            raise ValueError(
                f"标准数据 {item.code} 跨 TuShare/AKShare 时必须声明为 component 字段组合。"
            )


validate_standard_data_source_assignments(STANDARD_DATA_ITEMS)


def _build_source_references() -> Mapping[tuple[str, str], tuple[StandardDataSourceReference, ...]]:
    references: dict[tuple[str, str], list[StandardDataSourceReference]] = {}
    for item in STANDARD_DATA_ITEMS:
        for source in item.sources:
            key = (source.connector_code, source.api_name)
            reference = StandardDataSourceReference(
                item_code=item.code,
                item_name=item.name,
            )
            if reference not in references.setdefault(key, []):
                references[key].append(reference)
    return MappingProxyType(
        {
            key: tuple(sorted(values, key=lambda value: value.item_code))
            for key, values in references.items()
        }
    )


def _build_source_replica_asset_keys() -> Mapping[tuple[str, str], tuple[str, ...]]:
    asset_keys: dict[tuple[str, str], set[str]] = {}
    for item in STANDARD_DATA_ITEMS:
        if item.update_policy.storage_mode != "persisted":
            continue
        for source in item.sources:
            asset_keys.setdefault((source.connector_code, source.api_name), set()).add(
                source.source_replica_asset_key or f"l1_{source.connector_code}_{source.api_name}"
            )
    return MappingProxyType({key: tuple(sorted(values)) for key, values in asset_keys.items()})


STANDARD_DATA_ITEMS_BY_CODE = MappingProxyType({item.code: item for item in STANDARD_DATA_ITEMS})
STANDARD_DATA_SOURCE_REFERENCES_BY_API = _build_source_references()
STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API = _build_source_replica_asset_keys()
STANDARD_DATA_TIME_FIELDS = MappingProxyType(
    {
        "cn_a_instruments": "effective_date",
        "cn_a_trade_calendar": "calendar_date",
        "cn_a_daily_bars": "trade_date",
        "cn_a_daily_valuation": "trade_date",
        "cn_a_name_history": "valid_from",
        "cn_a_suspensions": "trade_date",
        "cn_a_price_limits": "trade_date",
        "cn_a_money_flows": "trade_date",
        "cn_a_margin_details": "trade_date",
        "exchange_margin_balances": "trade_date",
        "cn_a_share_float": "float_date",
        "cn_a_earnings_forecasts": "period_end",
        "cn_a_earnings_express": "period_end",
        "cn_a_announcements": "published_at",
        "cn_a_adjustment_factors": "effective_date",
        "cn_a_financial_indicators": "period_end",
        "cn_a_financial_facts": "period_end",
        "cn_a_corporate_actions": "announcement_date",
        "cn_index_master": "list_date",
        "cn_index_daily_bars": "trade_date",
        "cn_index_constituents": "effective_date",
        "cn_a_industry_memberships": "valid_from",
        "cn_fund_master": "effective_date",
        "cn_fund_daily_bars": "trade_date",
        "cn_fund_nav": "nav_date",
        "cn_fund_adjustment_factors": "effective_date",
        "cn_macro_indicators": "period",
        "interest_rates": "rate_date",
    }
)


def _storage_strategy(
    *,
    shape: Literal[
        "small_snapshot",
        "append_timeseries",
        "mutable_series",
        "revisioned_facts",
        "effective_intervals",
        "small_revisioned_series",
        "document_index",
    ],
    write_mode: Literal["snapshot_replace", "upsert_by_primary_key", "append_revision"],
    primary_key_fields: tuple[str, ...],
    entity_key_fields: tuple[str, ...],
    time_field: str | None,
    partition_timezone: str = "Asia/Shanghai",
    partition_granularity: Literal["none", "month", "year"],
    coverage_mode: Literal["snapshot", "partition"],
    l1_request_scope: Literal[
        "global_snapshot",
        "market_snapshot",
        "entity_range",
        "series_range",
    ],
) -> StandardDataStorageStrategy:
    key_text = " + ".join(primary_key_fields)
    if write_mode == "snapshot_replace":
        duplicate_detection = (
            f"同一 Snapshot generation 内以 {key_text} 判重；"
            "新 generation 提交新对象，旧版本由 Snapshot 引用保留。"
        )
    elif write_mode == "append_revision":
        duplicate_detection = (
            f"以 {key_text} 判定同一版本；完全相同键幂等忽略，新的公告或 known_at 作为新修订追加。"
        )
    else:
        duplicate_detection = (
            f"写入不可变分区前以 {key_text} 校验唯一性并幂等合并；不逐行覆盖旧分区。"
        )
    load_mode: Literal[
        "snapshot_replace",
        "append_partition",
        "mutable_window",
        "revision_append",
    ] = (
        "snapshot_replace"
        if coverage_mode == "snapshot"
        else "revision_append"
        if write_mode == "append_revision"
        else "mutable_window"
        if shape == "mutable_series"
        else "append_partition"
    )
    missing_range_rule = (
        "按对象、整项或市场 Snapshot generation 判断是否已完整存储；"
        "失效时从原始数据副本重新生成对应范围的完整快照。"
        if coverage_mode == "snapshot"
        else "先把请求对齐为完整日/月/年自然分区，再按对象 + partition_key 精确检查；"
        "缺失或过期分区整块请求一次 L1，允许首尾有界过取，分区内按业务主键幂等合并。"
    )
    if coverage_mode == "snapshot":
        logical_partition_fields: tuple[str, ...] = ("snapshot",)
        physical_partition_fields: tuple[str, ...] = ()
        logical_partition_rule = (
            "逻辑请求键固定为 snapshot=all；每个对象、整项或整市场 scope 分别作为一个完整代次检查。"
        )
        physical_partition_rule = (
            "不按业务字段切目录；每个 Snapshot generation 独立提交，可压实为少量 Parquet 文件。"
        )
    else:
        assert time_field is not None and partition_granularity != "none"
        bucket_field = partition_granularity
        logical_partition_fields = tuple((*entity_key_fields, bucket_field))
        physical_partition_fields = (bucket_field,)
        logical_partition_rule = (
            " + ".join(logical_partition_fields)
            + " 组成逻辑请求键；对象维度与完整自然时间桶共同决定是否需要向下层请求。"
        )
        physical_partition_rule = (
            f"Parquet 仅按 {bucket_field} 切分，并在分区内按业务键排序；"
            "不按单证券、单指数或单基金生成物理文件。"
        )
    lookup_index_fields = tuple(
        dict.fromkeys(
            (*entity_key_fields, *((time_field,) if time_field else ()), *primary_key_fields)
        )
    )
    return StandardDataStorageStrategy(
        shape=shape,
        write_mode=write_mode,
        load_mode=load_mode,
        primary_key_fields=primary_key_fields,
        entity_key_fields=entity_key_fields,
        time_field=time_field,
        partition_timezone=partition_timezone,
        partition_granularity=partition_granularity,
        coverage_mode=coverage_mode,
        logical_partition_fields=logical_partition_fields,
        physical_partition_fields=physical_partition_fields,
        logical_partition_rule=logical_partition_rule,
        physical_partition_rule=physical_partition_rule,
        lookup_index_fields=lookup_index_fields,
        l1_request_scope=l1_request_scope,
        duplicate_detection=duplicate_detection,
        missing_range_rule=missing_range_rule,
    )


# 每个 persisted L2 项必须显式登记；禁止按分类或字段名静默推断存储策略。
STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE = MappingProxyType(
    {
        "cn_a_instruments": _storage_strategy(
            shape="small_snapshot",
            write_mode="snapshot_replace",
            primary_key_fields=("ts_code",),
            entity_key_fields=("ts_code",),
            time_field=None,
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="global_snapshot",
        ),
        "exchange_margin_balances": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=("exchange", "trade_date", "known_at"),
            entity_key_fields=("exchange",),
            time_field="trade_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_trade_calendar": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("exchange", "calendar_date"),
            entity_key_fields=("exchange",),
            time_field="calendar_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_daily_bars": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_daily_valuation": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_name_history": _storage_strategy(
            shape="effective_intervals",
            write_mode="append_revision",
            primary_key_fields=("ts_code", "valid_from", "name"),
            entity_key_fields=("ts_code",),
            time_field="valid_from",
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="entity_range",
        ),
        "cn_a_suspensions": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date", "status"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_price_limits": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_money_flows": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_margin_details": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_share_float": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=(
                "ts_code",
                "float_date",
                "announcement_date",
                "holder_name",
            ),
            entity_key_fields=("ts_code",),
            time_field="float_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_earnings_forecasts": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=(
                "ts_code",
                "period_end",
                "announcement_date",
                "forecast_type",
            ),
            entity_key_fields=("ts_code",),
            time_field="period_end",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_earnings_express": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=("ts_code", "period_end", "known_at"),
            entity_key_fields=("ts_code",),
            time_field="period_end",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_announcements": _storage_strategy(
            shape="document_index",
            write_mode="append_revision",
            primary_key_fields=("ts_code", "published_at", "title"),
            entity_key_fields=("ts_code",),
            time_field="published_at",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_adjustment_factors": _storage_strategy(
            shape="mutable_series",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "effective_date"),
            entity_key_fields=("ts_code",),
            time_field="effective_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_financial_indicators": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=("ts_code", "period_end", "announcement_date"),
            entity_key_fields=("ts_code",),
            time_field="period_end",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_financial_facts": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=(
                "ts_code",
                "period_end",
                "statement_type",
                "line_item",
                "known_at",
            ),
            entity_key_fields=("ts_code",),
            time_field="period_end",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_corporate_actions": _storage_strategy(
            shape="revisioned_facts",
            write_mode="append_revision",
            primary_key_fields=(
                "ts_code",
                "period_end",
                "event_type",
                "announcement_date",
                "known_at",
            ),
            entity_key_fields=("ts_code",),
            time_field="announcement_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_index_master": _storage_strategy(
            shape="small_snapshot",
            write_mode="snapshot_replace",
            primary_key_fields=("index_code",),
            entity_key_fields=("index_code",),
            time_field=None,
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="market_snapshot",
        ),
        "cn_index_daily_bars": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("index_code", "trade_date"),
            entity_key_fields=("index_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_index_constituents": _storage_strategy(
            shape="effective_intervals",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("index_code", "effective_date", "ts_code"),
            entity_key_fields=("index_code",),
            time_field="effective_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_a_industry_memberships": _storage_strategy(
            shape="effective_intervals",
            write_mode="append_revision",
            primary_key_fields=(
                "classification_version",
                "industry_code",
                "ts_code",
                "valid_from",
            ),
            entity_key_fields=("classification_version", "industry_code", "ts_code"),
            time_field="valid_from",
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="market_snapshot",
        ),
        "cn_fund_master": _storage_strategy(
            shape="small_snapshot",
            write_mode="snapshot_replace",
            primary_key_fields=("ts_code",),
            entity_key_fields=("ts_code",),
            time_field=None,
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="market_snapshot",
        ),
        "cn_fund_daily_bars": _storage_strategy(
            shape="append_timeseries",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "trade_date"),
            entity_key_fields=("ts_code",),
            time_field="trade_date",
            partition_granularity="month",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_fund_nav": _storage_strategy(
            shape="mutable_series",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "nav_date"),
            entity_key_fields=("ts_code",),
            time_field="nav_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_fund_adjustment_factors": _storage_strategy(
            shape="mutable_series",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("ts_code", "effective_date"),
            entity_key_fields=("ts_code",),
            time_field="effective_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="entity_range",
        ),
        "cn_macro_indicators": _storage_strategy(
            shape="small_revisioned_series",
            write_mode="append_revision",
            primary_key_fields=("indicator_code", "period", "published_at"),
            entity_key_fields=(),
            time_field="period",
            partition_granularity="none",
            coverage_mode="snapshot",
            l1_request_scope="global_snapshot",
        ),
        "interest_rates": _storage_strategy(
            shape="small_revisioned_series",
            write_mode="upsert_by_primary_key",
            primary_key_fields=("curve_code", "tenor", "rate_date"),
            entity_key_fields=(),
            time_field="rate_date",
            partition_granularity="year",
            coverage_mode="partition",
            l1_request_scope="series_range",
        ),
    }
)


def validate_standard_data_storage_strategies(items: tuple[StandardDataItem, ...]) -> None:
    persisted = {
        item.code: item for item in items if item.update_policy.storage_mode == "persisted"
    }
    if set(STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE) != set(persisted):
        missing = sorted(set(persisted) - set(STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE))
        extra = sorted(set(STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE) - set(persisted))
        raise ValueError(f"L2 存储策略未逐项闭合；缺少={missing}，多余={extra}。")
    for code, item in persisted.items():
        strategy = STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE[code]
        fields = {field.name for field in item.fields}
        if strategy.primary_key_fields != item.primary_key:
            raise ValueError(f"{code} 的存储主键必须与标准契约 primary_key 完全一致。")
        referenced = set(strategy.primary_key_fields) | set(strategy.entity_key_fields)
        if strategy.time_field is not None:
            referenced.add(strategy.time_field)
        missing_fields = referenced - fields
        if missing_fields:
            raise ValueError(f"{code} 的存储策略引用未知字段：{sorted(missing_fields)}。")
        if strategy.coverage_mode == "partition":
            if strategy.time_field != item.query_time_field:
                raise ValueError(f"{code} 的固定分区时间字段必须等于 query_time_field。")
            if strategy.time_field not in strategy.primary_key_fields:
                raise ValueError(f"{code} 的固定分区时间字段必须进入业务主键。")
            if bool(strategy.entity_key_fields) != item.update_policy.requires_object_ids:
                raise ValueError(f"{code} 的对象分区字段必须与实际请求对象要求一致。")
            if not strategy.entity_key_fields and item.update_policy.storage_scope != "global":
                raise ValueError(f"{code} 的无对象时间序列必须使用 global 请求范围。")
            if strategy.partition_granularity == "none":
                raise ValueError(f"{code} 的固定分区数据必须声明 month 或 year。")
            expected_bucket = strategy.partition_granularity
            if strategy.logical_partition_fields != (
                *strategy.entity_key_fields,
                expected_bucket,
            ):
                raise ValueError(f"{code} 的逻辑请求分区必须由对象字段和一个时间桶组成。")
            if strategy.physical_partition_fields != (expected_bucket,):
                raise ValueError(f"{code} 的物理存储只能按一个自然时间桶切分。")
        elif strategy.partition_granularity != "none" and code != "cn_a_industry_memberships":
            raise ValueError(f"{code} 的 Snapshot 存储不能生成碎时间分区。")
        elif (
            strategy.logical_partition_fields != ("snapshot",) or strategy.physical_partition_fields
        ):
            raise ValueError(f"{code} 的 Snapshot 必须使用单一逻辑键且不切物理目录。")
        if not 1 <= len(strategy.logical_partition_fields) <= 3:
            raise ValueError(f"{code} 的逻辑请求分区必须在 1 到 3 维之间。")
        if len(strategy.physical_partition_fields) > 3:
            raise ValueError(f"{code} 的物理存储分区不能超过 3 维。")
        if len(strategy.logical_partition_fields) != len(set(strategy.logical_partition_fields)):
            raise ValueError(f"{code} 的逻辑请求分区字段不能重复。")


validate_standard_data_storage_strategies(STANDARD_DATA_ITEMS)


class StandardDataItemNotFoundError(LookupError):
    pass


class StandardDataCatalog:
    def list_items(self, *, search: str | None = None) -> tuple[StandardDataItem, ...]:
        query = (search or "").strip().casefold()
        if not query:
            return STANDARD_DATA_ITEMS
        return tuple(
            item
            for item in STANDARD_DATA_ITEMS
            if query
            in " ".join(
                (
                    item.code,
                    item.name,
                    item.description,
                    *item.category_path,
                    *(source.api_name for source in item.sources),
                    *(field.name for field in item.fields),
                    *(field.display_name for field in item.fields),
                )
            ).casefold()
        )

    def get_item(self, code: str) -> StandardDataItem:
        try:
            return STANDARD_DATA_ITEMS_BY_CODE[code]
        except KeyError:
            raise StandardDataItemNotFoundError(f"标准数据不存在：{code}。") from None


__all__ = (
    "STANDARD_DATA_CATEGORY_PATHS",
    "STANDARD_DATA_ITEMS",
    "STANDARD_DATA_ITEMS_BY_CODE",
    "STANDARD_DATA_SOURCE_REFERENCES_BY_API",
    "STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API",
    "STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE",
    "STANDARD_DATA_TIME_FIELDS",
    "StandardDataCatalog",
    "StandardDataField",
    "StandardDataItem",
    "StandardDataItemNotFoundError",
    "StandardDataSourceBinding",
    "StandardDataSourceReference",
    "StandardDataStorageStrategy",
    "StandardDataUpdatePolicy",
    "StandardDataValueOption",
    "validate_standard_data_source_assignments",
    "validate_standard_data_storage_strategies",
)
