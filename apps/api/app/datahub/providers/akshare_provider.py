from __future__ import annotations

import asyncio
import importlib
from datetime import date
from typing import Protocol, cast

from app.datahub.providers.common import (
    NormalizedDailyBar,
    ProviderHealth,
    decimal_from,
    format_compact_date,
    normalize_cn_a_symbol,
    parse_compact_date,
    utc_now,
)


class AKShareClient(Protocol):
    def stock_zh_a_hist(
        self,
        *,
        symbol: str,
        period: str,
        start_date: str,
        end_date: str,
        adjust: str,
    ) -> list[dict[str, object]]: ...


class AKShareProvider:
    provider_code = "akshare"
    provider_type = "supplemental"

    def __init__(self, *, client: AKShareClient | None = None) -> None:
        self.client = client

    async def health_check(self) -> ProviderHealth:
        try:
            self.client or load_akshare_client()
        except Exception as error:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="FAILED",
                message=f"AKShare 探活请求失败：{error}",
                checked_at=utc_now(),
                details={
                    "provider_type": self.provider_type,
                    "overwrite_policy": "requires_explicit_fallback",
                },
            )
        return ProviderHealth(
            provider_code=self.provider_code,
            status="OK",
            message="AKShare 探活请求成功。",
            checked_at=utc_now(),
            details={
                "provider_type": self.provider_type,
                "overwrite_policy": "requires_explicit_fallback",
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
            payload = await asyncio.to_thread(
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

    def normalize_daily_bars(
        self,
        payload: list[dict[str, object]],
        *,
        exchange_by_symbol: dict[str, str] | None = None,
        fallback_allowed: bool = False,
    ) -> list[NormalizedDailyBar]:
        exchange_by_symbol = exchange_by_symbol or {}
        records = []
        for row in payload:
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


def load_akshare_client() -> AKShareClient:
    try:
        module = importlib.import_module("akshare")
    except ImportError as exc:
        raise RuntimeError(
            "AKShare is not installed. Install akshare or inject an AKShare-compatible client."
        ) from exc
    return cast(AKShareClient, module)
