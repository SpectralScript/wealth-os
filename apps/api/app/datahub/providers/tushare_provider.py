from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from typing import Any, Protocol, cast

from app.core.config import Settings
from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
    NormalizedDailyBar,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
    NormalizedTradingStatusEvent,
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
        "cn_a_corporate_actions",
        "cn_a_finance_basic",
        "cn_a_trading_statuses",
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
        fields = [
            "ts_code",
            "name",
            "industry",
            "list_status",
            "list_date",
            "delist_date",
        ]
        records_by_symbol: dict[str, NormalizedInstrument] = {}
        for list_status in ("L", "D", "P", "G"):
            payload = await self.fetch_api(
                "stock_basic",
                params={"list_status": list_status},
                fields=fields,
            )
            for record in self.normalize_instruments(payload):
                existing = records_by_symbol.get(record.symbol)
                if existing is not None and existing.listing_status != record.listing_status:
                    raise ValueError(
                        "TuShare stock_basic 返回互相冲突的证券状态："
                        f"{record.symbol} 同时为 {existing.listing_status} "
                        f"和 {record.listing_status}。"
                    )
                records_by_symbol[record.symbol] = replace(
                    record,
                    lineage={**record.lineage, "sdk": "tushare"},
                )
        return list(records_by_symbol.values())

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

    async def fetch_corporate_actions(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedCorporateAction]:
        fields = [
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
        records: list[NormalizedCorporateAction] = []
        for symbol in symbols:
            normalized_symbol = normalize_cn_a_symbol(symbol)
            payload = await self.fetch_api(
                "dividend",
                params={"ts_code": normalized_symbol},
                fields=fields,
            )
            records.extend(
                replace(record, lineage={**record.lineage, "sdk": "tushare"})
                for record in self.normalize_corporate_actions(payload)
            )
        return records

    async def fetch_trading_status_events(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradingStatusEvent]:
        fields = ["ts_code", "trade_date", "suspend_timing", "suspend_type"]
        payload = await self.fetch_api(
            "suspend_d",
            params={
                "start_date": format_compact_date(start),
                "end_date": format_compact_date(end),
            },
            fields=fields,
        )
        return [
            replace(record, lineage={**record.lineage, "sdk": "tushare"})
            for record in self.normalize_trading_status_events(payload)
        ]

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
                    delist_date=parse_compact_date(row.get("delist_date")),
                    industry_name=(
                        str(row["industry"]).strip()
                        if row.get("industry") is not None and str(row["industry"]).strip()
                        else None
                    ),
                    industry_scheme="TUSHARE_INDUSTRY",
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_instruments",
                        "source_symbol": row["ts_code"],
                        "source_list_status": row.get("list_status"),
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
                    source_hash=stable_source_hash(
                        {
                            "ts_code": str(row["ts_code"]),
                            "trade_date": trade_date.isoformat(),
                            "adj_factor": str(row["adj_factor"]),
                        }
                    ),
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_adj_factors",
                        "source_symbol": row["ts_code"],
                    },
                )
            )
        return records

    def normalize_corporate_actions(
        self,
        payload: dict[str, object],
    ) -> list[NormalizedCorporateAction]:
        records: list[NormalizedCorporateAction] = []
        for row in iter_tushare_rows(payload):
            symbol = normalize_cn_a_symbol(str(row["ts_code"]))
            ex_date = parse_compact_date(row.get("ex_date"))
            period_end = parse_compact_date(row.get("end_date"))
            known_date = (
                parse_compact_date(row.get("ann_date"))
                or parse_compact_date(row.get("imp_ann_date"))
                or ex_date
            )
            if ex_date is None or known_date is None:
                continue
            terms = {
                "cash_dividend_before_tax_per_share": decimal_text(row.get("cash_div")),
                "cash_dividend_after_tax_per_share": decimal_text(row.get("cash_div_tax")),
                "stock_dividend_per_share": decimal_text(row.get("stk_div")),
                "bonus_share_per_share": decimal_text(row.get("stk_bo_rate")),
                "capitalization_share_per_share": decimal_text(row.get("stk_co_rate")),
                "base_share": decimal_text(row.get("base_share")),
                "base_date": optional_date_text(row.get("base_date")),
                "listing_date": optional_date_text(row.get("div_listdate")),
                "unit": "per_share",
            }
            normalized_terms: dict[str, object] = {
                key: value for key, value in terms.items() if value is not None
            }
            source_event_id = (
                f"dividend:{symbol}:"
                f"{period_end.isoformat() if period_end is not None else ex_date.isoformat()}"
            )
            source_payload: dict[str, object] = {
                "source_event_id": source_event_id,
                "ex_date": ex_date.isoformat(),
                "record_date": optional_date_text(row.get("record_date")),
                "payable_date": optional_date_text(row.get("pay_date")),
                "known_date": known_date.isoformat(),
                "status": normalize_dividend_status(row.get("div_proc")),
                "terms": normalized_terms,
            }
            records.append(
                NormalizedCorporateAction(
                    market="CN_A",
                    symbol=symbol,
                    action_type="dividend",
                    source_event_id=source_event_id,
                    source_hash=stable_source_hash(source_payload),
                    ex_date=ex_date,
                    record_date=parse_compact_date(row.get("record_date")),
                    payable_date=parse_compact_date(row.get("pay_date")),
                    known_date=known_date,
                    status=str(source_payload["status"]),
                    terms=normalized_terms,
                    lineage={
                        "provider": self.provider_code,
                        "dataset": "cn_a_corporate_actions",
                        "source_symbol": row["ts_code"],
                        "period_end": (period_end.isoformat() if period_end is not None else None),
                    },
                )
            )
        return records

    def normalize_trading_status_events(
        self,
        payload: dict[str, object],
    ) -> list[NormalizedTradingStatusEvent]:
        records: list[NormalizedTradingStatusEvent] = []
        seen: set[tuple[str, date, str, str | None]] = set()
        for row in iter_tushare_rows(payload):
            symbol = normalize_cn_a_symbol(str(row["ts_code"]))
            trade_date = parse_compact_date(row.get("trade_date"))
            source_type = str(row.get("suspend_type") or "").strip().upper()
            if trade_date is None:
                raise ValueError("TuShare suspend_d 返回了无效交易日期。")
            if source_type not in {"S", "R"}:
                raise ValueError(
                    f"TuShare suspend_d 返回了未知停复牌类型：{source_type or '<empty>'}。"
                )
            timing_text = str(row.get("suspend_timing") or "").strip() or None
            identity = (symbol, trade_date, source_type, timing_text)
            if identity in seen:
                continue
            seen.add(identity)
            source_payload: dict[str, object] = {
                "provider": self.provider_code,
                "dataset": "cn_a_trading_statuses",
                "transform_version": "cn_a_trading_statuses.tushare-events.v1",
                "ts_code": str(row["ts_code"]),
                "trade_date": trade_date.isoformat(),
                "suspend_type": source_type,
                "suspend_timing": timing_text,
            }
            records.append(
                NormalizedTradingStatusEvent(
                    market="CN_A",
                    symbol=symbol,
                    trade_date=trade_date,
                    event_type="suspend" if source_type == "S" else "resume",
                    suspend_timing=timing_text,
                    source_hash=stable_source_hash(source_payload),
                    lineage={
                        **source_payload,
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
        "G": "pending",
    }.get(str(value).strip().upper(), "unknown")


def normalize_dividend_status(value: object) -> str:
    text = str(value or "").strip()
    if "取消" in text or "终止" in text:
        return "cancelled"
    if "实施" in text:
        return "implemented"
    if "股东大会" in text or "通过" in text:
        return "approved"
    if "预案" in text:
        return "announced"
    return "unknown"


def decimal_text(value: object) -> str | None:
    parsed = optional_decimal_from(value)
    return str(parsed) if parsed is not None else None


def optional_date_text(value: object) -> str | None:
    parsed = parse_compact_date(value)
    return parsed.isoformat() if parsed is not None else None


def stable_source_hash(value: dict[str, object]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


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
