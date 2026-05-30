from __future__ import annotations

import asyncio
import importlib
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Protocol, cast

from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedDailyBar,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
    ProviderHealth,
    decimal_from,
    format_compact_date,
    normalize_cn_a_symbol,
    optional_decimal_from,
    parse_compact_date,
    symbol_exchange,
    utc_now,
)

AKSHARE_DIRECT_HOSTS = (
    "push2his.eastmoney.com",
    "push2.eastmoney.com",
    "quote.eastmoney.com",
    "datacenter-web.eastmoney.com",
    ".eastmoney.com",
    "eastmoney.com",
    "finance.sina.com.cn",
    "vip.stock.finance.sina.com.cn",
)
_AKSHARE_PROXY_ENV_LOCK = threading.RLock()


class AKShareClient(Protocol):
    def stock_info_a_code_name(self) -> object: ...

    def tool_trade_date_hist_sina(self) -> object: ...

    def stock_zh_a_hist(
        self,
        *,
        symbol: str,
        period: str,
        start_date: str,
        end_date: str,
        adjust: str,
    ) -> object: ...

    def stock_zh_a_daily(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str,
    ) -> object: ...

    def stock_financial_analysis_indicator(self, symbol: str) -> object: ...


class AKShareProvider:
    provider_code = "akshare"
    provider_type = "supplemental"
    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }

    def __init__(self, *, client: AKShareClient | None = None) -> None:
        self.client = client

    async def health_check(self) -> ProviderHealth:
        probe_api = "tool_trade_date_hist_sina"
        try:
            client = self.client or load_akshare_client()
            payload = await call_akshare_client(
                client.tool_trade_date_hist_sina,
            )
            sample_count = len(rows_from_payload(payload))
        except Exception as error:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="FAILED",
                message=f"AKShare 探活请求失败：{error}",
                checked_at=utc_now(),
                details={
                    "provider_type": self.provider_type,
                    "failure_kind": "provider_probe_failed",
                    "overwrite_policy": "requires_explicit_fallback",
                    "probe_api": probe_api,
                    "suggested_action": "请稍后重试，或改用 TuShare Pro 主源完成同步。",
                },
            )
        if sample_count == 0:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="DEGRADED",
                message="AKShare 已加载，但交易日历探活未返回记录。",
                checked_at=utc_now(),
                details={
                    "provider_type": self.provider_type,
                    "overwrite_policy": "requires_explicit_fallback",
                    "probe_api": probe_api,
                    "sample_count": 0,
                    "suggested_action": "请稍后重试，或改用 TuShare Pro 主源完成同步。",
                },
            )
        return ProviderHealth(
            provider_code=self.provider_code,
            status="OK",
            message=f"AKShare 轻量探活成功，返回 {sample_count} 条交易日历记录。",
            checked_at=utc_now(),
            details={
                "provider_type": self.provider_type,
                "overwrite_policy": "requires_explicit_fallback",
                "probe_api": probe_api,
                "sample_count": sample_count,
                "suggested_action": "适合作为公开补充源、校验源和轻量研究源。",
            },
        )

    async def fetch_daily_bars(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
        exchange_by_symbol: dict[str, str] | None = None,
        fallback_allowed: bool = False,
    ) -> list[NormalizedDailyBar]:
        client = self.client or load_akshare_client()
        bars: list[NormalizedDailyBar] = []
        for symbol in symbols:
            raw_symbol = symbol.split(".", maxsplit=1)[0]
            payload = await call_akshare_client(
                client.stock_zh_a_hist,
                symbol=raw_symbol,
                period="daily",
                start_date=format_compact_date(start),
                end_date=format_compact_date(end),
                adjust="",
            )
            normalized_bars = self.normalize_daily_bars(
                payload,
                exchange_by_symbol=exchange_by_symbol,
                fallback_allowed=fallback_allowed,
            )
            bars.extend(
                NormalizedDailyBar(
                    market=bar.market,
                    symbol=bar.symbol,
                    trade_date=bar.trade_date,
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    volume=bar.volume,
                    amount=bar.amount,
                    lineage={**bar.lineage, "client": "akshare"},
                )
                for bar in normalized_bars
            )
        return bars

    async def fetch_instruments(self) -> list[NormalizedInstrument]:
        client = self.client or load_akshare_client()
        payload = await call_akshare_client(client.stock_info_a_code_name)
        return [
            NormalizedInstrument(
                market="CN_A",
                symbol=normalize_cn_a_symbol(str(value_for(row, "code", "代码", "证券代码"))),
                exchange=symbol_exchange(str(value_for(row, "code", "代码", "证券代码"))),
                name=str(value_for(row, "name", "名称", "股票简称")).strip(),
                instrument_type="stock",
                listing_status="listed",
                list_date=None,
                lot_size=100,
                tick_size="0.01",
                lineage={
                    "provider": self.provider_code,
                    "dataset": "cn_a_instruments",
                    "client": "akshare",
                },
            )
            for row in rows_from_payload(payload)
            if str(value_for(row, "code", "代码", "证券代码", default="")).strip()
        ]

    async def fetch_trade_calendar(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradeCalendar]:
        client = self.client or load_akshare_client()
        payload = await call_akshare_client(client.tool_trade_date_hist_sina)
        calendars: list[NormalizedTradeCalendar] = []
        previous_trade_date: date | None = None
        for row in rows_from_payload(payload):
            trade_date = parse_compact_date(value_for(row, "trade_date", "日期", "交易日"))
            if trade_date is None or trade_date < start or trade_date > end:
                continue
            calendars.append(
                NormalizedTradeCalendar(
                    market="CN_A",
                    exchange="SSE",
                    trade_date=trade_date,
                    is_open=True,
                    previous_trade_date=previous_trade_date,
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_trade_calendar",
                        "client": "akshare",
                    },
                )
            )
            previous_trade_date = trade_date
        return calendars

    async def fetch_adj_factors(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedAdjustmentFactor]:
        client = self.client or load_akshare_client()
        factors: list[NormalizedAdjustmentFactor] = []
        for symbol in symbols:
            payload = await call_akshare_client(
                client.stock_zh_a_daily,
                symbol=akshare_prefixed_symbol(symbol),
                start_date=format_compact_date(start),
                end_date=format_compact_date(end),
                adjust="qfq-factor",
            )
            factors.extend(self.normalize_adj_factors(payload, fallback_symbol=symbol))
        return factors

    async def fetch_finance_basic(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedFinanceBasic]:
        client = self.client or load_akshare_client()
        records: list[NormalizedFinanceBasic] = []
        for symbol in symbols:
            raw_symbol = symbol.split(".", maxsplit=1)[0]
            payload = await call_akshare_client(
                client.stock_financial_analysis_indicator,
                raw_symbol,
            )
            records.extend(self.normalize_finance_basic(payload, fallback_symbol=symbol))
        return records

    def normalize_daily_bars(
        self,
        payload: object,
        *,
        exchange_by_symbol: dict[str, str] | None = None,
        fallback_allowed: bool = False,
    ) -> list[NormalizedDailyBar]:
        exchange_by_symbol = exchange_by_symbol or {}
        records = []
        for row in rows_from_payload(payload):
            raw_symbol = str(row["股票代码"]).strip()
            trade_date = parse_compact_date(row["日期"])
            if trade_date is None:
                continue
            records.append(
                NormalizedDailyBar(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(
                        raw_symbol,
                        exchange_hint=exchange_by_symbol.get(raw_symbol),
                    ),
                    trade_date=trade_date,
                    open=decimal_from(row["开盘"]),
                    high=decimal_from(row["最高"]),
                    low=decimal_from(row["最低"]),
                    close=decimal_from(row["收盘"]),
                    volume=int(decimal_from(row["成交量"])),
                    amount=decimal_from(row["成交额"]),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_daily_bars",
                        "fallback_allowed": fallback_allowed,
                    },
                )
            )
        return records

    def normalize_adj_factors(
        self,
        payload: object,
        *,
        fallback_symbol: str,
    ) -> list[NormalizedAdjustmentFactor]:
        records = []
        for row in rows_from_payload(payload):
            trade_date = parse_compact_date(value_for(row, "date", "日期", "trade_date"))
            if trade_date is None:
                continue
            raw_symbol = str(
                value_for(row, "股票代码", "symbol", "code", default=fallback_symbol)
            ).strip()
            records.append(
                NormalizedAdjustmentFactor(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(raw_symbol),
                    trade_date=trade_date,
                    adj_factor=decimal_from(value_for(row, "adjust", "复权因子", "qfq_factor")),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_adj_factors",
                        "client": "akshare",
                    },
                )
            )
        return records

    def normalize_finance_basic(
        self,
        payload: object,
        *,
        fallback_symbol: str,
    ) -> list[NormalizedFinanceBasic]:
        records = []
        for row in rows_from_payload(payload):
            period_end = parse_compact_date(
                value_for(row, "报告期", "日期", "报告日期", "end_date", "period")
            )
            if period_end is None:
                continue
            raw_symbol = str(value_for(row, "股票代码", "symbol", "code", default=fallback_symbol))
            records.append(
                NormalizedFinanceBasic(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(raw_symbol or fallback_symbol),
                    period_end=period_end,
                    announcement_date=parse_compact_date(
                        value_for(row, "公告日期", "ann_date", default="")
                    ),
                    eps=optional_decimal_from(
                        value_for(row, "摊薄每股收益", "摊薄每股收益(元)", "eps", default=None)
                    ),
                    bps=optional_decimal_from(
                        value_for(row, "每股净资产", "每股净资产(元)", "bps", default=None)
                    ),
                    roe=optional_decimal_from(
                        value_for(row, "净资产收益率", "净资产收益率(%)", "roe", default=None)
                    ),
                    roa=optional_decimal_from(
                        value_for(row, "总资产报酬率", "总资产报酬率(%)", "roa", default=None)
                    ),
                    gross_profit_margin=optional_decimal_from(
                        value_for(
                            row,
                            "销售毛利率",
                            "销售毛利率(%)",
                            "gross_profit_margin",
                            default=None,
                        )
                    ),
                    net_profit_margin=optional_decimal_from(
                        value_for(
                            row,
                            "销售净利率",
                            "销售净利率(%)",
                            "net_profit_margin",
                            default=None,
                        )
                    ),
                    debt_to_assets=optional_decimal_from(
                        value_for(
                            row,
                            "资产负债率",
                            "资产负债率(%)",
                            "debt_to_assets",
                            default=None,
                        )
                    ),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_finance_basic",
                        "client": "akshare",
                    },
                )
            )
        return records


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


def load_akshare_client() -> AKShareClient:
    try:
        module = importlib.import_module("akshare")
    except ImportError as exc:
        raise RuntimeError(
            "AKShare is not installed. Install akshare or inject an AKShare-compatible client."
        ) from exc
    return cast(AKShareClient, module)


async def call_akshare_client[T](
    function: Callable[..., T],
    *args: object,
    **kwargs: object,
) -> T:
    return await asyncio.to_thread(lambda: run_akshare_client_call(function, *args, **kwargs))


def run_akshare_client_call[T](
    function: Callable[..., T],
    *args: object,
    **kwargs: object,
) -> T:
    with _AKSHARE_PROXY_ENV_LOCK:
        with akshare_direct_connection_env():
            return function(*args, **kwargs)


@contextmanager
def akshare_direct_connection_env() -> Iterator[None]:
    original_upper = os.environ.get("NO_PROXY")
    original_lower = os.environ.get("no_proxy")
    direct_hosts = merge_no_proxy_hosts(original_upper, original_lower, AKSHARE_DIRECT_HOSTS)
    os.environ["NO_PROXY"] = direct_hosts
    os.environ["no_proxy"] = direct_hosts
    try:
        yield
    finally:
        restore_optional_env("NO_PROXY", original_upper)
        restore_optional_env("no_proxy", original_lower)


def merge_no_proxy_hosts(*host_groups: str | tuple[str, ...] | None) -> str:
    hosts: list[str] = []
    seen: set[str] = set()
    for group in host_groups:
        if group is None:
            continue
        values = group if isinstance(group, tuple) else tuple(group.split(","))
        for value in values:
            host = value.strip()
            if not host or host in seen:
                continue
            hosts.append(host)
            seen.add(host)
    return ",".join(hosts)


def restore_optional_env(key: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value


def rows_from_payload(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, list):
        return [dict(row) for row in payload if isinstance(row, dict)]
    to_dict = getattr(payload, "to_dict", None)
    if callable(to_dict):
        records = to_dict("records")
        if isinstance(records, list):
            return [dict(row) for row in records if isinstance(row, dict)]
    return []


def akshare_prefixed_symbol(symbol: str) -> str:
    code, suffix = normalize_cn_a_symbol(symbol).split(".", maxsplit=1)
    prefix = {"SH": "sh", "SZ": "sz", "BJ": "bj"}.get(suffix, suffix.lower())
    return f"{prefix}{code}"
