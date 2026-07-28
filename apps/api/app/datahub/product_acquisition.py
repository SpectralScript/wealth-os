from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.datahub.adapters.ashare_core import (
    normalize_akshare_adj_factors,
    normalize_akshare_daily_bars,
    normalize_tushare_adj_factors,
    normalize_tushare_corporate_actions,
    normalize_tushare_daily_bars,
    normalize_tushare_trade_calendar,
    normalize_tushare_trading_status_events,
)
from app.datahub.providers.akshare_provider import akshare_prefixed_symbol
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
    NormalizedDailyBar,
    NormalizedTradeCalendar,
    NormalizedTradingStatusEvent,
    format_compact_date,
)
from app.datahub.raw_fetcher import RawDataResult


class ProductRawFetcher(Protocol):
    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
        *,
        fields: list[str] | None = None,
    ) -> RawDataResult: ...


@dataclass(frozen=True)
class DailyBarRawRequest:
    provider_code: str
    api_name: str
    params: dict[str, object]
    fields: list[str]


TUSHARE_DAILY_FIELDS = [
    "ts_code",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "vol",
    "amount",
]

TUSHARE_TRADE_CALENDAR_FIELDS = [
    "exchange",
    "cal_date",
    "is_open",
    "pretrade_date",
]

TUSHARE_TRADING_STATUS_FIELDS = [
    "ts_code",
    "trade_date",
    "suspend_timing",
    "suspend_type",
]

TUSHARE_ADJUSTMENT_FACTOR_FIELDS = [
    "ts_code",
    "trade_date",
    "adj_factor",
]

TUSHARE_CORPORATE_ACTION_FIELDS = [
    "ts_code",
    "end_date",
    "ann_date",
    "div_proc",
    "stk_div",
    "stk_bo_rate",
    "stk_co_rate",
    "cash_div",
    "cash_div_tax",
    "record_date",
    "ex_date",
    "pay_date",
    "div_listdate",
    "imp_ann_date",
    "base_date",
    "base_share",
]


def build_daily_bar_raw_requests(
    *,
    provider_code: str,
    symbols: list[str],
    start: date,
    end: date,
) -> list[DailyBarRawRequest]:
    requests: list[DailyBarRawRequest] = []
    for symbol in symbols:
        normalized_symbol = symbol.strip().upper()
        if provider_code == "tushare":
            requests.append(
                DailyBarRawRequest(
                    provider_code=provider_code,
                    api_name="daily",
                    params={
                        "ts_code": normalized_symbol,
                        "start_date": format_compact_date(start),
                        "end_date": format_compact_date(end),
                    },
                    fields=TUSHARE_DAILY_FIELDS,
                )
            )
            continue
        if provider_code == "akshare":
            requests.append(
                DailyBarRawRequest(
                    provider_code=provider_code,
                    api_name="stock_zh_a_hist",
                    params={
                        "symbol": normalized_symbol.split(".", maxsplit=1)[0],
                        "period": "daily",
                        "start_date": format_compact_date(start),
                        "end_date": format_compact_date(end),
                        "adjust": "",
                    },
                    fields=[],
                )
            )
            continue
        raise ValueError(f"数据产品暂不支持 provider：{provider_code}")
    return requests


async def fetch_daily_bar_raw_results(
    *,
    raw_fetcher: ProductRawFetcher,
    provider_code: str,
    symbols: list[str],
    start: date,
    end: date,
) -> list[RawDataResult]:
    results: list[RawDataResult] = []
    for request in build_daily_bar_raw_requests(
        provider_code=provider_code,
        symbols=symbols,
        start=start,
        end=end,
    ):
        results.append(
            await raw_fetcher.fetch(
                request.provider_code,
                request.api_name,
                request.params,
                fields=request.fields,
            )
        )
    return results


def normalize_daily_bar_raw_results(
    results: list[RawDataResult],
) -> list[NormalizedDailyBar]:
    normalized: list[NormalizedDailyBar] = []
    for result in results:
        if result.provider_code == "tushare":
            records = normalize_tushare_daily_bars(result.rows)
        elif result.provider_code == "akshare":
            records = normalize_akshare_daily_bars(result.rows)
        else:
            raise ValueError(f"数据产品暂不支持 provider：{result.provider_code}")
        normalized.extend(record for record in records if isinstance(record, NormalizedDailyBar))
    return sorted(normalized, key=lambda bar: (bar.trade_date, bar.symbol))


async def fetch_trade_calendar_raw_results(
    *,
    raw_fetcher: ProductRawFetcher,
    provider_code: str,
    start: date,
    end: date,
) -> list[RawDataResult]:
    if provider_code != "tushare":
        raise ValueError("A 股交易日历数据产品当前只允许使用 TuShare 主源。")
    return [
        await raw_fetcher.fetch(
            provider_code,
            "trade_cal",
            {
                "start_date": format_compact_date(start),
                "end_date": format_compact_date(end),
            },
            fields=TUSHARE_TRADE_CALENDAR_FIELDS,
        )
    ]


def normalize_trade_calendar_raw_results(
    results: list[RawDataResult],
) -> list[NormalizedTradeCalendar]:
    normalized: list[NormalizedTradeCalendar] = []
    for result in results:
        if result.provider_code != "tushare":
            raise ValueError(f"交易日历数据产品暂不支持 provider：{result.provider_code}")
        normalized.extend(
            record
            for record in normalize_tushare_trade_calendar(result.rows)
            if isinstance(record, NormalizedTradeCalendar)
        )
    return sorted(normalized, key=lambda item: item.trade_date)


async def fetch_trading_status_raw_results(
    *,
    raw_fetcher: ProductRawFetcher,
    provider_code: str,
    start: date,
    end: date,
) -> list[RawDataResult]:
    if provider_code != "tushare":
        raise ValueError("A 股停复牌数据产品当前只允许使用 TuShare 主源。")
    return [
        await raw_fetcher.fetch(
            provider_code,
            "suspend_d",
            {
                "start_date": format_compact_date(start),
                "end_date": format_compact_date(end),
            },
            fields=TUSHARE_TRADING_STATUS_FIELDS,
        )
    ]


def normalize_trading_status_raw_results(
    results: list[RawDataResult],
) -> list[NormalizedTradingStatusEvent]:
    normalized: list[NormalizedTradingStatusEvent] = []
    for result in results:
        if result.provider_code != "tushare":
            raise ValueError(f"停复牌数据产品暂不支持 provider：{result.provider_code}")
        normalized.extend(
            record
            for record in normalize_tushare_trading_status_events(result.rows)
            if isinstance(record, NormalizedTradingStatusEvent)
        )
    return sorted(
        normalized,
        key=lambda item: (
            item.trade_date,
            item.symbol,
            item.event_type,
            item.suspend_timing or "",
        ),
    )


async def fetch_adjustment_factor_raw_results(
    *,
    raw_fetcher: ProductRawFetcher,
    provider_code: str,
    symbols: list[str],
    start: date,
    end: date,
) -> list[RawDataResult]:
    results: list[RawDataResult] = []
    for symbol in symbols:
        normalized_symbol = symbol.strip().upper()
        if provider_code == "tushare":
            results.append(
                await raw_fetcher.fetch(
                    provider_code,
                    "adj_factor",
                    {
                        "ts_code": normalized_symbol,
                        "start_date": format_compact_date(start),
                        "end_date": format_compact_date(end),
                    },
                    fields=TUSHARE_ADJUSTMENT_FACTOR_FIELDS,
                )
            )
            continue
        if provider_code == "akshare":
            results.append(
                await raw_fetcher.fetch(
                    provider_code,
                    "stock_zh_a_daily",
                    {
                        "symbol": akshare_prefixed_symbol(normalized_symbol),
                        "start_date": format_compact_date(start),
                        "end_date": format_compact_date(end),
                        "adjust": "qfq-factor",
                    },
                )
            )
            continue
        raise ValueError(f"复权因子数据产品暂不支持 provider：{provider_code}")
    return results


def normalize_adjustment_factor_raw_results(
    results: list[RawDataResult],
) -> list[NormalizedAdjustmentFactor]:
    normalized: list[NormalizedAdjustmentFactor] = []
    for result in results:
        if result.provider_code == "tushare":
            records = normalize_tushare_adj_factors(result.rows)
        elif result.provider_code == "akshare":
            records = normalize_akshare_adj_factors(result.rows)
        else:
            raise ValueError(f"复权因子数据产品暂不支持 provider：{result.provider_code}")
        normalized.extend(
            record for record in records if isinstance(record, NormalizedAdjustmentFactor)
        )
    return sorted(normalized, key=lambda item: (item.trade_date, item.symbol))


async def fetch_corporate_action_raw_results(
    *,
    raw_fetcher: ProductRawFetcher,
    provider_code: str,
    symbols: list[str],
) -> list[RawDataResult]:
    if provider_code != "tushare":
        raise ValueError("A 股公司行动数据产品当前只允许使用 TuShare 主源。")
    return [
        await raw_fetcher.fetch(
            provider_code,
            "dividend",
            {"ts_code": symbol.strip().upper()},
            fields=TUSHARE_CORPORATE_ACTION_FIELDS,
        )
        for symbol in symbols
    ]


def normalize_corporate_action_raw_results(
    results: list[RawDataResult],
) -> list[NormalizedCorporateAction]:
    normalized: list[NormalizedCorporateAction] = []
    for result in results:
        if result.provider_code != "tushare":
            raise ValueError(f"公司行动数据产品暂不支持 provider：{result.provider_code}")
        normalized.extend(
            record
            for record in normalize_tushare_corporate_actions(result.rows)
            if isinstance(record, NormalizedCorporateAction)
        )
    return sorted(
        normalized,
        key=lambda item: (
            item.ex_date,
            item.symbol,
            item.source_event_id,
            item.source_hash,
        ),
    )
