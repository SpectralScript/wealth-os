from datetime import date
from decimal import Decimal

from app.models import DailyBarRecord
from app.strategies.mean_reversion import MeanReversionStrategy
from app.strategies.momentum import SimpleMomentumStrategy


def make_bar(
    trade_date: date,
    *,
    close: str,
    market: str = "CN",
    symbol: str = "600000.SS",
) -> DailyBarRecord:
    close_price = Decimal(close)
    return DailyBarRecord(
        provider_id="provider-1",
        market=market,
        symbol=symbol,
        trade_date=trade_date,
        open=close_price,
        high=close_price,
        low=close_price,
        close=close_price,
        volume=1000,
        amount=close_price * Decimal("1000"),
    )


def test_simple_momentum_generates_buy_when_close_rises_over_threshold() -> None:
    strategy = SimpleMomentumStrategy()
    bars = [
        make_bar(date(2026, 5, 13), close="10.00"),
        make_bar(date(2026, 5, 14), close="10.20"),
        make_bar(date(2026, 5, 15), close="10.50"),
    ]

    signals = strategy.generate(
        bars=bars,
        parameters={"lookback": 3, "threshold": "0.03"},
    )

    assert len(signals) == 1
    signal = signals[0]
    assert signal.market == "CN"
    assert signal.symbol == "600000.SS"
    assert signal.signal_date == date(2026, 5, 15)
    assert signal.signal_type == "strategy_signal"
    assert signal.direction == "buy"
    assert signal.confidence == Decimal("1.0000")
    assert signal.details["change_pct"] == "0.0500"


def test_simple_momentum_generates_sell_when_close_falls_over_threshold() -> None:
    strategy = SimpleMomentumStrategy()
    bars = [
        make_bar(date(2026, 5, 13), close="10.00"),
        make_bar(date(2026, 5, 14), close="9.80"),
        make_bar(date(2026, 5, 15), close="9.50"),
    ]

    signals = strategy.generate(
        bars=bars,
        parameters={"lookback": 3, "threshold": "0.03"},
    )

    assert len(signals) == 1
    signal = signals[0]
    assert signal.direction == "sell"
    assert signal.confidence == Decimal("1.0000")
    assert signal.details["change_pct"] == "-0.0500"


def test_mean_reversion_generates_buy_when_close_is_below_average_threshold() -> None:
    strategy = MeanReversionStrategy()
    bars = [
        make_bar(date(2026, 5, 13), close="10.00"),
        make_bar(date(2026, 5, 14), close="10.20"),
        make_bar(date(2026, 5, 15), close="9.50"),
    ]

    signals = strategy.generate(
        bars=bars,
        parameters={"lookback": 3, "threshold": "0.03"},
    )

    assert len(signals) == 1
    signal = signals[0]
    assert signal.direction == "buy"
    assert signal.confidence == Decimal("1.0000")
    assert signal.details["distance_from_average"] == "-0.0404"


def test_strategies_skip_signal_when_sample_is_shorter_than_lookback() -> None:
    bars = [
        make_bar(date(2026, 5, 14), close="10.20"),
        make_bar(date(2026, 5, 15), close="10.50"),
    ]
    parameters = {"lookback": 3, "threshold": "0.03"}

    assert SimpleMomentumStrategy().generate(bars=bars, parameters=parameters) == []
    assert MeanReversionStrategy().generate(bars=bars, parameters=parameters) == []
