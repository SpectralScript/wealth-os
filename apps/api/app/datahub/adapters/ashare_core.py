from __future__ import annotations

from collections.abc import Sequence

from app.datahub.providers.akshare_provider import AKShareProvider
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
    NormalizedDailyBar,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
    NormalizedTradingStatusEvent,
    normalize_cn_a_symbol,
    parse_compact_date,
    symbol_exchange,
)
from app.datahub.providers.tushare_provider import TushareProvider

NormalizedAshareRecord = (
    NormalizedInstrument
    | NormalizedTradeCalendar
    | NormalizedDailyBar
    | NormalizedAdjustmentFactor
    | NormalizedCorporateAction
    | NormalizedFinanceBasic
    | NormalizedTradingStatusEvent
)


def normalize_tushare_instruments(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_instruments(tushare_payload(rows))


def normalize_akshare_instruments(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    records: list[NormalizedInstrument] = []
    for row in rows:
        raw_symbol = str(value_for(row, "code", "代码", "证券代码", default="")).strip()
        if not raw_symbol:
            continue
        records.append(
            NormalizedInstrument(
                market="CN_A",
                symbol=normalize_cn_a_symbol(raw_symbol),
                exchange=symbol_exchange(raw_symbol),
                name=str(value_for(row, "name", "名称", "股票简称", default="")).strip(),
                instrument_type="stock",
                listing_status="listed",
                list_date=None,
                lot_size=100,
                tick_size="0.01",
                lineage={
                    "provider": "akshare",
                    "dataset": "cn_a_instruments",
                    "client": "adapter",
                },
            )
        )
    return records


def normalize_tushare_trade_calendar(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_trade_calendar(
        tushare_payload(rows),
        market="CN_A",
    )


def normalize_akshare_trade_calendar(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    calendars: list[NormalizedTradeCalendar] = []
    previous_trade_date = None
    for row in rows:
        trade_date = parse_compact_date(value_for(row, "trade_date", "日期", "交易日"))
        if trade_date is None:
            continue
        calendars.append(
            NormalizedTradeCalendar(
                market="CN_A",
                exchange="SSE",
                trade_date=trade_date,
                is_open=True,
                previous_trade_date=previous_trade_date,
                lineage={
                    "provider": "akshare",
                    "dataset": "cn_a_trade_calendar",
                    "client": "adapter",
                },
            )
        )
        previous_trade_date = trade_date
    return calendars


def normalize_tushare_trading_status_events(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_trading_status_events(
        tushare_payload(rows)
    )


def normalize_tushare_daily_bars(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_daily_bars(tushare_payload(rows))


def normalize_akshare_daily_bars(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return AKShareProvider().normalize_daily_bars(rows)


def normalize_tushare_adj_factors(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_adj_factors(tushare_payload(rows))


def normalize_akshare_adj_factors(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return AKShareProvider().normalize_adj_factors(rows, fallback_symbol="")


def normalize_tushare_corporate_actions(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_corporate_actions(
        tushare_payload(rows)
    )


def normalize_tushare_finance_basic(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return TushareProvider(token="adapter").normalize_finance_basic(tushare_payload(rows))


def normalize_akshare_finance_basic(
    rows: list[dict[str, object]],
) -> Sequence[NormalizedAshareRecord]:
    return AKShareProvider().normalize_finance_basic(rows, fallback_symbol="")


def tushare_payload(rows: list[dict[str, object]]) -> dict[str, object]:
    fields = list(rows[0].keys()) if rows else []
    return {
        "fields": fields,
        "items": [[row.get(field) for field in fields] for row in rows],
    }


def value_for(
    row: dict[str, object],
    *keys: str,
    default: object | None = None,
) -> object:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    if default is not None:
        return default
    raise KeyError(keys[0])
