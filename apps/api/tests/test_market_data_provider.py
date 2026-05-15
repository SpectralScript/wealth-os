import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path


def test_csv_daily_bar_provider_filters_symbols_and_dates() -> None:
    from app.providers.market_data import CsvDailyBarProvider

    provider = CsvDailyBarProvider(
        Path(__file__).resolve().parent / "fixtures" / "daily_bars_csv" / "daily_bars.csv"
    )

    bars = asyncio.run(
        provider.get_daily_bars(
            symbols=["600000.SS"],
            start=date(2026, 5, 15),
            end=date(2026, 5, 15),
        )
    )

    assert len(bars) == 1
    assert bars[0].market == "CN"
    assert bars[0].symbol == "600000.SS"
    assert bars[0].trade_date == date(2026, 5, 15)
    assert bars[0].open == Decimal("10.50")
    assert bars[0].high == Decimal("10.80")
    assert bars[0].low == Decimal("10.20")
    assert bars[0].close == Decimal("10.30")
    assert bars[0].volume == 980000
    assert bars[0].amount == Decimal("10100000.00")


def test_csv_daily_bar_provider_lists_symbols_by_market() -> None:
    from app.providers.market_data import CsvDailyBarProvider

    provider = CsvDailyBarProvider(
        Path(__file__).resolve().parent / "fixtures" / "daily_bars_csv" / "daily_bars.csv"
    )

    cn_symbols = asyncio.run(provider.get_symbols("CN"))
    hk_symbols = asyncio.run(provider.get_symbols("HK"))

    assert cn_symbols == ["600000.SS"]
    assert hk_symbols == ["00700.HK"]
