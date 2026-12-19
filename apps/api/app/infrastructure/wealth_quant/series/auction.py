"""盘前读取受管行情，按来源核对停牌、风险警示与权益事件。"""

from dataclasses import dataclass
from datetime import date

from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.series.dividend import warning as dividend_warning
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp


@dataclass(frozen=True, slots=True)
class StockChecks:
    limits: dict[str, Row]
    stopped: set[str]
    warned: set[str]
    pending: set[str]
    ex_rights: set[str]


def read_stocks(
    feed: CloseFeed,
    day: date,
    stocks: set[str],
    proposed: list[Row],
    positions: list[Row],
    log: Row,
    *,
    ddr: bool,
) -> StockChecks:
    limits = {}
    stopped: set[str] = set()
    warned: set[str] = set()
    pending: set[str] = set()
    ex_rights: set[str] = set()
    if stocks:
        rows = feed.rows("stk_limit", trade_date=stamp(day))
        limits = {r["ts_code"]: r for r in rows}
        if len(rows) != len(limits) or len(rows) < 3500:
            raise FeedError("盘前价格边界缺失或重复，请更新受管行情")
        stopped = feed.suspended(day)
        if ddr:
            warned = {r["ts_code"] for r in feed.rows("stock_st", trade_date=stamp(day))}
        else:
            buys = {s["symbol"] for s in proposed if s["side"] == "买入"} & stocks
            warned, pending = dividend_warning.check_buys(feed, day, buys, log)
        held = {p["symbol"] for p in positions}
        if not ddr and stocks & held:
            for ev in feed.dividend_events(day):
                symbol = ev["ts_code"]
                if symbol not in stocks & held or ev["div_proc"] != "实施":
                    continue
                if (
                    not ev["imp_ann_date"]
                    or ev["imp_ann_date"] >= stamp(day)
                    or ev["ex_date"] != stamp(day)
                ):
                    raise FeedError("除权除息公告时点异常，请核对受管权益数据")
                ex_rights.add(symbol)
    return StockChecks(limits, stopped, warned, pending, ex_rights)
