"""AKShare/TuShare 包原始返回值到标准数据行的固定转换器。"""

from __future__ import annotations

import math
import re
from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Protocol, cast
from zoneinfo import ZoneInfo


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


def _boolean(row: Mapping[str, object], *aliases: str) -> bool | None:
    value = _value(row, *aliases)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().upper()
    if normalized in {"1", "Y", "YES", "TRUE"}:
        return True
    if normalized in {"0", "N", "NO", "FALSE"}:
        return False
    raise StandardDataConversionError(f"来源字段 {' / '.join(aliases)} 不是有效布尔值。")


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


def _datetime_value(row: Mapping[str, object], *aliases: str) -> datetime | None:
    value = _value(row, *aliases)
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        raw = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            try:
                parsed = datetime.strptime(raw, "%Y%m%d %H:%M:%S")
            except ValueError:
                return None
    if parsed.tzinfo is None:
        # TuShare rec_time 使用北京时间且不携带偏移。
        parsed = parsed.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
    return parsed.astimezone(UTC)


def _known_at(row: Mapping[str, object], fetched_at: datetime) -> datetime:
    published = _datetime_value(row, "rec_time", "published_at")
    if published is not None:
        return published
    announced = _date(
        row,
        "f_ann_date",
        "ann_date",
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
            "name": _text(row, "name", required=True),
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
    return [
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


def _convert_daily_valuation(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "close": _number(row, "close"),
            "turnover_rate": _number(row, "turnover_rate"),
            "turnover_rate_free": _number(row, "turnover_rate_f"),
            "volume_ratio": _number(row, "volume_ratio"),
            "pe": _number(row, "pe"),
            "pe_ttm": _number(row, "pe_ttm"),
            "pb": _number(row, "pb"),
            "ps": _number(row, "ps"),
            "ps_ttm": _number(row, "ps_ttm"),
            "dv_ratio": _number(row, "dv_ratio"),
            "dv_ttm": _number(row, "dv_ttm"),
            "total_share": _number(row, "total_share", scale=10_000.0),
            "float_share": _number(row, "float_share", scale=10_000.0),
            "free_share": _number(row, "free_share", scale=10_000.0),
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
            "actual_announcement_date": _date(row, "f_ann_date"),
            "report_type": _text(row, "report_type"),
            "update_flag": _text(row, "update_flag"),
            "roe": _number(row, "roe_waa", "roe"),
            "roa": _number(row, "roa2_yearly", "roa2", "roa"),
            "roic": _number(row, "roic"),
            "gross_margin": _number(row, "grossprofit_margin"),
            "net_margin": _number(row, "netprofit_margin"),
            "debt_to_assets": _number(row, "debt_to_assets"),
            "current_ratio": _number(row, "current_ratio"),
            "quick_ratio": _number(row, "quick_ratio"),
            "interest_coverage": _number(row, "ebit_to_interest"),
            "operating_cashflow_to_revenue": _number(row, "ocf_to_revenue"),
            "operating_cashflow_to_profit": _number(row, "ocf_to_or"),
            "accounts_receivable_turnover": _number(row, "ar_turn"),
            "inventory_turnover": _number(row, "inv_turn"),
            "asset_turnover": _number(row, "assets_turn"),
            "revenue_yoy": _number(row, "or_yoy", "tr_yoy"),
            "net_profit_yoy": _number(row, "netprofit_yoy", "q_netprofit_yoy"),
            "profit_excluding_nonrecurring": _number(row, "profit_dedt"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fina_indicator")
    ]


_STATEMENT_FIELDS = MappingProxyType(
    {
        "income": {
            "revenue": "operating_revenue",
            "total_revenue": "total_operating_revenue",
            "oper_cost": "operating_cost",
            "sell_exp": "selling_expense",
            "admin_exp": "administrative_expense",
            "fin_exp": "financial_expense",
            "rd_exp": "research_and_development_expense",
            "fin_exp_int_exp": "interest_expense",
            "fin_exp_int_inc": "interest_income",
            "assets_impair_loss": "asset_impairment_loss",
            "credit_impa_loss": "credit_impairment_loss",
            "invest_income": "investment_income",
            "ass_invest_income": "associate_investment_income",
            "non_oper_income": "non_operating_income",
            "non_oper_exp": "non_operating_expense",
            "operate_profit": "operating_profit",
            "total_profit": "total_profit",
            "income_tax": "income_tax_expense",
            "n_income": "net_income",
            "n_income_attr_p": "net_income_parent",
            "minority_gain": "minority_interest_income",
            "ebit": "ebit",
            "ebitda": "ebitda",
            "basic_eps": "basic_eps",
            "diluted_eps": "diluted_eps",
        },
        "balancesheet": {
            "total_assets": "total_assets",
            "total_liab": "total_liabilities",
            "total_hldr_eqy_exc_min_int": "equity_parent",
            "money_cap": "cash_and_equivalents",
            "total_cur_assets": "current_assets",
            "total_cur_liab": "current_liabilities",
            "total_nca": "non_current_assets",
            "total_ncl": "non_current_liabilities",
            "accounts_receiv": "accounts_receivable",
            "notes_receiv": "notes_receivable",
            "oth_receiv": "other_receivables",
            "inventories": "inventory",
            "fix_assets": "fixed_assets",
            "cip": "construction_in_progress",
            "intan_assets": "intangible_assets",
            "goodwill": "goodwill",
            "st_borr": "short_term_borrowings",
            "lt_borr": "long_term_borrowings",
            "bond_payable": "bonds_payable",
            "accounts_pay": "accounts_payable",
            "adv_receipts": "advance_receipts",
            "retained_earnings": "retained_earnings",
            "cap_rese": "capital_reserve",
        },
        "cashflow": {
            "n_cashflow_act": "net_cash_from_operations",
            "c_fr_sale_sg": "cash_received_from_sales",
            "c_paid_goods_s": "cash_paid_for_goods",
            "c_paid_to_for_empl": "cash_paid_to_employees",
            "c_paid_for_taxes": "cash_paid_for_taxes",
            "n_cashflow_inv_act": "net_cash_from_investing",
            "c_recp_return_invest": "cash_received_from_investment_recovery",
            "c_recp_sg_and_invest": "cash_received_from_investment_income",
            "n_cash_flows_fnc_act": "net_cash_from_financing",
            "c_pay_acq_const_fiolta": "capital_expenditure",
            "c_recp_borrow": "cash_received_from_borrowings",
            "proc_issue_bonds": "cash_received_from_bond_issuance",
            "c_prepay_amt_borr": "cash_repaid_for_borrowings",
            "c_pay_dist_dpcp_int_exp": "cash_paid_for_dividends_and_interest",
            "n_incr_cash_cash_equ": "net_change_in_cash",
            "free_cashflow": "free_cash_flow",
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
                        "report_type": _text(row, "report_type"),
                        "update_flag": _text(row, "update_flag"),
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


def _deduplicate(
    rows: list[StandardRow],
    *key_fields: str,
) -> list[StandardRow]:
    return list({tuple(row[field] for field in key_fields): row for row in rows}.values())


def _difference(row: Mapping[str, object], minuend: str, subtrahend: str) -> float | None:
    left = _number(row, minuend)
    right = _number(row, subtrahend)
    if left is None or right is None:
        return None
    return left - right


def _convert_name_history(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    rows = [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "name": _text(row, "name", required=True),
            "valid_from": _date(row, "start_date", required=True),
            "valid_to": _date(row, "end_date"),
            "announcement_date": _date(row, "ann_date"),
            "change_reason": _text(row, "change_reason"),
            "is_risk_warning": "ST" in (_text(row, "name") or "").upper(),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "namechange")
    ]
    return _deduplicate(rows, "ts_code", "valid_from", "name")


def _convert_suspensions(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "status": _text(row, "suspend_type", required=True),
            "intraday_window": _text(row, "suspend_timing"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "suspend_d")
    ]


def _convert_price_limits(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "pre_close": _number(row, "pre_close"),
            "up_limit": _number(row, "up_limit"),
            "down_limit": _number(row, "down_limit"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "stk_limit")
    ]


def _convert_money_flows(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "buy_small_volume": _number(row, "buy_sm_vol"),
            "buy_small_amount": _number(row, "buy_sm_amount"),
            "sell_small_volume": _number(row, "sell_sm_vol"),
            "sell_small_amount": _number(row, "sell_sm_amount"),
            "buy_medium_volume": _number(row, "buy_md_vol"),
            "buy_medium_amount": _number(row, "buy_md_amount"),
            "sell_medium_volume": _number(row, "sell_md_vol"),
            "sell_medium_amount": _number(row, "sell_md_amount"),
            "buy_large_volume": _number(row, "buy_lg_vol"),
            "buy_large_amount": _number(row, "buy_lg_amount"),
            "sell_large_volume": _number(row, "sell_lg_vol"),
            "sell_large_amount": _number(row, "sell_lg_amount"),
            "buy_extra_large_volume": _number(row, "buy_elg_vol"),
            "buy_extra_large_amount": _number(row, "buy_elg_amount"),
            "sell_extra_large_volume": _number(row, "sell_elg_vol"),
            "sell_extra_large_amount": _number(row, "sell_elg_amount"),
            "small_net_amount": _difference(row, "buy_sm_amount", "sell_sm_amount"),
            "medium_net_amount": _difference(row, "buy_md_amount", "sell_md_amount"),
            "large_net_amount": _difference(row, "buy_lg_amount", "sell_lg_amount"),
            "extra_large_net_amount": _difference(row, "buy_elg_amount", "sell_elg_amount"),
            "net_volume": _number(row, "net_mf_vol"),
            "net_amount": _number(row, "net_mf_amount"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "moneyflow")
    ]


def _convert_margin_details(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "trade_date": _date(row, "trade_date", required=True),
            "security_name": _text(row, "name"),
            "financing_balance": _number(row, "rzye"),
            "securities_lending_balance": _number(row, "rqye"),
            "financing_buy": _number(row, "rzmre"),
            "financing_repayment": _number(row, "rzche"),
            "securities_lending_sell_volume": _number(row, "rqmcl"),
            "securities_lending_repayment_volume": _number(row, "rqchl"),
            "securities_lending_remaining_volume": _number(row, "rqyl"),
            "margin_balance": _number(row, "rzrqye"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "margin_detail")
    ]


def _convert_share_float(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    rows = [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "float_date": _date(row, "float_date", required=True),
            "announcement_date": _date(row, "ann_date", required=True),
            "float_share": _number(row, "float_share"),
            "float_ratio": _number(row, "float_ratio"),
            "holder_name": _text(row, "holder_name"),
            "share_type": _text(row, "share_type"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "share_float")
    ]
    return _deduplicate(rows, "ts_code", "float_date", "announcement_date", "holder_name")


def _convert_earnings_forecasts(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    rows = [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "period_end": _date(row, "end_date", required=True),
            "announcement_date": _date(row, "ann_date", required=True),
            "first_announcement_date": _date(row, "first_ann_date"),
            "forecast_type": _text(row, "type", required=True),
            "profit_change_min": _number(row, "p_change_min"),
            "profit_change_max": _number(row, "p_change_max"),
            "net_profit_min": _number(row, "net_profit_min"),
            "net_profit_max": _number(row, "net_profit_max"),
            "prior_net_profit": _number(row, "last_parent_net"),
            "summary": _text(row, "summary"),
            "change_reason": _text(row, "change_reason"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "forecast")
    ]
    return _deduplicate(rows, "ts_code", "period_end", "announcement_date", "forecast_type")


def _convert_earnings_express(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
            "period_end": _date(row, "end_date", required=True),
            "announcement_date": _date(row, "ann_date", required=True),
            "revenue": _number(row, "revenue"),
            "operating_profit": _number(row, "operate_profit"),
            "total_profit": _number(row, "total_profit"),
            "net_income": _number(row, "n_income"),
            "total_assets": _number(row, "total_assets"),
            "equity_parent": _number(row, "total_hldr_eqy_exc_min_int"),
            "diluted_eps": _number(row, "diluted_eps"),
            "diluted_roe": _number(row, "diluted_roe"),
            "prior_net_profit_corrected": _number(row, "yoy_net_profit"),
            "book_value_per_share": _number(row, "bps"),
            "revenue_yoy": _number(row, "yoy_sales"),
            "operating_profit_yoy": _number(row, "yoy_op"),
            "total_profit_yoy": _number(row, "yoy_tp"),
            "net_profit_yoy": _number(row, "yoy_dedu_np"),
            "eps_yoy": _number(row, "yoy_eps"),
            "roe_yoy": _number(row, "yoy_roe"),
            "total_assets_growth": _number(row, "growth_assets"),
            "equity_growth": _number(row, "yoy_equity"),
            "book_value_per_share_growth": _number(row, "growth_bps"),
            "prior_revenue": _number(row, "or_last_year"),
            "prior_operating_profit": _number(row, "op_last_year"),
            "prior_total_profit": _number(row, "tp_last_year"),
            "prior_net_profit": _number(row, "np_last_year"),
            "prior_eps": _number(row, "eps_last_year"),
            "opening_net_assets": _number(row, "open_net_assets"),
            "opening_book_value_per_share": _number(row, "open_bps"),
            "performance_summary": _text(row, "perf_summary"),
            "is_audited": _boolean(row, "is_audit"),
            "remark": _text(row, "remark"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "express")
    ]


def _convert_announcements(
    payloads: SourcePayloads,
    fetched_at: datetime,
    security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    rows = []
    for row in _payload(payloads, "tushare", "anns_d"):
        announcement_date = _date(row, "ann_date", required=True)
        assert announcement_date is not None
        published_at = _datetime_value(row, "rec_time") or datetime.combine(
            announcement_date, datetime.min.time(), tzinfo=UTC
        )
        rows.append(
            {
                "ts_code": standard_security_code(_text(row, "ts_code"), security_code_by_alias),
                "announcement_date": announcement_date,
                "published_at": published_at,
                "security_name": _text(row, "name"),
                "title": _text(row, "title", required=True),
                "source_url": _text(row, "url"),
                **_timestamps(row, fetched_at),
            }
        )
    return _deduplicate(rows, "ts_code", "published_at", "title")


def _convert_index_master(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "index_code": standard_index_code(_text(row, "ts_code", required=True)),
            "name": _text(row, "name", required=True),
            "full_name": _text(row, "fullname"),
            "market": _text(row, "market"),
            "publisher": _text(row, "publisher"),
            "index_type": _text(row, "index_type"),
            "category": _text(row, "category"),
            "base_date": _date(row, "base_date"),
            "base_point": _number(row, "base_point"),
            "list_date": _date(row, "list_date"),
            "weight_rule": _text(row, "weight_rule"),
            "description": _text(row, "desc"),
            "expire_date": _date(row, "exp_date"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "index_basic")
    ]


def _convert_fund_nav(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code", required=True)),
            "nav_date": _date(row, "nav_date", required=True),
            "announcement_date": _date(row, "ann_date"),
            "unit_nav": _number(row, "unit_nav"),
            "accumulated_nav": _number(row, "accum_nav"),
            "accumulated_dividend": _number(row, "accum_div"),
            "net_assets": _number(row, "net_asset"),
            "total_net_assets": _number(row, "total_netasset"),
            "adjusted_nav": _number(row, "adj_nav"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fund_nav")
    ]


def _convert_fund_adjustment_factors(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    return [
        {
            "ts_code": standard_security_code(_text(row, "ts_code", required=True)),
            "effective_date": _date(row, "trade_date", required=True),
            "raw_factor": _number(row, "adj_factor"),
            **_timestamps(row, fetched_at),
        }
        for row in _payload(payloads, "tushare", "fund_adj")
    ]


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


_TUSHARE_MACRO_FIELDS = MappingProxyType(
    {
        "cn_gdp": {
            "gdp": ("gdp", "亿元"),
            "gdp_yoy": ("gdp_yoy", "%"),
            "pi": ("gdp_primary", "亿元"),
            "pi_yoy": ("gdp_primary_yoy", "%"),
            "si": ("gdp_secondary", "亿元"),
            "si_yoy": ("gdp_secondary_yoy", "%"),
            "ti": ("gdp_tertiary", "亿元"),
            "ti_yoy": ("gdp_tertiary_yoy", "%"),
        },
        "cn_cpi": {
            "nt_val": ("cpi", "指数点"),
            "nt_yoy": ("cpi_yoy", "%"),
            "nt_mom": ("cpi_mom", "%"),
        },
        "cn_pmi": {
            "pmi010000": ("manufacturing_pmi", "指数点"),
            "pmi020100": ("non_manufacturing_pmi", "指数点"),
            "pmi030000": ("composite_pmi", "指数点"),
        },
    }
)


def _convert_macro(
    payloads: SourcePayloads,
    fetched_at: datetime,
    _security_code_by_alias: Mapping[str, str],
) -> list[StandardRow]:
    result = []
    for api, field_map in _TUSHARE_MACRO_FIELDS.items():
        for row in _payload(payloads, "tushare", api):
            period = _date(row, "quarter", "month", "q", "m", required=True)
            for source_field, (code, unit) in field_map.items():
                value = _number(row, source_field)
                if value is None:
                    continue
                result.append(
                    {
                        "indicator_code": code,
                        "indicator_name": code,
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
    tushare_tenors = {
        "on": "隔夜",
        "1w": "1周",
        "2w": "2周",
        "1m": "1月",
        "3m": "3月",
        "6m": "6月",
        "9m": "9月",
        "1y": "1年",
        "5y": "5年",
    }
    for api, curve_code in (("shibor", "shibor"), ("shibor_lpr", "lpr")):
        for row in _payload(payloads, "tushare", api):
            for source_field, tenor in tushare_tenors.items():
                rate = _number(row, source_field, scale=0.01)
                if rate is None:
                    continue
                result.append(
                    {
                        "curve_code": curve_code,
                        "tenor": tenor,
                        "rate_date": _date(row, "date", required=True),
                        "rate": rate,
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
    api: str,
    code_field: str,
) -> list[StandardRow]:
    rows = _payload(payloads, "akshare", api)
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
        api="stock_zh_a_spot_em",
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
        api="fund_etf_spot_em",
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
        api="stock_zh_index_spot_em",
        code_field="index_code",
    )


_CONVERTERS = MappingProxyType(
    {
        "cn_a_instruments": _convert_instruments,
        "cn_a_trade_calendar": _convert_calendar,
        "cn_a_daily_bars": _convert_daily_bars,
        "cn_a_daily_valuation": _convert_daily_valuation,
        "cn_a_adjustment_factors": _convert_adjustment_factors,
        "cn_a_name_history": _convert_name_history,
        "cn_a_suspensions": _convert_suspensions,
        "cn_a_price_limits": _convert_price_limits,
        "cn_a_money_flows": _convert_money_flows,
        "cn_a_margin_details": _convert_margin_details,
        "cn_a_share_float": _convert_share_float,
        "cn_a_earnings_forecasts": _convert_earnings_forecasts,
        "cn_a_earnings_express": _convert_earnings_express,
        "cn_a_announcements": _convert_announcements,
        "cn_a_financial_indicators": _convert_financial_indicators,
        "cn_a_financial_facts": _convert_financial_facts,
        "cn_a_corporate_actions": _convert_corporate_actions,
        "cn_index_daily_bars": _convert_index_bars,
        "cn_index_master": _convert_index_master,
        "cn_index_constituents": _convert_index_constituents,
        "cn_a_industry_memberships": _convert_industry_memberships,
        "cn_fund_master": _convert_fund_master,
        "cn_fund_daily_bars": _convert_fund_bars,
        "cn_fund_nav": _convert_fund_nav,
        "cn_fund_adjustment_factors": _convert_fund_adjustment_factors,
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
