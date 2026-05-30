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
