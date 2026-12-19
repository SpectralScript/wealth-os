"""实盘日结接收的已确认账本事实。"""

from dataclasses import dataclass
from datetime import date

from app.domain.strategy_kernel import Row
from app.infrastructure.wealth_quant.series.market import CloseFeed


@dataclass(frozen=True)
class ProductionDay:
    strategy: str
    feed: CloseFeed
    session: date
    due: str
    as_of: str
    facts: Row

    @classmethod
    def from_book(
        cls, strategy: str, feed: CloseFeed, d: date, due: str, book: Row
    ) -> "ProductionDay":
        # 成交归属、股债分账和收益风控只依赖这些事实，不把导入批次或录入状态传给策略。
        facts = {
            "trades_by_day": book.get("trades_by_day", {}),
            "net_flow": book.get("net_flow", 0),
            "bond_posted": book.get("bond_posted", 0),
        }
        return cls(strategy, feed, d, due, book.get("as_of") or "", facts)
