"""按执行契约登记方案。候选来源相同的版本不增加独立证据数。"""

from dataclasses import asdict, dataclass
from typing import Protocol

from app.domain.resonance import BENCHMARKS, SELECTIONS
from app.domain.strategy_kernel import IDENTITIES, Row
from app.services.strategy_runtime.research import replay


@dataclass(frozen=True)
class Definition:
    code: str
    title: str
    family: str
    source: str
    selection: str
    allocation: str
    financing: bool
    execution: str
    cadence: str = "收盘后"

    def describe(self) -> Row:
        return asdict(self)


class StrategyAdapter(Protocol):
    def candidates(self, code: str, data: Row, day: str) -> list[Row]: ...
    def simulate(self, code: str, data: Row, capital: float, left: int, right: int) -> Row: ...


class ResonanceAdapter:
    def candidates(self, code: str, data: Row, day: str) -> list[Row]:
        return list(data["signals"][code].get(day, []))

    def simulate(self, code: str, data: Row, capital: float, left: int, right: int) -> Row:
        return replay(data, code, capital, left, right)


ADAPTERS: dict[str, StrategyAdapter] = {"resonance-20261212.1": ResonanceAdapter()}
METHODS = {
    c: Definition(
        c,
        IDENTITIES[c].internal_name,
        IDENTITIES[c].internal_series_name,
        "resonance",
        "行业协同"
        if SELECTIONS[c].aggressive
        else "跨行业补位"
        if SELECTIONS[c].diversify
        else "防御筛选",
        v[0],
        SELECTIONS[c].financing,
        "resonance-20261212.1",
    )
    for c, v in BENCHMARKS.items()
}


def adapter(code: str) -> StrategyAdapter:
    return ADAPTERS[METHODS[code].execution]
