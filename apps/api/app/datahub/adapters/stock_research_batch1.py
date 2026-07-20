from __future__ import annotations

from collections.abc import Sequence

from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.providers.common import normalize_cn_a_symbol, parse_compact_date


def normalize_tushare_fundamental_indicators(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return _normalize_fundamental_indicators(
        rows,
        provider_code="tushare",
        provider_api=provider_api or "fina_indicator",
    )


def normalize_akshare_fundamental_indicators(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return _normalize_fundamental_indicators(
        rows,
        provider_code="akshare",
        provider_api=provider_api or "stock_financial_analysis_indicator",
    )


def _normalize_fundamental_indicators(
    rows: list[dict[str, object]],
    *,
    provider_code: str,
    provider_api: str,
) -> Sequence[NormalizedDataItemRow]:
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        period_end = parse_compact_date(
            value_for(row, "end_date", "period", "报告期", "日期", "报告日期")
        )
        raw_symbol = value_for(row, "ts_code", "symbol", "code", "股票代码")
        if period_end is None or raw_symbol is None:
            continue
        announcement_date = parse_compact_date(
            value_for(row, "ann_date", "announcement_date", "公告日期")
        )
        instrument_code = normalize_cn_a_symbol(str(raw_symbol))
        metrics = {
            "eps": value_for(row, "eps", "摊薄每股收益", "摊薄每股收益(元)"),
            "bps": value_for(row, "bps", "每股净资产", "每股净资产(元)"),
            "roe_percent": value_for(
                row,
                "roe",
                "净资产收益率",
                "净资产收益率(%)",
            ),
            "roa_percent": value_for(
                row,
                "roa",
                "总资产报酬率",
                "总资产报酬率(%)",
            ),
            "gross_profit_margin_percent": value_for(
                row,
                "grossprofit_margin",
                "gross_profit_margin",
                "销售毛利率",
                "销售毛利率(%)",
            ),
            "net_profit_margin_percent": value_for(
                row,
                "netprofit_margin",
                "net_profit_margin",
                "销售净利率",
                "销售净利率(%)",
            ),
            "debt_to_assets_percent": value_for(
                row,
                "debt_to_assets",
                "资产负债率",
                "资产负债率(%)",
            ),
        }
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_a_finance_basic",
                provider_code=provider_code,
                key={
                    "instrument_code": instrument_code,
                    "period_end": period_end.isoformat(),
                },
                values={
                    "announcement_date": (
                        announcement_date.isoformat() if announcement_date is not None else None
                    ),
                    **{metric: value for metric, value in metrics.items() if value is not None},
                },
                lineage={
                    "provider": provider_code,
                    "dataset": "cn_a_finance_basic",
                    "provider_api": provider_api,
                    "source_symbol": str(raw_symbol),
                    "normalization": "percent-fields-explicit-v1",
                },
                effective_at=period_end,
                known_at=announcement_date,
            )
        )
    return records


def normalize_tushare_daily_indicators(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedDataItemRow]:
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        trade_date = parse_compact_date(row.get("trade_date"))
        if trade_date is None:
            continue
        instrument_code = normalize_cn_a_symbol(str(row["ts_code"]))
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_a_daily_indicators",
                provider_code="tushare",
                key={
                    "instrument_code": instrument_code,
                    "trade_date": trade_date.isoformat(),
                },
                values=without_keys(row, {"ts_code", "trade_date"}),
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_a_daily_indicators",
                    "provider_api": "daily_basic",
                    "source_symbol": row["ts_code"],
                },
            )
        )
    return records


def normalize_tushare_financial_statement(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    statement_type = provider_api or "unknown"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        period_end = parse_compact_date(row.get("end_date"))
        if period_end is None:
            continue
        instrument_code = normalize_cn_a_symbol(str(row["ts_code"]))
        values = without_keys(row, {"ts_code", "end_date"})
        announcement_date = parse_compact_date(row.get("ann_date"))
        if announcement_date is not None:
            values["announce_date"] = announcement_date.isoformat()
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_a_financial_statements",
                provider_code="tushare",
                key={
                    "instrument_code": instrument_code,
                    "period_end": period_end.isoformat(),
                    "statement_type": statement_type,
                },
                values=values,
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_a_financial_statements",
                    "provider_api": statement_type,
                    "source_symbol": row["ts_code"],
                },
            )
        )
    return records


def normalize_tushare_index_daily_bars(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedDataItemRow]:
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        trade_date = parse_compact_date(row.get("trade_date"))
        if trade_date is None:
            continue
        index_code = str(row["ts_code"]).strip().upper()
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_index_daily_bars",
                provider_code="tushare",
                key={
                    "index_code": index_code,
                    "trade_date": trade_date.isoformat(),
                },
                values=without_keys(row, {"ts_code", "trade_date"}),
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_index_daily_bars",
                    "provider_api": "index_daily",
                    "source_symbol": row["ts_code"],
                },
            )
        )
    return records


def normalize_akshare_index_daily_bars(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "index_zh_a_hist"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        trade_date = parse_compact_date(value_for(row, "trade_date", "date", "日期"))
        index_code = normalize_cn_index_code(
            str(value_for(row, "index_code", "symbol", "代码", "指数代码"))
        )
        if trade_date is None or not index_code:
            continue
        values = {
            "open": value_for(row, "open", "开盘"),
            "high": value_for(row, "high", "最高"),
            "low": value_for(row, "low", "最低"),
            "close": value_for(row, "close", "收盘"),
            "volume": value_for(row, "volume", "vol", "成交量"),
            "amount": value_for(row, "amount", "成交额"),
        }
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_index_daily_bars",
                provider_code="akshare",
                key={
                    "index_code": index_code,
                    "trade_date": trade_date.isoformat(),
                },
                values={key: value for key, value in values.items() if value is not None},
                lineage={
                    "provider": "akshare",
                    "dataset": "cn_index_daily_bars",
                    "provider_api": api_name,
                    "source_symbol": index_code,
                },
            )
        )
    return records


def normalize_tushare_index_weights(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedDataItemRow]:
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        trade_date = parse_compact_date(row.get("trade_date"))
        if trade_date is None:
            continue
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_index_weights",
                provider_code="tushare",
                key={
                    "index_code": str(row["index_code"]).strip().upper(),
                    "instrument_code": normalize_cn_a_symbol(str(row["con_code"])),
                    "trade_date": trade_date.isoformat(),
                },
                values=without_keys(row, {"index_code", "con_code", "trade_date"}),
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_index_weights",
                    "provider_api": "index_weight",
                    "source_index": row["index_code"],
                    "source_symbol": row["con_code"],
                },
            )
        )
    return records


def normalize_tushare_etf_tracking_index(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "fund_basic"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        instrument_code = normalize_cn_a_symbol(str(row.get("ts_code", "")))
        index_code = str(row.get("index_code", "")).strip().upper()
        # 只接受供应商给出的稳定标识；benchmark 文本不可用于猜测指数代码。
        if not instrument_code or not index_code:
            continue
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_etf_tracking_index",
                provider_code="tushare",
                key={"instrument_code": instrument_code},
                values={
                    "index_code": index_code,
                    "index_name": row.get("index_name"),
                    "fund_name": row.get("name"),
                    "benchmark": row.get("benchmark"),
                    "management": row.get("management"),
                    "custodian": row.get("custodian"),
                },
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_etf_tracking_index",
                    "provider_api": api_name,
                    "source_symbol": row.get("ts_code"),
                    "identifier_policy": "explicit_index_code_only",
                },
            )
        )
    return records


def normalize_tushare_sw_industry_membership(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "index_member"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        instrument_code = normalize_cn_a_symbol(str(row.get("ts_code", "")))
        in_date = parse_compact_date(row.get("in_date"))
        level_1_name = str(row.get("l1_name", "")).strip()
        if not instrument_code or in_date is None or not level_1_name:
            continue
        out_date = (
            parse_compact_date(row.get("out_date"))
            if row.get("out_date") not in (None, "")
            else None
        )
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_sw_industry_membership",
                provider_code="tushare",
                key={
                    "instrument_code": instrument_code,
                    "in_date": in_date.isoformat(),
                },
                values={
                    "out_date": out_date.isoformat() if out_date is not None else None,
                    "level_1_code": row.get("l1_code"),
                    "level_1_name": level_1_name,
                    "level_2_code": row.get("l2_code"),
                    "level_2_name": row.get("l2_name"),
                    "level_3_code": row.get("l3_code"),
                    "level_3_name": row.get("l3_name"),
                    "is_new": row.get("is_new"),
                },
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_sw_industry_membership",
                    "provider_api": api_name,
                    "source_symbol": row.get("ts_code"),
                    "classification_scheme": "SW",
                },
                effective_at=in_date,
            )
        )
    return records


def without_keys(row: dict[str, object], ignored_keys: set[str]) -> dict[str, object]:
    return {key: value for key, value in row.items() if key not in ignored_keys}


def value_for(row: dict[str, object], *keys: str) -> object | None:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def normalize_cn_index_code(raw_code: str) -> str:
    code = raw_code.strip().upper()
    if not code:
        return ""
    if "." in code:
        return normalize_cn_a_symbol(code)
    if code.startswith(("SH", "SZ", "BJ")) and len(code) > 2:
        suffix = code[:2]
        return f"{code[2:]}.{suffix}"
    if code.startswith("399"):
        return f"{code}.SZ"
    if code.startswith("000"):
        return f"{code}.SH"
    return normalize_cn_a_symbol(code)
