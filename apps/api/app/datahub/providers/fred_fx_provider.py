from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from app.datahub.providers.common import NormalizedFxRate

FRED_GRAPH_HOST = "fred.stlouisfed.org"
FRED_GRAPH_PATH = "/graph/fredgraph.csv"
FRED_H10_PROVIDER_CODE = "fred_h10"
FRED_H10_TRANSFORM_VERSION = "fred_h10_fx.v1"
MAX_FRED_PAYLOAD_BYTES = 4 * 1024 * 1024
SUPPORTED_FX_PAIRS = ("USD/CNY", "USD/HKD", "HKD/CNY")
SERIES_BY_PAIR = {
    "USD/CNY": "DEXCHUS",
    "USD/HKD": "DEXHKUS",
}


class FredFxProviderError(ValueError):
    pass


class FredH10FxProvider:
    def __init__(
        self,
        *,
        fetch_bytes: Callable[[str], bytes] | None = None,
    ) -> None:
        self._fetch_bytes = fetch_bytes or _fetch_fred_bytes

    async def fetch_fx_rates(
        self,
        *,
        pairs: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedFxRate]:
        if start > end:
            raise FredFxProviderError("FX 同步开始日期不能晚于结束日期。")
        normalized_pairs = _normalize_pairs(pairs)
        required_series: set[str] = set()
        if "USD/CNY" in normalized_pairs or "HKD/CNY" in normalized_pairs:
            required_series.add("DEXCHUS")
        if "USD/HKD" in normalized_pairs or "HKD/CNY" in normalized_pairs:
            required_series.add("DEXHKUS")

        series_values: dict[str, dict[date, Decimal]] = {}
        source_urls: dict[str, str] = {}
        for series_id in sorted(required_series):
            url = _build_fred_csv_url(series_id=series_id, start=start, end=end)
            source_urls[series_id] = url
            payload = await asyncio.to_thread(self._fetch_bytes, url)
            series_values[series_id] = _parse_fred_csv(
                payload,
                series_id=series_id,
                start=start,
                end=end,
            )

        records: list[NormalizedFxRate] = []
        for pair in normalized_pairs:
            if pair in SERIES_BY_PAIR:
                series_id = SERIES_BY_PAIR[pair]
                base_currency, quote_currency = pair.split("/", maxsplit=1)
                for rate_date, rate in series_values[series_id].items():
                    records.append(
                        _build_direct_rate(
                            base_currency=base_currency,
                            quote_currency=quote_currency,
                            rate_date=rate_date,
                            rate=rate,
                            series_id=series_id,
                            source_url=source_urls[series_id],
                        )
                    )
                continue

            cny_values = series_values["DEXCHUS"]
            hkd_values = series_values["DEXHKUS"]
            for rate_date in sorted(cny_values.keys() & hkd_values.keys()):
                cny_per_usd = cny_values[rate_date]
                hkd_per_usd = hkd_values[rate_date]
                rate = cny_per_usd / hkd_per_usd
                records.append(
                    _build_derived_hkd_cny_rate(
                        rate_date=rate_date,
                        rate=rate,
                        cny_per_usd=cny_per_usd,
                        hkd_per_usd=hkd_per_usd,
                        source_urls=source_urls,
                    )
                )
        return sorted(
            records,
            key=lambda record: (
                record.base_currency,
                record.quote_currency,
                record.rate_date,
            ),
        )


def _normalize_pairs(pairs: list[str]) -> list[str]:
    normalized = list(dict.fromkeys(pair.strip().upper() for pair in pairs))
    if not normalized:
        raise FredFxProviderError("至少选择一个 FX 币种对。")
    unsupported = [pair for pair in normalized if pair not in SUPPORTED_FX_PAIRS]
    if unsupported:
        raise FredFxProviderError(f"FRED H.10 暂不支持币种对：{', '.join(unsupported)}。")
    return normalized


def _build_fred_csv_url(*, series_id: str, start: date, end: date) -> str:
    query = urlencode(
        {
            "id": series_id,
            "cosd": start.isoformat(),
            "coed": end.isoformat(),
        }
    )
    return f"https://{FRED_GRAPH_HOST}{FRED_GRAPH_PATH}?{query}"


def _fetch_fred_bytes(url: str) -> bytes:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != FRED_GRAPH_HOST
        or parsed.path != FRED_GRAPH_PATH
    ):
        raise FredFxProviderError("FRED 请求地址不在允许的官方数据域名内。")
    request = Request(
        url,
        headers={
            "Accept": "text/csv",
            "User-Agent": "WealthQuant/1.0 (+https://fred.stlouisfed.org/)",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:  # noqa: S310
            final_url = urlsplit(response.geturl())
            if (
                final_url.scheme != "https"
                or final_url.hostname != FRED_GRAPH_HOST
                or final_url.path != FRED_GRAPH_PATH
            ):
                raise FredFxProviderError("FRED 响应重定向到了未获准的数据域名。")
            payload = bytes(response.read(MAX_FRED_PAYLOAD_BYTES + 1))
    except OSError as exc:
        raise FredFxProviderError(f"FRED H.10 数据请求失败：{exc}") from exc
    if len(payload) > MAX_FRED_PAYLOAD_BYTES:
        raise FredFxProviderError("FRED H.10 响应超过 4 MiB 安全上限。")
    return payload


def _parse_fred_csv(
    payload: bytes,
    *,
    series_id: str,
    start: date,
    end: date,
) -> dict[date, Decimal]:
    if len(payload) > MAX_FRED_PAYLOAD_BYTES:
        raise FredFxProviderError("FRED H.10 响应超过 4 MiB 安全上限。")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FredFxProviderError("FRED H.10 响应不是有效 UTF-8 CSV。") from exc
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or not {
        "observation_date",
        series_id,
    }.issubset(reader.fieldnames):
        raise FredFxProviderError(f"FRED H.10 响应缺少 observation_date 或 {series_id} 列。")

    values: dict[date, Decimal] = {}
    for row_number, row in enumerate(reader, start=2):
        date_text = (row.get("observation_date") or "").strip()
        value_text = (row.get(series_id) or "").strip()
        if not value_text or value_text == ".":
            continue
        try:
            rate_date = date.fromisoformat(date_text)
            rate = Decimal(value_text)
        except (ValueError, InvalidOperation) as exc:
            raise FredFxProviderError(f"FRED H.10 第 {row_number} 行包含无效日期或汇率。") from exc
        if not start <= rate_date <= end:
            raise FredFxProviderError("FRED H.10 响应包含请求日期范围外的数据。")
        if rate <= 0 or not rate.is_finite():
            raise FredFxProviderError("FRED H.10 汇率必须为有限正数。")
        if rate_date in values:
            raise FredFxProviderError(
                f"FRED H.10 {series_id} 在 {rate_date.isoformat()} 存在重复记录。"
            )
        values[rate_date] = rate
    if not values:
        raise FredFxProviderError(f"FRED H.10 {series_id} 在所选日期范围内没有可用数据。")
    return values


def _build_direct_rate(
    *,
    base_currency: str,
    quote_currency: str,
    rate_date: date,
    rate: Decimal,
    series_id: str,
    source_url: str,
) -> NormalizedFxRate:
    source_values = {series_id: _canonical_decimal(rate)}
    return NormalizedFxRate(
        base_currency=base_currency,
        quote_currency=quote_currency,
        rate_date=rate_date,
        rate=rate,
        source_reference=(f"Federal Reserve H.10 / FRED {series_id}，{rate_date.isoformat()}"),
        source_hash=_source_hash(
            base_currency=base_currency,
            quote_currency=quote_currency,
            rate_date=rate_date,
            source_values=source_values,
        ),
        lineage={
            "source": "Federal Reserve Board H.10 via FRED",
            "series_ids": [series_id],
            "source_urls": [source_url],
            "source_values": source_values,
            "transform": "direct",
        },
    )


def _build_derived_hkd_cny_rate(
    *,
    rate_date: date,
    rate: Decimal,
    cny_per_usd: Decimal,
    hkd_per_usd: Decimal,
    source_urls: dict[str, str],
) -> NormalizedFxRate:
    source_values = {
        "DEXCHUS": _canonical_decimal(cny_per_usd),
        "DEXHKUS": _canonical_decimal(hkd_per_usd),
    }
    return NormalizedFxRate(
        base_currency="HKD",
        quote_currency="CNY",
        rate_date=rate_date,
        rate=rate,
        source_reference=(
            f"由 Federal Reserve H.10 / FRED DEXCHUS ÷ DEXHKUS 派生，{rate_date.isoformat()}"
        ),
        source_hash=_source_hash(
            base_currency="HKD",
            quote_currency="CNY",
            rate_date=rate_date,
            source_values=source_values,
        ),
        lineage={
            "source": "Federal Reserve Board H.10 via FRED",
            "series_ids": ["DEXCHUS", "DEXHKUS"],
            "source_urls": [
                source_urls["DEXCHUS"],
                source_urls["DEXHKUS"],
            ],
            "source_values": source_values,
            "transform": "DEXCHUS / DEXHKUS",
        },
    )


def _source_hash(
    *,
    base_currency: str,
    quote_currency: str,
    rate_date: date,
    source_values: dict[str, str],
) -> str:
    payload = {
        "provider_code": FRED_H10_PROVIDER_CODE,
        "base_currency": base_currency,
        "quote_currency": quote_currency,
        "rate_date": rate_date.isoformat(),
        "source_values": source_values,
        "transform_version": FRED_H10_TRANSFORM_VERSION,
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def _canonical_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")
