"""深跌反弹与趋势日结。以确认持仓和行情生成计划。"""

from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.services.strategy_runtime.context import ProductionDay


def _original(state: Row, context: ProductionDay) -> None:
    held = {p["symbol"] for p in state["positions"]}
    frame = ddr_original.market(context.feed, context.session, held, strategy=context.strategy)
    _auction(state, context, frame, restore=True)


def _weekly(state: Row, context: ProductionDay) -> None:
    held = {p["symbol"] for p in state["positions"]}
    frame = ddr_live.market(context.feed, context.session, held)
    _auction(state, context, frame, restore=False)


def _auction(state: Row, context: ProductionDay, target: Row, *, restore: bool) -> None:
    strategy, feed, d = context.strategy, context.feed, context.session
    day, due, actual = str(d), context.due, context.facts
    if target["day"] != day or due <= day:
        raise FeedError("DDR 信号日期与交易日历不符")
    first = state.setdefault("first_day", day)
    since = sum(first <= str(v) < day for v in feed.days)
    if restore:
        ddr_original.restore_entries(feed, state, target, actual)
    try:
        ddr_original.plan(state, strategy, target, due, actual, since)
    except ValueError as ex:
        raise FeedError(str(ex)) from ex
