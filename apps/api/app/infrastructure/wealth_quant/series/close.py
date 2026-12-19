"""使用受管市场入口生成按交易日冻结的历史回放输入。"""

import json
from bisect import bisect_left
from collections.abc import Callable
from datetime import date
from hashlib import sha256

import numpy as np

from app.core.time import now_china
from app.domain.dividend_manual import BOND
from app.domain.strategy_kernel import FeedError, Row, ddr
from app.infrastructure.managed_data import require_registered_endpoint
from app.infrastructure.wealth_quant.market_monitor import read_market_listings
from app.infrastructure.wealth_quant.series import statements
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp


def auction_day(feed: CloseFeed, day: date) -> Row:
    from wealth_quant.data.definitions.microstructure import MICROSTRUCTURE_SPECS, OPENING_AUCTION
    from wealth_quant.providers.tushare.microstructure import tushare_microstructure_layouts

    endpoint = "stk_auction_o"
    require_registered_endpoint("tushare", endpoint)
    provider = feed.source.provider(candidate_endpoints=(endpoint,))
    layout = next(v for v in tushare_microstructure_layouts() if v.data_name == OPENING_AUCTION)
    rows = []
    for offset in range(0, 18000, 6000):
        raw = provider.fetch_native(
            endpoint,
            trade_date=stamp(day),
            limit=6000,
            offset=offset,
            fields="ts_code,trade_date,close,open,high,low,vol,amount,vwap",
        )
        page = [r for b in raw.batches for r in b.to_pylist()]
        rows.extend(page)
        if len(page) < 6000:
            break
    else:
        raise FeedError("竞价成交分页不完整")
    if (
        len(rows) < 3500
        or any(r["trade_date"] != stamp(day) for r in rows)
        or len({r["ts_code"] for r in rows}) != len(rows)
    ):
        raise FeedError("竞价数据日期、唯一性或覆盖不足")
    feed.proof.update(json.dumps(rows, allow_nan=False, sort_keys=True).encode())
    if layout.normalizer is None:
        raise FeedError("缺少开盘竞价数据规范")
    table = layout.normalizer(
        rows, spec=MICROSTRUCTURE_SPECS[OPENING_AUCTION], retrieved_at=now_china()
    )
    panel = feed.panel(day)
    depth = {}
    for row in table.to_pylist():
        s = row["symbol"]
        price = row["auction_close"]
        qty = row["auction_volume"]
        value = row["auction_turnover"]
        if (
            s in panel
            and qty
            and qty > 0
            and value
            and value > 0
            and price
            and abs(price - panel[s]["open"]) < 0.0001
            and abs(value / qty - price) <= 0.0051
        ):
            depth[s] = qty
    if not depth:
        raise FeedError("竞价成交量与开盘价匹配不足")
    return dict(depth=depth)


def payouts(feed: CloseFeed, day: date, symbols: set[str]) -> Row:
    result: Row = {}
    for r in feed.dividend_events(day):
        s = r["ts_code"]
        if s not in symbols or r["div_proc"] != "实施":
            continue
        cash, shares = float(r["cash_div_tax"] or 0), float(r["stk_div"] or 0)
        if (
            s in result
            or not r["imp_ann_date"]
            or not r["record_date"]
            or not r["imp_ann_date"] <= r["record_date"] < stamp(day)
            or min(cash, shares) < 0
            or (cash and (not r["pay_date"] or r["pay_date"] < stamp(day)))
            or (shares and (not r["div_listdate"] or r["div_listdate"] < stamp(day)))
        ):
            raise FeedError("回放权益登记、到账或上市日期异常")
        result[s] = [
            str(date.fromisoformat(r["record_date"])),
            dict(
                symbol=s,
                cash_per_share=cash,
                shares_per_share=shares,
                payment_date=str(date.fromisoformat(r["pay_date"])) if cash else None,
                listing_date=str(date.fromisoformat(r["div_listdate"])) if shares else None,
            ),
        ]
    return result


def fund(feed: CloseFeed, day: date, symbol: str, previous: float) -> Row:
    quotes = statements.read(feed, "fund_daily", ts_code=symbol, trade_date=stamp(day))
    if len(quotes) != 1 or any(
        not (quotes[0][k] and quotes[0][k] > 0) for k in ("open", "close", "vol", "pre_close")
    ):
        raise FeedError("基金日线缺失或重复")
    row = quotes[0]
    events = [
        r for r in statements.read(feed, "fund_div", ts_code=symbol) if r["ex_date"] == stamp(day)
    ]
    action = None
    if events:
        e = events[0]
        if (
            len(events) != 1
            or not e["record_date"]
            or not e["ann_date"]
            or not e["pay_date"]
            or not e["ann_date"] <= e["record_date"] < stamp(day) <= e["pay_date"]
            or not e["div_cash"] > 0
        ):
            raise FeedError("基金分红时序或金额异常")
        action = [
            str(date.fromisoformat(e["record_date"])),
            dict(
                symbol=symbol,
                cash_per_share=e["div_cash"],
                shares_per_share=0,
                payment_date=str(date.fromisoformat(e["pay_date"])),
                listing_date=None,
            ),
        ]
    elif abs(row["pre_close"] - previous) > 1e-5:
        raise FeedError("基金前收盘与历史回放不连续")
    return dict(prices=[row["open"], row["close"], row["vol"]], action=action)


def offset(feed: CloseFeed, day: date, target: str) -> int:
    i = bisect_left(feed.days, date.fromisoformat(target))
    if i >= len(feed.days):
        raise FeedError("缺少权益到账日历")
    return i - feed.days.index(day)


def terminated(feed: CloseFeed, day: date, symbols: set[str]) -> dict[str, str]:
    dates = {
        r.symbol: str(r.delisted_on)
        for r in read_market_listings(feed.source)
        if r.symbol in symbols and r.delisted_on and r.delisted_on <= day
    }
    feed.proof.update(json.dumps(dates, sort_keys=True).encode())
    return dates


def dividend_day(
    load_week: Callable[[CloseFeed, date], tuple[Row, Row]],
    feed: CloseFeed,
    day: date,
    history: list[Row],
) -> Row:
    from app.infrastructure.wealth_quant.series.dividend import historical

    classic = historical.replay_inputs(
        historical.FILE.with_name("dividend_replay.json.gz").read_bytes()
    )
    g4 = historical.g4_inputs(historical.FILE.with_name("dividend_g4_replay.json.gz").read_bytes())
    if classic["anchor_source"] != sha256(feed.source.key.encode()).hexdigest():
        raise FeedError("红利增量来源与历史行情不符")
    symbols = set(classic["lots"]) | {
        s for table in g4["frames"].values() for f in table.values() for s in f["raw"]
    }
    symbols.update(s for h in history for s in h["quotes"])
    weekly = None
    if feed.days[feed.days.index(day) + 1].isocalendar()[:2] != day.isocalendar()[:2]:
        weekly, targets = load_week(feed, day)
        enhanced = weekly["g4"]
        symbols.update(s for v in targets.values() for s in v["weights"])
        symbols.update(s for f in enhanced for s in f["raw"])
    symbols = {s for s in symbols if classic["term"].get(s, "9999") > str(day)}
    term = terminated(feed, day, symbols)
    symbols.difference_update(term)
    bars = feed.bars(day, symbols)
    # bars 已验证无日线的标的必须有停牌记录。保留空值，复牌前按原持仓价格计值。
    quotes: Row = dict.fromkeys(sorted(symbols))
    for s, b in sorted(bars.items()):
        if not b["upper"] or not b["lower"] or not b["upper"] > b["lower"] > 0:
            raise FeedError("红利回放涨跌停数据缺失")
        quotes[s] = [b["open"], b["close"], b["lower"], b["upper"], not b["open"]]
    etf = fund(feed, day, BOND, history[-1]["fund"][1] if history else classic["rows"][-1][2])
    op, cl, vol = etf["prices"]
    event = etf["action"]
    return dict(
        weekly=weekly,
        term=term,
        quotes=quotes,
        fund=[op, cl, int(vol // 100) * 100],
        events=list(payouts(feed, day, symbols).values()),
        bond=event,
        pay=offset(feed, day, event[1]["payment_date"]) if event else 0,
    )


def ddr_day(feed: CloseFeed, day: date, history: list[Row]) -> Row:
    from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
    from app.infrastructure.wealth_quant.series.ddr import rebound as ddr_rebound
    from app.infrastructure.wealth_quant.series.ddr import refresh as ddr_refresh
    from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
    from app.infrastructure.wealth_quant.series.ddr.daily import anchor

    data = ddr23_history.decode(ddr23_history.FILE.read_bytes())
    base = anchor(feed.source.key)
    t = len(data["dates"]) + 1 + len(history)
    previous = history[-1]["funds"] if history else base["funds"]
    funds = []
    for j, s in enumerate(ddr.FUNDS):
        item = fund(feed, day, s, previous[j][1])
        op, close, vol = item["prices"]
        event = item["action"]
        cash, pay = 0.0, t
        if event:
            if event[0] != str(feed.days[feed.days.index(day) - 1]):
                raise FeedError("基金登记日与历史回放不匹配")
            cash = event[1]["cash_per_share"]
            pay += offset(feed, day, event[1]["payment_date"])
        funds.append([op, close, vol * 100, cash, pay, 0, 0])
    rb = ddr_rebound.advance(feed, day)
    status = ddr_refresh.observers(feed, day)
    w = ddr_live.window(feed, day)
    sectors = ddr_rebound.industries(feed, day)
    online: Callable[[CloseFeed, date, str], list[str]] = ddr44.online
    pools = {k: online(feed, day, k) for k in ddr44.PROFILES}
    values = w["values"]
    symbols = set(values)
    limits = feed.rows("stk_limit", trade_date=stamp(day))
    if len(limits) < 3500 or len({r["ts_code"] for r in limits}) != len(limits):
        raise FeedError("深跌反弹涨跌停截面缺失或重复")
    bars = feed.bars(day, symbols)
    known = set(data["names"]) | symbols
    known.update(s for h in history for s in h["bars"])
    term = terminated(feed, day, known)
    previous_day = str(feed.days[feed.days.index(day) - 1])
    ended = {s for s, d in term.items() if d > previous_day}
    events = payouts(feed, day, known)
    result = {}
    for s in sorted(symbols | events.keys() | ended):
        q = bars.get(s)
        op = q["open"] if q else 0
        price, adj, _ = values.get(s, (0, 0, 0))
        allowed = bool(op and q and q["lower"] and q["upper"] and q["lower"] <= op <= q["upper"])
        avg = float(np.nansum(w["amount"][w["index"][s], -20:])) / 20 if s in w["index"] else 0.0
        cash, shares, pay, listing = 0.0, 0.0, t, t
        if s in events:
            record, e = events[s]
            if record != str(feed.days[feed.days.index(day) - 1]):
                raise FeedError("深跌反弹权益登记日不连续")
            cash, shares = e["cash_per_share"], e["shares_per_share"]
            if cash:
                pay += offset(feed, day, e["payment_date"])
            if shares:
                listing += offset(feed, day, e["listing_date"])
        result[s] = [
            op,
            price,
            adj,
            int(bool(allowed and q and op < q["upper"])),
            int(bool(allowed and q and op > q["lower"])),
            avg,
            cash,
            shares,
            pay,
            listing,
            int(s in ended),
            int(s.startswith(("688", "689"))),
        ]
    return dict(
        bars=result,
        sector={s: int(v[:6]) for s, v in sectors.items()},
        funds=funds,
        targets=status["targets"],
        gate=bool(rb["gate"]),
        order=[s for s in rb["order"] if s in sectors],
        pools=pools,
        observer=status["digest"],
        rebound=rb["digest"],
    )
