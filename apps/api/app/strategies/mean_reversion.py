from collections.abc import Sequence
from decimal import Decimal

from app.strategies.base import (
    SignalCandidate,
    StrategyBar,
    confidence_from_distance,
    parse_lookback,
    parse_threshold,
    ratio_to_text,
)


class MeanReversionStrategy:
    code = "mean_reversion"

    def generate(
        self,
        *,
        bars: Sequence[StrategyBar],
        parameters: dict[str, object],
    ) -> list[SignalCandidate]:
        lookback = parse_lookback(parameters)
        threshold = parse_threshold(parameters)
        ordered_bars = sorted(bars, key=lambda bar: bar.trade_date)
        if len(ordered_bars) < lookback:
            return []

        window = ordered_bars[-lookback:]
        latest_bar = window[-1]
        average_close = sum((bar.close for bar in window), Decimal("0")) / Decimal(lookback)
        if average_close == 0:
            return []

        distance = (latest_bar.close / average_close) - Decimal("1")
        if distance <= -threshold:
            direction = "buy"
            reason = f"最新收盘价低于 {lookback} 日均值超过 {ratio_to_text(threshold)}。"
        elif distance >= threshold:
            direction = "sell"
            reason = f"最新收盘价高于 {lookback} 日均值超过 {ratio_to_text(threshold)}。"
        else:
            return []

        return [
            SignalCandidate(
                market=latest_bar.market,
                symbol=latest_bar.symbol,
                signal_date=latest_bar.trade_date,
                signal_type="strategy_signal",
                direction=direction,
                confidence=confidence_from_distance(distance, threshold),
                reason=reason,
                details={
                    "lookback": lookback,
                    "threshold": ratio_to_text(threshold),
                    "average_close": str(average_close.quantize(Decimal("0.0001"))),
                    "latest_close": str(latest_bar.close),
                    "distance_from_average": ratio_to_text(distance),
                },
            )
        ]
