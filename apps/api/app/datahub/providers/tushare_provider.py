from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from typing import Any, Protocol, cast

from app.core.config import Settings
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


class TushareProClient(Protocol):
    def query(self, api_name: str, **params: object) -> object: ...


class TushareProvider:
    provider_code = "tushare"
    provider_type = "primary"
    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }

    def __init__(
        self,
        *,
        token: str | None,
        base_url: str = "https://api.tushare.pro",
        pro_client: TushareProClient | None = None,
    ) -> None:
        self.token = token
        self.base_url = base_url
        self.pro_client = pro_client

    @classmethod
    def from_settings(cls, settings: Settings) -> TushareProvider:
        return cls(token=settings.tushare_token, base_url=settings.tushare_base_url)

    async def health_check(self) -> ProviderHealth:
        probe_api = "daily"
        probe_symbol = "000001.SZ"
        if not self.token:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="DEGRADED",
                message="TuShare Token 未配置。",
                checked_at=utc_now(),
                details={
                    "provider_type": self.provider_type,
                    "failure_kind": "missing_credentials",
                    "probe_api": probe_api,
                    "probe_symbol": probe_symbol,
                    "suggested_action": "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。",
                },
            )
        try:
            payload = await self.fetch_api(
                probe_api,
                params={
                    "ts_code": probe_symbol,
                    "start_date": "20200102",
                    "end_date": "20200102",
                },
                fields=["ts_code", "trade_date", "close"],
            )
        except Exception as error:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="FAILED",
                message=f"TuShare 探活请求失败：{error}",
                checked_at=utc_now(),
                details={
                    "provider_type": self.provider_type,
                    "failure_kind": "provider_probe_failed",
                    "probe_api": probe_api,
                    "probe_symbol": probe_symbol,
                    "suggested_action": "请检查 TuShare Token、网络和上游服务状态后重新测试连接。",
                },
            )
        items = payload.get("items")
        sample_count = len(items) if isinstance(items, list) else 0
        return ProviderHealth(
            provider_code=self.provider_code,
            status="OK",
            message="TuShare 探活请求成功。",
            checked_at=utc_now(),
            details={
                "provider_type": self.provider_type,
                "probe_api": probe_api,
                "probe_symbol": probe_symbol,
                "sample_count": sample_count,
                "suggested_action": "可作为数据项主源或备用源。",
            },
        )

    async def fetch_api(
        self,
        api_name: str,
        *,
        params: dict[str, object],
        fields: list[str],
    ) -> dict[str, object]:
        if not self.token:
            raise ValueError("TuShare token is not configured.")

        client = self.get_pro_client()
        fields_text = ",".join(fields)
        try:
            response_payload = await asyncio.to_thread(
                client.query,
                api_name,
                fields=fields_text,
                **params,
            )
        except Exception as error:
            raise RuntimeError(f"TuShare SDK request failed: {error}") from error
        return normalize_tushare_sdk_payload(response_payload, fallback_fields=fields)

    def get_pro_client(self) -> TushareProClient:
        if not self.token:
            raise ValueError("TuShare token is not configured.")
        if self.pro_client is None:
            self.pro_client = create_tushare_pro_client(self.token)
        return self.pro_client

    async def fetch_daily_bars(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]:
        fields = ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]
        bars: list[NormalizedDailyBar] = []
        for symbol in symbols:
            normalized_symbol = normalize_cn_a_symbol(symbol)
            payload = await self.fetch_api(
                "daily",
                params={
                    "ts_code": normalized_symbol,
                    "start_date": format_compact_date(start),
                    "end_date": format_compact_date(end),
                },
                fields=fields,
            )
            bars.extend(
                replace(
                    bar,
                    lineage={
                        **bar.lineage,
                        "sdk": "tushare",
                    },
                )
                for bar in self.normalize_daily_bars(payload)
            )
        return bars

    async def fetch_instruments(self) -> list[NormalizedInstrument]:
        fields = ["ts_code", "name", "list_status", "list_date"]
        payload = await self.fetch_api(
            "stock_basic",
            params={"list_status": "L"},
            fields=fields,
        )
        return [
            replace(record, lineage={**record.lineage, "sdk": "tushare"})
            for record in self.normalize_instruments(payload)
        ]

    async def fetch_trade_calendar(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradeCalendar]:
        fields = ["exchange", "cal_date", "is_open", "pretrade_date"]
        payload = await self.fetch_api(
            "trade_cal",
            params={
                "start_date": format_compact_date(start),
                "end_date": format_compact_date(end),
            },
            fields=fields,
        )
        return [
            replace(record, lineage={**record.lineage, "sdk": "tushare"})
            for record in self.normalize_trade_calendar(payload, market="CN_A")
        ]

    async def fetch_adj_factors(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedAdjustmentFactor]:
        fields = ["ts_code", "trade_date", "adj_factor"]
        factors: list[NormalizedAdjustmentFactor] = []
        for symbol in symbols:
            normalized_symbol = normalize_cn_a_symbol(symbol)
            payload = await self.fetch_api(
                "adj_factor",
                params={
                    "ts_code": normalized_symbol,
                    "start_date": format_compact_date(start),
                    "end_date": format_compact_date(end),
                },
                fields=fields,
            )
            factors.extend(
                replace(record, lineage={**record.lineage, "sdk": "tushare"})
                for record in self.normalize_adj_factors(payload)
            )
        return factors

    async def fetch_finance_basic(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedFinanceBasic]:
        fields = [
            "ts_code",
            "ann_date",
            "end_date",
            "eps",
            "bps",
            "roe",
            "roa",
            "grossprofit_margin",
            "netprofit_margin",
            "debt_to_assets",
        ]
        records: list[NormalizedFinanceBasic] = []
        for symbol in symbols:
            normalized_symbol = normalize_cn_a_symbol(symbol)
            payload = await self.fetch_api(
                "fina_indicator",
                params={"ts_code": normalized_symbol},
                fields=fields,
            )
            records.extend(
                replace(record, lineage={**record.lineage, "sdk": "tushare"})
                for record in self.normalize_finance_basic(payload)
            )
        return records

    def normalize_instruments(self, payload: dict[str, object]) -> list[NormalizedInstrument]:
        records = []
        for row in iter_tushare_rows(payload):
            symbol = normalize_cn_a_symbol(str(row["ts_code"]))
            records.append(
                NormalizedInstrument(
                    market="CN_A",
                    symbol=symbol,
                    exchange=symbol_exchange(symbol),
                    name=str(row["name"]).strip(),
                    instrument_type="stock",
                    listing_status=normalize_listing_status(row.get("list_status")),
                    list_date=parse_compact_date(row.get("list_date")),
                    lot_size=100,
                    tick_size="0.01",
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_instruments",
                        "source_symbol": row["ts_code"],
                    },
                )
            )
        return records

    def normalize_trade_calendar(
        self,
        payload: dict[str, object],
        *,
        market: str = "CN_A",
    ) -> list[NormalizedTradeCalendar]:
        records = []
        for row in iter_tushare_rows(payload):
            trade_date = parse_compact_date(row["cal_date"])
            previous_trade_date = parse_compact_date(row.get("pretrade_date"))
            if trade_date is None:
                continue
            records.append(
                NormalizedTradeCalendar(
                    market=market,
                    exchange=str(row["exchange"]).strip(),
                    trade_date=trade_date,
                    is_open=str(row["is_open"]).strip() == "1",
                    previous_trade_date=previous_trade_date,
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_trade_calendar",
                    },
                )
            )
        return records

    def normalize_daily_bars(self, payload: dict[str, object]) -> list[NormalizedDailyBar]:
        records = []
        for row in iter_tushare_rows(payload):
            trade_date = parse_compact_date(row["trade_date"])
            if trade_date is None:
                continue
            records.append(
                NormalizedDailyBar(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(str(row["ts_code"])),
                    trade_date=trade_date,
                    open=decimal_from(row["open"]),
                    high=decimal_from(row["high"]),
                    low=decimal_from(row["low"]),
                    close=decimal_from(row["close"]),
                    volume=int(decimal_from(row["vol"])),
                    amount=decimal_from(row["amount"]),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_daily_bars",
                        "source_symbol": row["ts_code"],
                    },
                )
            )
        return records

    def normalize_adj_factors(
        self,
        payload: dict[str, object],
    ) -> list[NormalizedAdjustmentFactor]:
        records = []
        for row in iter_tushare_rows(payload):
            trade_date = parse_compact_date(row["trade_date"])
            if trade_date is None:
                continue
            records.append(
                NormalizedAdjustmentFactor(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(str(row["ts_code"])),
                    trade_date=trade_date,
                    adj_factor=decimal_from(row["adj_factor"]),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_adj_factors",
                        "source_symbol": row["ts_code"],
                    },
                )
            )
        return records

    def normalize_finance_basic(self, payload: dict[str, object]) -> list[NormalizedFinanceBasic]:
        records = []
        for row in iter_tushare_rows(payload):
            period_end = parse_compact_date(row["end_date"])
            if period_end is None:
                continue
            records.append(
                NormalizedFinanceBasic(
                    market="CN_A",
                    symbol=normalize_cn_a_symbol(str(row["ts_code"])),
                    period_end=period_end,
                    announcement_date=parse_compact_date(row.get("ann_date")),
                    eps=optional_decimal_from(row.get("eps")),
                    bps=optional_decimal_from(row.get("bps")),
                    roe=optional_decimal_from(row.get("roe")),
                    roa=optional_decimal_from(row.get("roa")),
                    gross_profit_margin=optional_decimal_from(row.get("grossprofit_margin")),
                    net_profit_margin=optional_decimal_from(row.get("netprofit_margin")),
                    debt_to_assets=optional_decimal_from(row.get("debt_to_assets")),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_finance_basic",
                        "source_symbol": row["ts_code"],
                    },
                )
            )
        return records


def iter_tushare_rows(payload: dict[str, object]) -> Iterable[dict[str, Any]]:
    raw_fields = payload.get("fields", [])
    if not isinstance(raw_fields, list):
        return []
    fields = [str(field) for field in raw_fields]
    items = payload.get("items", [])
    if not isinstance(items, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, Sequence) and not isinstance(item, str):
            rows.append(dict(zip(fields, item, strict=False)))
    return rows


def normalize_listing_status(value: object) -> str:
    return {
        "L": "listed",
        "D": "delisted",
        "P": "paused",
    }.get(str(value).strip().upper(), "unknown")


def normalize_tushare_sdk_payload(
    raw_payload: object,
    *,
    fallback_fields: list[str],
) -> dict[str, object]:
    if isinstance(raw_payload, dict):
        if isinstance(raw_payload.get("data"), dict):
            data = raw_payload["data"]
            if isinstance(data, dict):
                return data
        has_tushare_payload_shape = isinstance(raw_payload.get("fields"), list) and isinstance(
            raw_payload.get("items"),
            list,
        )
        if has_tushare_payload_shape:
            return raw_payload

    if hasattr(raw_payload, "to_dict") and hasattr(raw_payload, "columns"):
        fields = [str(field) for field in raw_payload.columns]
        records = raw_payload.to_dict(orient="records")
        if not isinstance(records, list):
            raise RuntimeError("TuShare SDK response could not be converted to records.")
        return {
            "fields": fields or fallback_fields,
            "items": [
                [record.get(field) for field in fields]
                for record in records
                if isinstance(record, dict)
            ],
        }

    raise RuntimeError("TuShare SDK response format is not supported.")


def create_tushare_pro_client(token: str) -> TushareProClient:
    try:
        import tushare as ts  # type: ignore[import-untyped]
    except ImportError as error:
        raise RuntimeError("TuShare SDK 未安装，请安装 Python 包 tushare。") from error

    ts.set_token(token)
    client = ts.pro_api(token)
    if not hasattr(client, "query"):
        raise RuntimeError("TuShare SDK pro_api 未返回可用客户端。")
    return cast(TushareProClient, client)
