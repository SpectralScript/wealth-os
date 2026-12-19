"""DDR 原版和周线历史输入装配。"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.domain.strategy_kernel import Row
from app.infrastructure.wealth_quant.series.replay import weekly_replay


@dataclass(frozen=True)
class Auction:
    limit: int
    start: str | None
    end: str | None
    phase: int
    missed: str | None
    execution: str = "E0"
    db: Session | None = None

    def execute(self, code: str, capital: float) -> Row:
        args = (code, capital, self.limit, self.start, self.end, self.phase, self.missed)
        if self.execution == "E0":
            from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history

            return ddr23_history.replay(*args, db=self.db)
        if self.execution not in ("E1", "E2"):
            raise ValueError("未知竞价成交情景")
        from app.infrastructure.wealth_quant.series.ddr import history86 as ddr86_history

        return ddr86_history.replay(*args, self.execution, db=self.db)


@dataclass(frozen=True)
class Weekly:
    simulator: weekly_replay.WeeklyMarket
    start: str
    end: str
    period: str
    phase: int = 0
    cost_multiple: int = 1
    missed: int = -1

    def execute(self, code: str, capital: float) -> Row:
        dates = self.simulator.dates
        left, right = dates.index(self.start), dates.index(self.end) + 1
        job = (code, self.period, left, right, self.phase, self.cost_multiple, self.missed)
        return weekly_replay.replay(self.simulator, job, capital=capital).metrics
