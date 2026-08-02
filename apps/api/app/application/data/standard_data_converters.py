"""AKShare/TuShare 包原始返回值到标准数据行的固定转换器。"""

from __future__ import annotations

import math
import re
from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Protocol, cast


class DataFrameLike(Protocol):
    def to_dict(self, orient: str) -> list[dict[str, object]]: ...


class StandardDataConversionError(ValueError):
    pass


type SourcePayloads = Mapping[str, object]
type StandardRow = dict[str, object]


def _rows(payload: object) -> list[dict[str, object]]:
    if payload is None:
        return []
    if hasattr(payload, "to_dict"):
        records = cast(DataFrameLike, payload).to_dict(orient="records")
    elif isinstance(payload, Sequence) and not isinstance(payload, (str, bytes, bytearray)):
        records = list(payload)
    else:
        raise StandardDataConversionError("来源包返回值必须是 DataFrame 或行列表。")
    if not all(isinstance(record, Mapping) for record in records):
        raise StandardDataConversionError("来源包返回值中包含非对象行。")
    return [dict(cast(Mapping[str, object], record)) for record in records]


def _value(row: Mapping[str, object], *aliases: str) -> object | None:
    for alias in aliases:
        if alias in row and not _missing(row[alias]):
            return row[alias]
    return None


def _missing(value: object) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value)) or value == ""


def _text(row: Mapping[str, object], *aliases: str, required: bool = False) -> str | None:
    value = _value(row, *aliases)
    if value is None:
        if required:
            raise StandardDataConversionError(f"缺少来源字段：{' / '.join(aliases)}。")
        return None
    return str(value).strip()


def _number(row: Mapping[str, object], *aliases: str, scale: float = 1.0) -> float | None:
    value = _value(row, *aliases)
    if value is None:
        return None
    try:
        return float(str(value).replace(",", "").replace("%", "")) * scale
    except ValueError:
        raise StandardDataConversionError(
            f"来源字段 {' / '.join(aliases)} 不是有效数值。"
        ) from None


def _date(row: Mapping[str, object], *aliases: str, required: bool = False) -> date | None:
    value = _value(row, *aliases)
    if value is None:
        if required:
            raise StandardDataConversionError(f"缺少日期字段：{' / '.join(aliases)}。")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    quarter_match = re.fullmatch(r"(?P<year>\d{4})年.*?(?P<quarter>[1-4])季度", raw)
    if quarter_match is not None:
        year = int(quarter_match.group("year"))
        month = int(quarter_match.group("quarter")) * 3
        return date(year, month, monthrange(year, month)[1])
    normalized = re.sub(r"[^0-9]", "", raw)
    if len(normalized) == 5 and 1 <= int(normalized[-1]) <= 4:
        year, quarter = int(normalized[:4]), int(normalized[-1])
        month = quarter * 3
        return date(year, month, monthrange(year, month)[1])
    if len(normalized) == 6:
        year, month = int(normalized[:4]), int(normalized[4:])
        try:
            return date(year, month, monthrange(year, month)[1])
        except ValueError:
            raise StandardDataConversionError(
                f"日期字段 {' / '.join(aliases)} 格式无效。"
            ) from None
    if len(normalized) != 8:
        raise StandardDataConversionError(f"日期字段 {' / '.join(aliases)} 格式无效。")
    try:
        return date(int(normalized[:4]), int(normalized[4:6]), int(normalized[6:]))
    except ValueError:
        raise StandardDataConversionError(f"日期字段 {' / '.join(aliases)} 格式无效。") from None


def _known_at(row: Mapping[str, object], fetched_at: datetime) -> datetime:
    announced = _date(
        row,
        "ann_date",
        "f_ann_date",
        "imp_ann_date",
        "公告日期",
        "发布日期",
    )
    if announced is None:
        return fetched_at
    return datetime.combine(announced, datetime.min.time(), tzinfo=UTC)


def _timestamps(row: Mapping[str, object], fetched_at: datetime) -> dict[str, object]:
    return {"known_at": _known_at(row, fetched_at), "ingested_at": fetched_at}


def standard_security_code(
    code: str | None,
    security_code_by_alias: Mapping[str, str] | None = None,
) -> str:
    """转换为量化数据接口常用的 ``代码.市场`` 格式。"""

    if not code or not code.strip():
        raise StandardDataConversionError("来源行缺少证券代码。")
    raw = code.strip().upper().replace(" ", "")
    aliases = security_code_by_alias or {}
    mapped = aliases.get(raw) or aliases.get(raw.split(".")[0])
    if mapped is not None and mapped.strip().upper() != raw:
        return standard_security_code(mapped)

    prefixed = re.fullmatch(r"(SH|SZ|BJ)(\d{6})", raw)
    if prefixed is not None:
        return f"{prefixed.group(2)}.{prefixed.group(1)}"

    suffixed = re.fullmatch(r"(\d{6})\.([A-Z]{2,4})", raw)
    if suffixed is not None:
        suffix = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ", "SS": "SH"}.get(
            suffixed.group(2), suffixed.group(2)
        )
        return f"{suffixed.group(1)}.{suffix}"

    if not re.fullmatch(r"\d{6}", raw):
        raise StandardDataConversionError(f"证券代码格式无法识别：{code}。")
    if raw.startswith(("4", "8", "920")):
        suffix = "BJ"
    elif raw.startswith(("5", "6", "9")):
        suffix = "SH"
    else:
        suffix = "SZ"
    return f"{raw}.{suffix}"


def standard_index_code(code: str | None) -> str:
    """转换为带市场或编制机构后缀的常用指数代码。"""

    if not code or not code.strip():
        raise StandardDataConversionError("来源行缺少指数代码。")
    raw = code.strip().upper().replace(" ", "")
    prefixed = re.fullmatch(r"(SH|SZ|BJ)(\d{6})", raw)
    if prefixed is not None:
        return f"{prefixed.group(2)}.{prefixed.group(1)}"
    if re.fullmatch(r"\d{6}\.[A-Z]{2,4}", raw):
        return raw.replace(".SSE", ".SH").replace(".SZSE", ".SZ").replace(".BSE", ".BJ")
    if re.fullmatch(r"\d{6}", raw):
        return f"{raw}.{'SZ' if raw.startswith('399') else 'SH'}"
    raise StandardDataConversionError(f"指数代码格式无法识别：{code}。")


def standard_exchange_code(code: str | None) -> str:
    """转换为交易所公开简称。"""

    if not code or not code.strip():
        raise StandardDataConversionError("来源行缺少交易所代码。")
    raw = code.strip().upper()
    try:
        return {
            "SH": "SSE",
            "SS": "SSE",
            "SSE": "SSE",
            "SZ": "SZSE",
            "SZSE": "SZSE",
            "BJ": "BSE",
            "BSE": "BSE",
        }[raw]
    except KeyError:
        raise StandardDataConversionError(f"交易所代码格式无法识别：{code}。") from None


def _payload(payloads: SourcePayloads, connector: str, api: str) -> list[dict[str, object]]:
    key = f"{connector}.{api}"
    if key not in payloads:
        return []
    return _rows(payloads[key])


def _convert_instruments(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    ak_names = {
        _text(row, "code", "代码", required=True): _text(row, "name", "名称", required=True)
        for row in _payload(payloads, "akshare", "stock_info_a_code_name")
    }
    by_code: dict[str, StandardRow] = {}
    for row in _payload(payloads, "tushare", "stock_basic"):
        ts_code = _text(row, "ts_code", required=True)
        symbol = _text(row, "symbol", required=True)
        exchange = standard_exchange_code(_text(row, "exchange", required=True))
        normalized_code = standard_security_code(ts_code or symbol, security_code_by_alias)
        converted = {
            "effective_date": fetched_at.date(),
            "ts_code": normalized_code,
            "symbol": symbol,
            "name": _text(row, "name") or ak_names.get(symbol),
            "exchange": exchange,
            "market": _text(row, "market"),
            "list_status": _text(row, "list_status") or "L",
            "list_date": _date(row, "list_date"),
            "delist_date": _date(row, "delist_date"),
            **_timestamps(row, fetched_at),
        }
        by_code.setdefault(normalized_code, converted)
    return list(by_code.values())


def _convert_calendar(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result = []
    for row in _payload(payloads, "tushare", "trade_cal"):
        result.append(
            {
                "exchange": standard_exchange_code(_text(row, "exchange", required=True)),
                "calendar_date": _date(row, "cal_date", required=True),
                "is_open": str(_value(row, "is_open")) in {"1", "True", "true"},
                "previous_open_date": _date(row, "pretrade_date"),
                **_timestamps(row, fetched_at),
            }
        )
    return result


def _bar_row(
    row: Mapping[str, object],
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
    *,
    code_aliases: tuple[str, ...],
    date_aliases: tuple[str, ...],
    volume_scale: float = 1.0,
    amount_scale: float = 1.0,
) -> StandardRow:
    code = _text(row, *code_aliases, required=True)
    return {
        "ts_code": standard_security_code(code, security_code_by_alias),
        "trade_date": _date(row, *date_aliases, required=True),
        "open": _number(row, "open", "开盘"),
        "high": _number(row, "high", "最高"),
        "low": _number(row, "low", "最低"),
        "close": _number(row, "close", "收盘", "最新价"),
        "volume": _number(row, "vol", "volume", "成交量", scale=volume_scale),
        "amount": _number(row, "amount", "成交额", scale=amount_scale),
        **_timestamps(row, fetched_at),
    }


def _convert_daily_bars(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    primary = [
        _bar_row(
            row,
            fetched_at,
            security_code_by_alias,
            code_aliases=("ts_code",),
            date_aliases=("trade_date",),
            volume_scale=100.0,
            amount_scale=1_000.0,
        )
        for row in _payload(payloads, "tushare", "daily")
    ]
    fallback = [
        _bar_row(
            row,
            fetched_at,
            security_code_by_alias,
            code_aliases=("symbol", "代码"),
            date_aliases=("日期", "trade_date"),
        )
        for row in _payload(payloads, "akshare", "stock_zh_a_hist")
    ]
    by_key = {(row["ts_code"], row["trade_date"]): row for row in primary}
    for row in fallback:
        key = (row["ts_code"], row["trade_date"])
        if key not in by_key:
            by_key[key] = row
    return list(by_key.values())


def _convert_daily_valuation(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "turnover_rate": _number(row, "turnover_rate_f", "turnover_rate"),
            "pe_ttm": _number(row, "pe_ttm"),
            "pb": _number(row, "pb"),
            "dv_ttm": _number(row, "dv_ttm"),
            "total_mv": _number(row, "total_mv", scale=10_000.0),
            "circ_mv": _number(row, "circ_mv", scale=10_000.0),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "daily_basic")
    ]


def _convert_adjustment_factors(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "effective_date": _date(row, "trade_date", required=True),
            "raw_factor": _number(row, "adj_factor"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "adj_factor")
    ]


def _convert_financial_indicators(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "period_end": _date(row, "end_date", required=True),
            "announcement_date": _date(row, "ann_date", required=True),
            "roe": _number(row, "roe_waa", "roe"),
            "roa": _number(row, "roa2_yearly", "roa2", "roa"),
            "gross_margin": _number(row, "grossprofit_margin"),
            "net_margin": _number(row, "netprofit_margin"),
            "debt_to_assets": _number(row, "debt_to_assets"),
            "revenue_yoy": _number(row, "or_yoy", "tr_yoy"),
            "net_profit_yoy": _number(row, "netprofit_yoy", "q_netprofit_yoy"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fina_indicator")
    ]


_STATEMENT_FIELDS = MappingProxyType(
    {
        "income": {
            "revenue": "operating_revenue",
            "total_revenue": "total_operating_revenue",
            "operate_profit": "operating_profit",
            "total_profit": "total_profit",
            "n_income": "net_income",
            "n_income_attr_p": "net_income_parent",
            "basic_eps": "basic_eps",
        },
        "balancesheet": {
            "total_assets": "total_assets",
            "total_liab": "total_liabilities",
            "total_hldr_eqy_exc_min_int": "equity_parent",
            "money_cap": "cash_and_equivalents",
            "accounts_receiv": "accounts_receivable",
            "inventories": "inventory",
        },
        "cashflow": {
            "n_cashflow_act": "net_cash_from_operations",
            "n_cashflow_inv_act": "net_cash_from_investing",
            "n_cash_flows_fnc_act": "net_cash_from_financing",
            "c_pay_acq_const_fiolta": "capital_expenditure",
            "n_incr_cash_cash_equ": "net_change_in_cash",
        },
    }
)


def _convert_financial_facts(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result: list[StandardRow] = []
    statement_names = {
        "income": "income",
        "balancesheet": "balance_sheet",
        "cashflow": "cash_flow",
    }
    for api, fields in _STATEMENT_FIELDS.items():
        for row in _payload(payloads, "tushare", api):
            ts_code = standard_security_code(_text(row, "ts_code"), security_code_by_alias)
            period_end = _date(row, "end_date", required=True)
            published_at = _known_at(row, fetched_at)
            for source_field, line_item in fields.items():
                value = _number(row, source_field)
                if value is None:
                    continue
                result.append(
                    {
                        "ts_code": ts_code,
                        "period_end": period_end,
                        "statement_type": statement_names[api],
                        "line_item": line_item,
                        "value": value,
                        "currency": "CNY",
                        "published_at": published_at,
                        **_timestamps(row, fetched_at),
                    }
                )
    return result


def _convert_corporate_actions(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result = []
    for row in _payload(payloads, "tushare", "dividend"):
        code = _text(row, "ts_code", required=True)
        ann_date = _date(row, "ann_date", "imp_ann_date", required=True)
        cash = _number(row, "cash_div_tax", "cash_div")
        share = sum(
            value or 0.0
            for value in (
                _number(row, "stk_div"),
                _number(row, "stk_bo_rate"),
                _number(row, "stk_co_rate"),
            )
        )
        event_type = "cash_dividend" if cash else "stock_dividend"
        period_end = _date(row, "end_date", required=True)
        if cash and share:
            event_type = "cash_and_stock_dividend"
        result.append(
            {
                "ts_code": standard_security_code(code, security_code_by_alias),
                "period_end": period_end,
                "event_type": event_type,
                "announcement_date": ann_date,
                "record_date": _date(row, "record_date"),
                "ex_date": _date(row, "ex_date"),
                "pay_date": _date(row, "pay_date"),
                "cash_amount": cash,
                "share_ratio": share or None,
                **_timestamps(row, fetched_at),
            }
        )
    return list(
        {
            (
                row["ts_code"],
                row["period_end"],
                row["event_type"],
                row["announcement_date"],
                row["known_at"],
            ): row
            for row in result
        }.values()
    )


def _convert_index_bars(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "index_code": standard_index_code(_text(row, "ts_code", required=True)),
            "trade_date": _date(row, "trade_date", required=True),
            "open": _number(row, "open"),
            "high": _number(row, "high"),
            "low": _number(row, "low"),
            "close": _number(row, "close"),
            "volume": _number(row, "vol"),
            "amount": _number(row, "amount", scale=1_000.0),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "index_daily")
    ]


def _convert_index_constituents(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "index_code": standard_index_code(_text(row, "index_code", required=True)),
            "effective_date": _date(row, "trade_date", required=True),
            "ts_code": standard_security_code(_text(row, "con_code"), security_code_by_alias),
            "weight": _number(row, "weight"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "index_weight")
    ]


def _convert_industry_memberships(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    classifications = {
        _text(row, "index_code", required=True): row
        for row in _payload(payloads, "tushare", "index_classify")
    }
    result = []
    for row in _payload(payloads, "tushare", "index_member_all"):
        industry_code = _text(row, "l3_code", "index_code", required=True)
        classification = classifications.get(industry_code, {})
        result.append(
            {
                "classification_version": _text(classification, "src") or "SW2021",
                "industry_code": industry_code,
                "industry_name": _text(classification, "industry_name", "index_name")
                or _text(row, "l3_name", "index_name", required=True),
                "level": _text(classification, "level") or "L3",
                "ts_code": standard_security_code(
                    _text(row, "ts_code", "con_code"), security_code_by_alias
                ),
                "valid_from": _date(row, "in_date", required=True),
                "valid_to": _date(row, "out_date"),
                **_timestamps(row, fetched_at),
            }
        )
    return result


def _convert_fund_master(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    rows = [
        {
            "ts_code": standard_security_code(_text(row, "ts_code", required=True)),
            "effective_date": fetched_at.date(),
            "name": _text(row, "name", required=True),
            "market": _text(row, "market", required=True),
            "fund_type": _text(row, "fund_type"),
            "management": _text(row, "management"),
            "custodian": _text(row, "custodian"),
            "found_date": _date(row, "found_date"),
            "status": _text(row, "status") or "L",
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fund_basic")
    ]
    return list({row["ts_code"]: row for row in rows}.values())


def _convert_fund_bars(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code", required=True)),
            "trade_date": _date(row, "trade_date", required=True),
            "open": _number(row, "open"),
            "high": _number(row, "high"),
            "low": _number(row, "low"),
            "close": _number(row, "close"),
            "volume": _number(row, "vol"),
            "amount": _number(row, "amount", scale=1_000.0),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fund_daily")
    ]


_MACRO_FIELDS = MappingProxyType(
    {
        "macro_china_gdp": {
            "国内生产总值-绝对值": ("gdp", "亿元"),
            "国内生产总值-同比增长": ("gdp_yoy", "%"),
            "第一产业-绝对值": ("gdp_primary", "亿元"),
            "第二产业-绝对值": ("gdp_secondary", "亿元"),
            "第三产业-绝对值": ("gdp_tertiary", "亿元"),
        },
        "macro_china_cpi": {
            "全国-当月": ("cpi", "指数点"),
            "全国-同比增长": ("cpi_yoy", "%"),
            "全国-环比增长": ("cpi_mom", "%"),
        },
        "macro_china_pmi": {
            "制造业-指数": ("manufacturing_pmi", "指数点"),
            "制造业-同比增长": ("manufacturing_pmi_yoy", "%"),
            "非制造业-指数": ("non_manufacturing_pmi", "指数点"),
            "综合PMI-指数": ("composite_pmi", "指数点"),
        },
    }
)


def _convert_macro(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result = []
    for api, field_map in _MACRO_FIELDS.items():
        for row in _payload(payloads, "akshare", api):
            period = _date(row, "月份", "季度", "统计时间", "period", required=True)
            for source_field, (code, unit) in field_map.items():
                value = _number(row, source_field)
                if value is None:
                    continue
                result.append(
                    {
                        "indicator_code": code,
                        "indicator_name": source_field,
                        "period": period,
                        "value": value,
                        "unit": unit,
                        "published_at": fetched_at,
                        **_timestamps(row, fetched_at),
                    }
                )
    return result


def _convert_interest_rates(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result = []
    for row in _payload(payloads, "akshare", "rate_interbank"):
        market = _text(row, "market", "市场", "__request_market") or "china_interbank"
        symbol = _text(row, "symbol", "品种", "__request_symbol") or "interbank"
        tenor = _text(
            row,
            "indicator",
            "期限",
            "报告期",
            "__request_indicator",
            required=True,
        )
        result.append(
            {
                "curve_code": f"{market}:{symbol}".lower().replace(" ", "_"),
                "tenor": tenor,
                "rate_date": _date(row, "报告日", "日期", "date", required=True),
                "rate": _number(row, "利率", "rate", scale=0.01),
                "day_count": "ACT/365",
                **_timestamps(row, fetched_at),
            }
        )
    return result


def _convert_live_quotes(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
    *,
    apis: tuple[str, ...],
    code_field: str,
) -> list[StandardRow]:
    rows: list[dict[str, object]] = []
    for api in apis:
        rows = _payload(payloads, "akshare", api)
        if rows:
            break
    result: list[StandardRow] = []
    for row in rows:
        raw_code = _text(row, "代码", "symbol", "code", required=True)
        assert raw_code is not None
        code = (
            standard_index_code(raw_code)
            if code_field == "index_code"
            else standard_security_code(raw_code, security_code_by_alias)
        )
        result.append(
            {
                code_field: code,
                "name": _text(row, "名称", "name") or code,
                "price": _number(row, "最新价", "price", "zxj"),
                "change_pct": _number(row, "涨跌幅", "change_pct", "zdf"),
                "volume": _number(row, "成交量", "volume"),
                "amount": _number(row, "成交额", "amount", "turnover"),
                "fetched_at": fetched_at,
            }
        )
    return result


def _convert_live_a(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return _convert_live_quotes(
        payloads,
        fetched_at,
        security_code_by_alias,
        apis=("stock_zh_a_spot_em", "stock_zh_a_spot_tx", "stock_zh_a_spot"),
        code_field="ts_code",
    )


def _convert_live_etf(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return _convert_live_quotes(
        payloads,
        fetched_at,
        security_code_by_alias,
        apis=("fund_etf_spot_em", "fund_etf_category_sina"),
        code_field="ts_code",
    )


def _convert_live_index(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return _convert_live_quotes(
        payloads,
        fetched_at,
        security_code_by_alias,
        apis=("stock_zh_index_spot_em", "stock_zh_index_spot_sina"),
        code_field="index_code",
    )


_CONVERTERS = MappingProxyType(
    {
        "cn_a_instruments": _convert_instruments,
        "cn_a_trade_calendar": _convert_calendar,
        "cn_a_daily_bars": _convert_daily_bars,
        "cn_a_daily_valuation": _convert_daily_valuation,
        "cn_a_adjustment_factors": _convert_adjustment_factors,
        "cn_a_financial_indicators": _convert_financial_indicators,
        "cn_a_financial_facts": _convert_financial_facts,
        "cn_a_corporate_actions": _convert_corporate_actions,
        "cn_index_daily_bars": _convert_index_bars,
        "cn_index_constituents": _convert_index_constituents,
        "cn_a_industry_memberships": _convert_industry_memberships,
        "cn_fund_master": _convert_fund_master,
        "cn_fund_daily_bars": _convert_fund_bars,
        "cn_macro_indicators": _convert_macro,
        "interest_rates": _convert_interest_rates,
        "live_cn_a_quotes": _convert_live_a,
        "live_cn_etf_quotes": _convert_live_etf,
        "live_cn_index_quotes": _convert_live_index,
    }
)


def convert_standard_data(
    item_code: str,
    payloads: SourcePayloads,
    *,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str] | None = None,
) -> tuple[StandardRow, ...]:
    """转换包原始返回值；payload key 使用 ``connector.api``。"""

    if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
        raise ValueError("fetched_at 必须包含时区。")
    try:
        converter = _CONVERTERS[item_code]
    except KeyError:
        raise StandardDataConversionError(f"标准数据转换器不存在：{item_code}。") from None
    rows = converter(
        payloads,
        fetched_at.astimezone(UTC),
        security_code_by_alias or {},
    )
    return tuple(rows)


__all__ = (
    "StandardDataConversionError",
    "convert_standard_data",
    "standard_exchange_code",
    "standard_index_code",
    "standard_security_code",
)
