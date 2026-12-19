"""实盘按本人确认账本决策。影子只作为内部计算量，不写入账户或成交。"""

from datetime import date

from app.domain.dividend_manual import BOND
from app.domain.strategy_kernel import Row
from app.domain.strategy_kernel import dividend_g4_core as kernel
from app.infrastructure.wealth_quant.series import statements
from app.infrastructure.wealth_quant.series.market import CloseFeed

accrue = kernel.accrue
decision = kernel.decision
settle = kernel.settle
trade_basis = kernel.trade_basis


def distributions(feed: CloseFeed, d: date, book: Row) -> list[Row]:
    if not book["days"]:
        return []
    stocks = feed.dividend_events(d)
    funds = (
        statements.read(feed, "fund_div", ts_code=BOND)
        if any(BOND in row for row in book["records"].values())
        else []
    )
    return kernel.distributions(d, book, stocks, funds)


def shadow(
    feed: CloseFeed,
    d: date,
    code: str,
    target: Row,
    previous: Row | None,
    bars: Row,
    sessions: list[str],
    due: str,
    financing_pct: int = 0,
    fee_account: str = "credit",
) -> Row:
    return kernel.shadow(
        lambda book: distributions(feed, d, book),
        d,
        code,
        target,
        previous,
        bars,
        sessions,
        due,
        financing_pct,
        fee_account,
    )
