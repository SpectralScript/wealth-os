import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "datahub" / "akshare"


def test_akshare_provider_normalizes_supplemental_daily_bars() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    payload = json.loads((FIXTURE_ROOT / "daily.json").read_text(encoding="utf-8"))
    provider = AKShareProvider()

    bars = provider.normalize_daily_bars(
        payload,
        exchange_by_symbol={"600000": "SH", "000001": "SZ"},
    )

    assert provider.provider_code == "akshare"
    assert provider.provider_type == "supplemental"
    assert bars[0].market == "CN_A"
    assert bars[0].symbol == "600000.SH"
    assert bars[0].trade_date == date(2026, 5, 14)
    assert bars[0].open == Decimal("10.01")
    assert bars[0].close == Decimal("10.49")
    assert bars[0].volume == 1_195_000
    assert bars[0].lineage["provider"] == "akshare"
    assert bars[0].lineage["fallback_allowed"] is False


def test_akshare_provider_marks_health_as_supplemental() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    health = asyncio.run(AKShareProvider().health_check())

    assert health.provider_code == "akshare"
    assert health.status == "OK"
    assert health.details["provider_type"] == "supplemental"
    assert health.details["overwrite_policy"] == "requires_explicit_fallback"


def test_akshare_provider_fetches_daily_bars_through_injected_client() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    payload = json.loads((FIXTURE_ROOT / "daily.json").read_text(encoding="utf-8"))
    captured_calls: list[dict[str, str]] = []

    class FakeAKShareClient:
        def stock_zh_a_hist(
            self,
            *,
            symbol: str,
            period: str,
            start_date: str,
            end_date: str,
            adjust: str,
        ) -> list[dict[str, object]]:
            captured_calls.append(
                {
                    "symbol": symbol,
                    "period": period,
                    "start_date": start_date,
                    "end_date": end_date,
                    "adjust": adjust,
                }
            )
            return payload

    provider = AKShareProvider(client=FakeAKShareClient())

    bars = asyncio.run(
        provider.fetch_daily_bars(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 15),
            exchange_by_symbol={"600000": "SH"},
        )
    )

    assert captured_calls == [
        {
            "symbol": "600000",
            "period": "daily",
            "start_date": "20260514",
            "end_date": "20260515",
            "adjust": "",
        }
    ]
    assert bars[0].symbol == "600000.SH"
    assert bars[0].lineage["client"] == "akshare"
