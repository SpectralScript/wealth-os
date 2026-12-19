"""共振历史数据与平台时间装配。"""

from collections.abc import Callable
from dataclasses import dataclass

from app.core.time import now_china
from app.domain.resonance import close_day, source_code, targets
from app.domain.strategy_kernel import Row
from app.infrastructure.wealth_quant.series.resonance.history import LAST, VERSION


def _replay(
    data: Row,
    code: str,
    capital: float,
    left: int,
    right: int,
    frozen: bool,
    finish: Callable[..., None],
) -> Row:
    from app.infrastructure.wealth_quant.series.replay import resonance_replay

    stamp = now_china().isoformat()
    if "next_day" not in data:
        data = dict(data, next_day="2026-12-14")
    state = resonance_replay.replay(
        data,
        code,
        capital,
        left,
        right,
        frozen,
        source=source_code(code),
        version=VERSION,
        history_end=LAST,
        targets=targets,
        finish_day=finish,
    )
    for day in state["days"]:
        day["recorded"] = stamp
    return state


@dataclass(frozen=True)
class Resonance:
    data: Row
    left: int
    right: int
    frozen: bool = False
    finish: Callable[..., None] = close_day

    def execute(self, code: str, capital: float) -> Row:
        return _replay(self.data, code, capital, self.left, self.right, self.frozen, self.finish)
