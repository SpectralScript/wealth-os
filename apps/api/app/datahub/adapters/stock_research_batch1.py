from __future__ import annotations

from collections.abc import Sequence

from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.providers.common import normalize_cn_a_symbol, parse_compact_date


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
