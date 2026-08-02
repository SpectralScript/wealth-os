"""中低频量化标准数据目录。

目录只描述平台稳定提供的数据契约。外部包、原始 API 与字段归属在这里固定，
调用方不能临时切换来源；日常读取使用对象级数据库缓存，可通过固定数据对象、时间范围和缓存有效截止时间复现读取条件。
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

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
    role: str
    description: str
    documentation_url: str
    provides_fields: tuple[str, ...]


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
    storage_mode: str
    trigger: str
    cadence: str
    description: str
    expiration_policy: StandardDataExpirationPolicy | None
    cache_scope: str | None
    requires_object_ids: bool
    object_id_parameter: str | None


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
    role: str,
    description: str,
    url: str,
    *fields: str,
) -> StandardDataSourceBinding:
    return StandardDataSourceBinding(
        connector,
        package,
        api,
        role,
        description,
        url,
        tuple(fields),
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
    cache_scope: str = "global",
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
    scope_label = scope_labels[cache_scope]
    target = "指定对象" if requires_object_ids else scope_label
    return StandardDataUpdatePolicy(
        storage_mode="persisted",
        trigger="on_request_cached",
        cadence=f"按需更新 · 有效至{expiration_label}",
        description=(
            f"调用时先按{scope_label}检查数据库缓存；在{expiration_label} 前直接返回。"
            f"只有{target}的缓存缺失或过期时才调用外部 API，并仅拉取请求范围。"
            f"外部来源通常按“{source_cadence}”产生新数据。"
        ),
        expiration_policy=expiration_policy,
        cache_scope=cache_scope,
        requires_object_ids=requires_object_ids,
        object_id_parameter=object_id_parameter,
    )


def _live(description: str) -> StandardDataUpdatePolicy:
    return StandardDataUpdatePolicy(
        storage_mode="live",
        trigger="on_request",
        cadence="每次调用",
        description=description,
        expiration_policy=None,
        cache_scope=None,
        requires_object_ids=False,
        object_id_parameter=None,
    )


_KNOWN_FIELDS = (
    _field("known_at", "来源可知时间", "datetime", "该条信息在外部来源中最早可知的时间。"),
    _field("ingested_at", "平台入库时间", "datetime", "标准数据写入数据库缓存的时间。"),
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
    _option(value, value) for value in ("隔夜", "1周", "2周", "1月", "3月", "6月", "9月", "1年")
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
            _source(
                "akshare",
                "AKShare",
                "stock_info_a_code_name",
                "supplement",
                "补齐并核对最新股票代码和简称。",
                "https://akshare.akfamily.xyz/data/stock/stock.html#id252",
                "symbol",
                "name",
            ),
        ),
        update_policy=_stored(
            "证券上市、退市或资料变化时",
            _expire_after(604_800),
        ),
        fusion_strategy=(
            "以 TuShare 基础资料为主，AKShare 仅补齐或核对代码和简称；"
            "发生冲突时停止写入缓存并返回明确错误。"
        ),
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
            cache_scope="exchange",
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
            _source(
                "akshare",
                "AKShare",
                "stock_zh_a_hist",
                "cross_check",
                "按相同证券和交易日核对价格、成交量与成交额；不自动覆盖主来源冲突值。",
                "https://akshare.akfamily.xyz/data/stock/stock.html#id24",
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
            cache_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy=(
            "TuShare 固定为主值，AKShare 固定用于交叉核对；主值缺失时整行回退并记录来源。"
        ),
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
                "turnover_rate", "换手率", "float", "自由流通口径换手率。", nullable=True, unit="%"
            ),
            _field(
                "pe_ttm", "滚动市盈率", "float", "总市值除以最近十二个月净利润。", nullable=True
            ),
            _field("pb", "市净率", "float", "总市值除以净资产。", nullable=True),
            _field(
                "dv_ttm",
                "滚动股息率",
                "float",
                "最近十二个月现金分红收益率。",
                nullable=True,
                unit="%",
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
                "turnover_rate",
                "pe_ttm",
                "pb",
                "dv_ttm",
                "total_mv",
                "circ_mv",
            ),
        ),
        update_policy=_stored(
            "每个交易日收市后",
            _expire_daily("18:45"),
            cache_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源，金额统一由万元换算为元。",
        converter_ref="cn_a_daily_valuation_v2",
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
            cache_scope="instrument",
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
                "gross_margin",
                "net_margin",
                "debt_to_assets",
                "revenue_yoy",
                "net_profit_yoy",
            ),
        ),
        update_policy=_stored(
            "财报公告或修订时",
            _expire_daily("21:00", weekdays=()),
            cache_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="按公告日期保留历史版本，回测只能看到决策时点前已公告的版本。",
        converter_ref="cn_a_financial_indicators_v2",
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
                ("income", "提供利润表原始字段。", "https://tushare.pro/document/2?doc_id=33"),
                (
                    "balancesheet",
                    "提供资产负债表原始字段。",
                    "https://tushare.pro/document/2?doc_id=36",
                ),
                (
                    "cashflow",
                    "提供现金流量表原始字段。",
                    "https://tushare.pro/document/2?doc_id=44",
                ),
            )
        ),
        update_policy=_stored(
            "财报公告或修订时",
            _expire_daily("21:00", weekdays=()),
            cache_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="三类 API 分别转换为长表，以标准科目名合并；同报告期的修订按公告时间保留。",
        converter_ref="cn_a_financial_facts_v2",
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
            cache_scope="instrument",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；以公告版本保存，不以最新值覆盖历史。",
        converter_ref="cn_a_corporate_actions_v2",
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
            cache_scope="index",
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
            cache_scope="index",
            requires_object_ids=True,
            object_id_parameter="index_code",
        ),
        fusion_strategy="单一固定来源；每期成分与权重整批写入数据库缓存。",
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
            cache_scope="market",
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
            cache_scope="market",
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
            cache_scope="fund",
            requires_object_ids=True,
            object_id_parameter="ts_code",
        ),
        fusion_strategy="单一固定来源；成交金额统一换算为元。",
        converter_ref="cn_fund_daily_bars_v2",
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
        sources=tuple(
            _source(
                "akshare", "AKShare", api, "primary", description, url, "period", "value", "unit"
            )
            for api, description, url in (
                (
                    "macro_china_gdp",
                    "提供中国 GDP 及其分项。",
                    "https://akshare.akfamily.xyz/data/macro/macro.html#id47",
                ),
                (
                    "macro_china_cpi",
                    "提供中国居民消费价格指数。",
                    "https://akshare.akfamily.xyz/data/macro/macro.html#id46",
                ),
                (
                    "macro_china_pmi",
                    "提供制造业和非制造业采购经理人指数。",
                    "https://akshare.akfamily.xyz/data/macro/macro.html#id49",
                ),
            )
        ),
        update_policy=_stored(
            "指标发布或修订时",
            _expire_after(259_200),
            cache_scope="series",
            requires_object_ids=True,
            object_id_parameter="api_name",
        ),
        fusion_strategy="三个固定 API 分别转换为统一指标长表，指标代码和单位由转换器维护。",
        converter_ref="cn_macro_indicators_v1",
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
                "akshare",
                "AKShare",
                "rate_interbank",
                "primary",
                "按市场、品种和期限提供银行间拆借利率。",
                "https://akshare.akfamily.xyz/data/interest_rate/interest_rate.html#id13",
                "curve_code",
                "tenor",
                "rate_date",
                "rate",
            ),
        ),
        update_policy=_stored(
            "每个工作日",
            _expire_daily("19:00"),
            cache_scope="series",
            requires_object_ids=True,
            object_id_parameter="indicator",
        ),
        fusion_strategy="单一固定来源；百分数统一转换为十进制年化利率。",
        converter_ref="interest_rates_v1",
    ),
    StandardDataItem(
        code="live_cn_a_quotes",
        name="A 股实时行情",
        description=(
            "查询当前 A 股价格、涨跌幅、成交量和成交额；结果只返回给本次调用，不写入标准数据存储。"
        ),
        category_path=_category("stock.a_share.market"),
        grain="每只当前可见 A 股证券一行。",
        primary_key=("ts_code",),
        fields=(
            _field("ts_code", "证券代码", "string", "带交易所后缀的证券代码。"),
            _field("name", "证券简称", "string", "证券简称。"),
            _field("price", "最新价", "decimal", "当前最新成交价。", unit="元"),
            _field("change_pct", "涨跌幅", "float", "相对前收盘价的涨跌幅。", unit="%"),
            _field("volume", "成交量", "decimal", "当前累计成交量。"),
            _field("amount", "成交额", "decimal", "当前累计成交额。", unit="元"),
            _field("fetched_at", "获取时间", "datetime", "平台调用外部包完成的时间。"),
        ),
        sources=(
            _source(
                "akshare",
                "AKShare",
                "stock_zh_a_spot_em",
                "primary",
                "直接调用 AKShare 的沪深京 A 股实时行情。",
                "https://akshare.akfamily.xyz/data/stock/stock.html#id14",
                "ts_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
            _source(
                "akshare",
                "AKShare",
                "stock_zh_a_spot_tx",
                "fallback",
                "当东方财富行情不可用时，改用腾讯行情获取 A 股实时数据。",
                "https://akshare.akfamily.xyz/data/stock/stock.html",
                "ts_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
            _source(
                "akshare",
                "AKShare",
                "stock_zh_a_spot",
                "fallback",
                "当前两项行情不可用时，改用新浪行情继续提供 A 股实时数据。",
                "https://akshare.akfamily.xyz/data/stock/stock.html",
                "ts_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
        ),
        update_policy=_live("每次调用都从已配置的 AKShare 数据源获取，不读取或写入数据库缓存。"),
        fusion_strategy="单一固定来源，调用参数由平台限制。",
        converter_ref="live_cn_a_quotes_v2",
    ),
    StandardDataItem(
        code="live_cn_etf_quotes",
        name="ETF 实时行情",
        description="查询当前 ETF 价格、涨跌幅和成交数据；结果不落库。",
        category_path=_category("fund.public.market"),
        grain="每只当前可见 ETF 一行。",
        primary_key=("ts_code",),
        fields=(
            _field("ts_code", "ETF 代码", "string", "带交易所后缀的 ETF 证券代码。"),
            _field("name", "基金简称", "string", "ETF 简称。"),
            _field("price", "最新价", "decimal", "当前最新成交价。", unit="元"),
            _field("change_pct", "涨跌幅", "float", "相对前收盘价的涨跌幅。", unit="%"),
            _field("volume", "成交量", "decimal", "当前累计成交量。"),
            _field("amount", "成交额", "decimal", "当前累计成交额。", unit="元"),
            _field("fetched_at", "获取时间", "datetime", "平台调用外部包完成的时间。"),
        ),
        sources=(
            _source(
                "akshare",
                "AKShare",
                "fund_etf_spot_em",
                "primary",
                "直接调用 AKShare 的 ETF 实时行情。",
                "https://akshare.akfamily.xyz/data/fund/fund_public.html#etf",
                "ts_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
            _source(
                "akshare",
                "AKShare",
                "fund_etf_category_sina",
                "fallback",
                "当东方财富行情不可用时，改用新浪 ETF 行情。",
                "https://akshare.akfamily.xyz/data/fund/fund_public.html",
                "ts_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
        ),
        update_policy=_live("每次调用都从已配置的 AKShare 数据源获取，不读取或写入数据库缓存。"),
        fusion_strategy="单一固定来源，调用参数由平台限制。",
        converter_ref="live_cn_etf_quotes_v2",
    ),
    StandardDataItem(
        code="live_cn_index_quotes",
        name="中国指数实时行情",
        description="查询当前主要指数的点位、涨跌幅和成交数据；结果不落库。",
        category_path=_category("index.china.market"),
        grain="每只当前可见指数一行。",
        primary_key=("index_code",),
        fields=(
            _field("index_code", "指数代码", "string", "指数代码。"),
            _field("name", "指数名称", "string", "指数名称。"),
            _field("price", "最新点位", "decimal", "当前最新点位。"),
            _field("change_pct", "涨跌幅", "float", "相对前收盘点位的涨跌幅。", unit="%"),
            _field("volume", "成交量", "decimal", "当前累计成交量。", nullable=True),
            _field("amount", "成交额", "decimal", "当前累计成交额。", nullable=True),
            _field("fetched_at", "获取时间", "datetime", "平台调用外部包完成的时间。"),
        ),
        sources=(
            _source(
                "akshare",
                "AKShare",
                "stock_zh_index_spot_em",
                "primary",
                "直接调用 AKShare 的沪深京指数实时行情。",
                "https://akshare.akfamily.xyz/data/index/index.html#id1",
                "index_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
            _source(
                "akshare",
                "AKShare",
                "stock_zh_index_spot_sina",
                "fallback",
                "当东方财富行情不可用时，改用新浪指数行情。",
                "https://akshare.akfamily.xyz/data/index/index.html",
                "index_code",
                "name",
                "price",
                "change_pct",
                "volume",
                "amount",
            ),
        ),
        update_policy=_live("每次调用都从已配置的 AKShare 数据源获取，不读取或写入数据库缓存。"),
        fusion_strategy="单一固定来源，默认查询沪深重要指数。",
        converter_ref="live_cn_index_quotes_v2",
    ),
)

STANDARD_DATA_ITEMS_BY_CODE = MappingProxyType({item.code: item for item in STANDARD_DATA_ITEMS})
STANDARD_DATA_TIME_FIELDS = MappingProxyType(
    {
        "cn_a_instruments": "effective_date",
        "cn_a_trade_calendar": "calendar_date",
        "cn_a_daily_bars": "trade_date",
        "cn_a_daily_valuation": "trade_date",
        "cn_a_adjustment_factors": "effective_date",
        "cn_a_financial_indicators": "period_end",
        "cn_a_financial_facts": "period_end",
        "cn_a_corporate_actions": "announcement_date",
        "cn_index_daily_bars": "trade_date",
        "cn_index_constituents": "effective_date",
        "cn_a_industry_memberships": "valid_from",
        "cn_fund_master": "effective_date",
        "cn_fund_daily_bars": "trade_date",
        "cn_macro_indicators": "period",
        "interest_rates": "rate_date",
    }
)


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
    "STANDARD_DATA_TIME_FIELDS",
    "StandardDataCatalog",
    "StandardDataField",
    "StandardDataItem",
    "StandardDataItemNotFoundError",
    "StandardDataSourceBinding",
    "StandardDataUpdatePolicy",
    "StandardDataValueOption",
)
