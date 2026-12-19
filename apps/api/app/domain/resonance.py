"""共振策略登记与候选权重校验。"""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType

from app.domain.strategy_kernel import FeedError, Row
from app.domain.strategy_kernel import resonance as kernel

SERIES_NAME = kernel.SERIES_NAME
Selection = kernel.Selection
SELECTIONS = kernel.SELECTIONS
BENCHMARKS = kernel.BENCHMARKS
allocate = kernel.allocate
fees = kernel.fees
buy_plan = kernel.buy_plan
fund_orders = kernel.fund_orders
match = kernel.match
close_day = kernel.close_day


@dataclass(frozen=True)
class CandidateStrategy:
    """复用已核验的候选和成交模型。策略核心只返回当天入选证券的目标权重。"""

    code: str
    name: str
    source: str
    decide: Callable[[str, list[Row]], dict[str, float]]

    def targets(self, day: str, rows: list[Row]) -> list[Row]:
        weights = self.decide(day, deepcopy(rows))
        candidates = {row["symbol"]: row for row in rows}
        if (
            not isinstance(weights, dict)
            or len(candidates) != len(rows)
            or weights.keys() - candidates.keys()
        ):
            raise FeedError(f"{self.code} 含重复或候选外证券")
        result = []
        for symbol, weight in weights.items():
            row = candidates[symbol]
            if (
                isinstance(weight, bool)
                or not isinstance(weight, (float, int))
                or not isfinite(weight)
                or not 0 <= weight <= row["weight"]
            ):
                raise FeedError(f"{self.code} {symbol} 权重无效或超过已核验额度")
            if weight:
                result.append(dict(row, weight=weight))
        return result


def register_candidates(*entries: CandidateStrategy) -> MappingProxyType[str, CandidateStrategy]:
    result: dict[str, CandidateStrategy] = {}
    for entry in entries:
        if (
            not entry.code.strip()
            or not entry.name.strip()
            or entry.code in result
            or entry.code in SELECTIONS
            or entry.source not in SELECTIONS
            or not callable(entry.decide)
        ):
            raise ValueError(f"共振策略注册无效：{entry.code}")
        result[entry.code] = entry
    return MappingProxyType(result)


CANDIDATES = register_candidates()


def source_code(code: str) -> str:
    return CANDIDATES[code].source if code in CANDIDATES else code


def uses_margin(code: str) -> bool:
    profile = SELECTIONS.get(source_code(code))
    return bool(profile and profile.financing)


def targets(code: str, day: str, rows: list[Row]) -> list[Row]:
    return CANDIDATES[code].targets(day, rows) if rows and code in CANDIDATES else rows
