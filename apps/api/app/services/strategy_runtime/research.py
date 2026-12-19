"""统一校验研究任务的编号、输入类型和资金。系列适配器分别装配历史输入。"""

from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from datetime import date
from math import isfinite
from types import MappingProxyType
from typing import Protocol

from sqlalchemy.orm import Session

from app.domain import ddr_core
from app.domain.resonance import CANDIDATES
from app.domain.resonance import (
    close_day as close_day,
)
from app.domain.strategy_core import Family, account_family, bind_families, codes_for
from app.domain.strategy_kernel import FeedError, Row, dividend_fees
from app.infrastructure.wealth_quant.series.replay import weekly_replay
from app.infrastructure.wealth_quant.series.resonance.history import FIRST, LAST, VERSION
from app.services.strategy_runtime.ddr.research import Auction, Weekly
from app.services.strategy_runtime.dividend.research import Dividend
from app.services.strategy_runtime.resonance.research import Resonance


def window(data: Row, start: str, end: str) -> tuple[int, int]:
    days = data["dates"]
    left, right = bisect_left(days, start), bisect_right(days, end)
    if not FIRST <= start <= end <= days[-1] or right <= left:
        raise FeedError(f"请选择 {FIRST} 至 {days[-1]} 之间至少一个交易日")
    return left, right


def replay(
    data: Row, code: str, capital: float, left: int, right: int, *, frozen: bool = False
) -> Row:
    return run(code, capital, Resonance(data, left, right, frozen, close_day))


def overview(data: Row, start: str, end: str, capital: float, selected: str) -> Row:
    left, right = window(data, start, end)
    days = data["dates"][left:right]
    result: Row = dict(
        start=days[0],
        end=days[-1],
        version=data.get("frames", {}).get(days[-1], {}).get("digest", VERSION),
        coverage=dict(start=FIRST, end=data["dates"][-1], frozen_end=LAST),
        runs=[],
        benchmark=[
            [d, data["index"][left + i + 1] / data["index"][left]] for i, d in enumerate(days)
        ],
    )
    for code in codes_for(Family.RESONANCE):
        state = replay(data, code, capital, left, right)
        result["runs"].append(
            dict(
                id=code,
                strategy=code,
                capital=capital,
                series=[[d["day"], d["equity"], True] for d in state["days"]],
            )
        )
        if code == selected:
            ledger = [] if code in CANDIDATES else data["ledger"][code]
            base = ledger[left - 1] if 0 < left <= len(ledger) else 100000
            result["original"] = [
                [d, ledger[left + i] / base] for i, d in enumerate(days) if left + i < len(ledger)
            ]
            result["run"] = dict(
                **state,
                id=code,
                mode="history",
                strategy=code,
                active=False,
                created=days[0],
                checked=state["days"][-1]["recorded"],
            )
    return result


def dividend(
    code: str,
    phase: int,
    capital: float,
    start: date | None,
    end: date | None,
    compact: bool = False,
    financing_pct: int = 0,
    db: Session | None = None,
    fee_account: dividend_fees.FeeAccount = "credit",
) -> Row:
    return run(code, capital, Dividend(phase, start, end, compact, financing_pct, db, fee_account))


def auction(
    code: str,
    capital: float,
    limit: int,
    start: str | None,
    end: str | None,
    phase: int,
    missed: str | None,
    execution: str = "E0",
    *,
    db: Session | None = None,
) -> Row:
    return run(code, capital, Auction(limit, start, end, phase, missed, execution, db))


def weekly(
    simulator: weekly_replay.WeeklyMarket,
    code: str,
    start: str,
    end: str,
    *,
    period: str,
    capital: float = 500000,
    phase: int = 0,
    cost_multiple: int = 1,
    missed: int = -1,
) -> Row:
    return run(code, capital, Weekly(simulator, start, end, period, phase, cost_multiple, missed))


class Inputs(Protocol):
    """每个系列自行定义输入，运行层仅依赖统一的计算签名。"""

    def execute(self, code: str, capital: float) -> Row: ...


ADAPTERS: Mapping[Family, type[Inputs]] = bind_families(
    {
        Family.RESONANCE: Resonance,
        Family.DIVIDEND: Dividend,
        Family.ORIGINAL: Auction,
        Family.WEEKLY: Weekly,
    }
)


AUCTION_CODES = MappingProxyType(
    {name: code for code in ddr_core.ORIGINAL for name in (code, code.removesuffix("-R1"))}
)


def run(code: str, capital: float, inputs: Inputs) -> Row:
    """统一研究入口。仅原版竞价历史接口兼容省略 -R1 的编号。"""
    canonical = AUCTION_CODES.get(code, code) if isinstance(inputs, Auction) else code
    family = account_family(canonical)
    if type(inputs) is not ADAPTERS[family]:
        raise ValueError(f"{code} 与研究输入类型不匹配")
    if not isfinite(capital) or capital <= 0:
        raise ValueError("回放本金必须为正且有限")
    return inputs.execute(code, capital)
