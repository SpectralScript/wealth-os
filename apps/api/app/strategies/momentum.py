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


class SimpleMomentumStrategy:
    code = "simple_momentum"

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
        first_bar = window[0]
        latest_bar = window[-1]
        if first_bar.close == 0:
            return []

        change_pct = (latest_bar.close / first_bar.close) - Decimal("1")
        if change_pct >= threshold:
            direction = "buy"
            reason = f"最近 {lookback} 个交易日收盘价涨幅超过 {ratio_to_text(threshold)}。"
        elif change_pct <= -threshold:
            direction = "sell"
            reason = f"最近 {lookback} 个交易日收盘价跌幅超过 {ratio_to_text(threshold)}。"
        else:
            return []

        return [
            SignalCandidate(
                market=latest_bar.market,
                symbol=latest_bar.symbol,
                signal_date=latest_bar.trade_date,
                signal_type="strategy_signal",
                direction=direction,
                confidence=confidence_from_distance(change_pct, threshold),
                reason=reason,
                details={
                    "lookback": lookback,
                    "threshold": ratio_to_text(threshold),
                    "change_pct": ratio_to_text(change_pct),
                    "first_close": str(first_bar.close),
                    "latest_close": str(latest_bar.close),
                },
            )
        ]
