import asyncio
from datetime import date
from decimal import Decimal

import pytest

from app.datahub.providers.fred_fx_provider import (
    MAX_FRED_PAYLOAD_BYTES,
    FredFxProviderError,
    FredH10FxProvider,
)


def build_csv(series_id: str, values: list[tuple[str, str]]) -> bytes:
    rows = ["observation_date," + series_id]
    rows.extend(f"{rate_date},{value}" for rate_date, value in values)
    return ("\n".join(rows) + "\n").encode()


def test_fred_provider_parses_direct_rates_and_derives_hkd_cny() -> None:
    payloads = {
        "DEXCHUS": build_csv(
            "DEXCHUS",
            [
                ("2026-07-01", "6.8000"),
                ("2026-07-02", ""),
                ("2026-07-03", "6.9000"),
            ],
        ),
        "DEXHKUS": build_csv(
            "DEXHKUS",
            [
                ("2026-07-01", "7.8000"),
                ("2026-07-02", "7.8100"),
                ("2026-07-03", "7.8200"),
            ],
        ),
    }

    def fetch_bytes(url: str) -> bytes:
        return payloads["DEXCHUS" if "DEXCHUS" in url else "DEXHKUS"]

    provider = FredH10FxProvider(fetch_bytes=fetch_bytes)
    rates = asyncio.run(
        provider.fetch_fx_rates(
            pairs=["USD/CNY", "USD/HKD", "HKD/CNY"],
            start=date(2026, 7, 1),
            end=date(2026, 7, 3),
        )
    )

    by_identity = {
        (
            f"{rate.base_currency}/{rate.quote_currency}",
            rate.rate_date,
        ): rate
        for rate in rates
    }
    assert len(rates) == 7
    assert by_identity[("USD/CNY", date(2026, 7, 1))].rate == Decimal("6.8000")
    derived = by_identity[("HKD/CNY", date(2026, 7, 1))]
    assert derived.rate == Decimal("6.8000") / Decimal("7.8000")
    assert derived.lineage["transform"] == "DEXCHUS / DEXHKUS"
    assert derived.lineage["series_ids"] == ["DEXCHUS", "DEXHKUS"]
    assert len(derived.source_hash) == 64
    assert ("HKD/CNY", date(2026, 7, 2)) not in by_identity


def test_fred_provider_rejects_unsupported_pair() -> None:
    provider = FredH10FxProvider(fetch_bytes=lambda _: b"")

    with pytest.raises(FredFxProviderError, match="暂不支持"):
        asyncio.run(
            provider.fetch_fx_rates(
                pairs=["EUR/CNY"],
                start=date(2026, 7, 1),
                end=date(2026, 7, 2),
            )
        )


def test_fred_provider_rejects_oversized_payload() -> None:
    provider = FredH10FxProvider(
        fetch_bytes=lambda _: b"x" * (MAX_FRED_PAYLOAD_BYTES + 1)
    )

    with pytest.raises(FredFxProviderError, match="4 MiB"):
        asyncio.run(
            provider.fetch_fx_rates(
                pairs=["USD/CNY"],
                start=date(2026, 7, 1),
                end=date(2026, 7, 2),
            )
        )


def test_fred_provider_rejects_duplicate_observation_dates() -> None:
    provider = FredH10FxProvider(
        fetch_bytes=lambda _: build_csv(
            "DEXCHUS",
            [
                ("2026-07-01", "6.8000"),
                ("2026-07-01", "6.8100"),
            ],
        )
    )

    with pytest.raises(FredFxProviderError, match="重复记录"):
        asyncio.run(
            provider.fetch_fx_rates(
                pairs=["USD/CNY"],
                start=date(2026, 7, 1),
                end=date(2026, 7, 2),
            )
        )
