"""按受管交易日历递推周榜。全部九个组合通过后才允许消费新版本。"""

import gzip
import json
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from hashlib import sha256

from wealth_quant.features.market_activity import industry_assignments
from wealth_quant.strategy.series.api import dividend_roll as kernel

from app.domain.dividend_manual import BOND
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.market_monitor import read_market_listings
from app.infrastructure.wealth_quant.sector_memberships import (
    shenwan_catalog,
    shenwan_history,
)
from app.infrastructure.wealth_quant.series import statements
from app.infrastructure.wealth_quant.series.dividend import INPUTS
from app.infrastructure.wealth_quant.series.market import ACTIVE, CloseFeed, stamp

rotate = kernel.rotate
compute_targets = kernel.compute_targets

START = date(2026, 11, 27)
ANCHOR = date(2026, 12, 11)
SEED = "07664939661b403b542ad54300068e3c8556c4b53289bbf740b8210a3c81349c"
INITIAL = "4450ab490c0f624d46a822acb58b151dff988331046494ca59a7c22094ed2528"
RULES = "m18-1"


def load() -> Row:
    raw = (INPUTS / "dividend_seed.json.gz").read_bytes()
    if sha256(raw).hexdigest() != SEED:
        raise FeedError("红利起始账本校验失败")
    seed: Row = json.loads(gzip.decompress(raw))
    # 三个周位的上次生效日不同，不能用起始日的合并榜单反推前两周的目标。
    initial = (INPUTS / "dividend_initial.json").read_bytes()
    if sha256(initial).hexdigest() != INITIAL:
        raise FeedError("红利起始周位校验失败")
    seed["targets"] = json.loads(initial)
    for name, row in seed["targets"].items():
        if row["rebalance"] != seed["slots"][int(name[-1]) - 1]["date"]:
            raise FeedError("起始周位与调仓日不一致")
    return seed


def basic(feed: CloseFeed, d: date) -> dict[str, Row]:
    rows = statements.read(feed, "daily_basic", trade_date=stamp(d))
    table = {r["ts_code"]: r for r in rows}
    if len(table) < 3500 or len(table) != len(rows):
        raise FeedError("红利总股本或市值行情缺失、重复")
    return {
        s: r
        for s, r in table.items()
        if r["total_mv"]
        and r["total_mv"] > 0
        and r["total_share"]
        and r["close"]
        and abs(r["close"] * r["total_share"] / r["total_mv"] - 1) <= 0.005
    }


def actions(feed: CloseFeed, seed: Row, d: date) -> list[tuple[date, Row]]:
    raw = statements.read(feed, "dividend", ex_date=stamp(d))
    events = []
    seen = set()
    for r in raw:
        s = r["ts_code"]
        if not ACTIVE.fullmatch(s) or r["div_proc"] != "实施":
            continue
        if (
            not r["imp_ann_date"]
            or not r["record_date"]
            or not r["imp_ann_date"] <= r["record_date"] < stamp(d)
            or s in seen
        ):
            raise FeedError("红利权益日期异常或重复")
        seen.add(s)
        cash = float(r["cash_div_tax"] or 0)
        bonus = float(r["stk_div"] or 0)
        rec = date.fromisoformat(r["record_date"])
        if cash:
            base = basic(feed, rec)
            val = base.get(s, {}).get("total_share")
            if not val or val <= 0:
                raise FeedError(f"{s} 分红登记日股本缺失")
            seed["cash"].append([s, str(d), cash * val * 10000])
        seed["fy"].append([s, int(r["end_date"][:4]), cash, bonus])
        events.append(
            (
                rec,
                dict(
                    symbol=s,
                    ex_date=str(d),
                    cash_per_share=cash,
                    shares_per_share=bonus,
                    payment_date=str(date.fromisoformat(r["pay_date"])) if r["pay_date"] else None,
                    listing_date=str(date.fromisoformat(r["div_listdate"]))
                    if r["div_listdate"]
                    else None,
                ),
            )
        )
    return events


def advance(seed: Row, feed: CloseFeed, dates: Sequence[date], day: date) -> Row:
    prev = date.fromisoformat(seed["day"])
    current = basic(feed, day)
    industries = industry_assignments(
        day, shenwan_history(feed.source, day, shenwan_catalog(feed.source))
    )
    records = list(read_market_listings(feed.source))
    inactive = sorted(r.symbol for r in records if r.delisted_on and r.delisted_on <= day)
    listings = {
        r.symbol: r.listed_on
        for r in records
        if r.listed_on and r.listed_on <= day and (not r.delisted_on or r.delisted_on > day)
    }
    if len(industries) < 4000 or len(listings) < 4000:
        raise FeedError("红利上市或行业覆盖不足")
    feed.proof.update(
        statements.digest([industries, inactive, {s: str(d) for s, d in listings.items()}]).encode()
    )
    volume: defaultdict[str, list[float]] = defaultdict(list)
    fund = {}
    bars = {}
    events: defaultdict[date, list[Row]] = defaultdict(list)
    for d in dates:
        panel = feed.panel(d)
        for s, row in panel.items():
            volume[s].append(row["close"] * row["vol"] * 100)
        for rec, event in actions(feed, seed, d):
            events[rec].append(event)
        quote = statements.read(feed, "fund_daily", ts_code=BOND, trade_date=stamp(d))
        if len(quote) != 1 or not all(
            quote[0][k] and quote[0][k] > 0 for k in ["open", "close", "vol"]
        ):
            raise FeedError("红利参考国债行情缺失")
        fund[d] = quote[0]
    table = {
        s: (row["total_mv"] * 10000, sum(volume[s]), len(volume[s]))
        for s, row in current.items()
        if s in panel and abs(panel[s]["close"] - row["close"]) < 0.005
    }
    if len(table) < 4000:
        raise FeedError("周末市值或价格覆盖不足")
    if day > ANCHOR:
        for symbol in sorted(table.keys() & listings.keys() - seed["stocks"].keys()):
            if ACTIVE.fullmatch(symbol):
                seed["stocks"][symbol] = dict(
                    pay=[], dates=[], liquidity=[], cash=[], facts=[None, None, 0, None, None, None]
                )
        statements.financials(seed, feed, day)
    entry = kernel.rank(seed, day, table, industries, listings)
    entry["inactive"] = inactive
    slot, pos = rotate(seed, day, entry)
    if day > ANCHOR:
        from app.domain.strategy_kernel import dividend_g4

        if "g4" not in seed:
            if prev != ANCHOR:
                raise FeedError("五基准缺少前序周，暂停发布")
            seed["g4"] = g4_seed()
        if seed["g4"]["day"] != str(prev):
            raise FeedError("五基准周包历史不连续")
        dividend_g4.update_week(seed["g4"], entry, seed["stocks"], table, pos)
    symbols = {
        s for phase in seed["phases"] for s in [*phase["book"]["stock"], *phase["book"]["names"]]
    }
    symbols.update(entry["top"])
    for d in dates:
        bars[d] = feed.bars(d, symbols)
    payouts: dict[date, tuple[date, str, float]] = {}
    for row in statements.read(feed, "fund_div", ts_code=BOND):
        if not row["ex_date"] or not stamp(prev) < row["ex_date"] <= stamp(day):
            continue
        if (
            not row["ann_date"]
            or not row["pay_date"]
            or not row["record_date"]
            or not row["ann_date"] <= row["record_date"] < row["ex_date"] <= row["pay_date"]
            or not row["div_cash"] > 0
        ):
            raise FeedError("国债分红时序或金额异常")
        payout = (
            date.fromisoformat(row["record_date"]),
            str(date.fromisoformat(row["pay_date"])),
            row["div_cash"],
        )
        ex = date.fromisoformat(row["ex_date"])
        if payouts.setdefault(ex, payout) != payout:
            raise FeedError("国债分红公告存在冲突")
    kernel.settle_week(
        seed, dates, day, bars=bars, fund=fund, events=events, payouts=payouts, slot=slot, pos=pos
    )
    for d in dates:
        feed.panels.pop(d, None)
    return entry


def release(seed: Row, entry: Row) -> dict[str, Row]:
    result = compute_targets(seed, entry)
    for row in result.values():
        if not kernel.valid_weights(row["weights"], row["sectors"]):
            raise FeedError("红利目标行业或权重不满足约束")
    return result


G4_SEED = "0cdea193a65bdeb87fe678b321f4c0d7157c9e035bf63b2ab37628f075703ffa"


def g4_seed() -> Row:
    raw = (INPUTS / "dividend_g4_seed.json.gz").read_bytes()
    if sha256(raw).hexdigest() != G4_SEED:
        raise FeedError("五基准起始因子校验失败")
    seed: Row = json.loads(gzip.decompress(raw))
    return seed
