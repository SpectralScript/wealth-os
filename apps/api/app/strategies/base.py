from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class SignalCandidate:
    market: str
    symbol: str
    signal_date: date
    signal_type: str
    direction: str
    confidence: Decimal
    reason: str
    details: dict[str, object]


class StrategyBar(Protocol):
    @property
    def market(self) -> str: ...

    @property
    def symbol(self) -> str: ...

    @property
    def trade_date(self) -> date: ...

    @property
    def close(self) -> Decimal: ...


class StrategyEngine(Protocol):
    code: str

    def generate(
        self,
        *,
        bars: Sequence[StrategyBar],
        parameters: dict[str, object],
    ) -> list[SignalCandidate]: ...


def parse_lookback(parameters: dict[str, object]) -> int:
    value = parameters.get("lookback", 3)
    if isinstance(value, bool):
        return 3
    if isinstance(value, int | float | str | Decimal):
        try:
            return max(int(value), 1)
        except ValueError:
            return 3
    return 3


def parse_threshold(parameters: dict[str, object]) -> Decimal:
    value = parameters.get("threshold", "0.03")
    threshold = Decimal(str(value))
    if threshold <= 0:
        return Decimal("0.03")
    return threshold


def confidence_from_distance(distance: Decimal, threshold: Decimal) -> Decimal:
    confidence = min(abs(distance) / threshold, Decimal("1"))
    return confidence.quantize(Decimal("0.0001"))


def ratio_to_text(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.0001")))
