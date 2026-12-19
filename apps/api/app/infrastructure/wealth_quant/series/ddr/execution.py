"""五路观察账户只查询昨日已持有和已申报的证券，按除权日核实昨日登记权益。"""

from datetime import date

import numpy as np

from app.domain.strategy_kernel import FeedError, ddr
from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp


def inputs(feed: CloseFeed, t: date, due: date, books: ddr.Row) -> ddr.Row:
    held = {s for b in books.values() for s in b["lots"]}
    required = held | {o["symbol"] for b in books.values() for o in b["pending"]}
    x: ddr.Row = dict(bars={}, events=[])
    if not required:
        return x
    market = feed.bars(t, required)
    values = ddr_live.daily(feed, t)
    for s in required:
        if s not in market:
            x["bars"][s] = [None, None, None, None, None, False, False, False, True]
            continue
        r = market[s]
        if s not in values or not r["upper"] or not r["lower"]:
            raise FeedError(f"{s} 开盘交易条件不完整")
        x["bars"][s] = [
            r["open"],
            r["close"],
            values[s][1],
            r["upper"],
            r["lower"],
            True,
            True,
            True,
            not r["open"],
        ]
    if held:
        previous = feed.days[feed.days.index(t) - 1]
        events = []
        seen = set()
        for e in feed.dividend_events(t):
            s = e["ts_code"]
            if s not in held or e["div_proc"] != "实施":
                continue
            if (
                s in seen
                or e["ex_date"] != stamp(t)
                or e["record_date"] != stamp(previous)
                or not e["imp_ann_date"]
                or e["imp_ann_date"] > e["record_date"]
            ):
                raise FeedError(f"{s} 除权或登记日期需要复核")
            seen.add(s)
            events.append(
                dict(
                    symbol=s,
                    ex_date=str(t),
                    payment_date=str(date.fromisoformat(e["pay_date"])) if e["pay_date"] else None,
                    listing_date=str(date.fromisoformat(e["div_listdate"]))
                    if e["div_listdate"]
                    else None,
                    cash_per_share=float(e["cash_div_tax"] or 0),
                    shares_per_share=float(e["stk_div"] or 0),
                )
            )
        x.update(ex_events=events, record_day=str(previous))
    if t.month != due.month:
        w = ddr_live.window(feed, t)
        dates = feed.days[: feed.days.index(t) + 1]
        ends = [i - len(dates) for i, d in enumerate(dates) if d.month != feed.days[i + 1].month][
            -6:
        ]
        if len(ends) != 6:
            raise FeedError("持仓月线预热不足")
        x["ma6"] = {}
        for s in required:
            a = w["price"][w["index"][s], ends]
            if np.isfinite(a).all():
                x["ma6"][s] = float(a.mean())
    return x
