"""DDR 盘后读模型。交易日截面只通过受管入口补齐，不向研究快照回写。"""

from datetime import date
from hashlib import sha256
from io import BytesIO
from math import isfinite

import numpy as np
from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership, industry_assignments
from wealth_quant.strategy.series.api import ddr_signals as signals

from app.domain.strategy_kernel import FeedError, ddr
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_monitor import read_market_listings
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_level_two,
    read_shenwan_memberships,
    shenwan_catalog,
)
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.market import ACTIVE, CloseFeed, stamp

SEED = "7e19616df10c07bd7060bdc775e4d3b8c95209cccacf690c7412e452f9eceb60"
START = date(2026, 9, 4)
VERSION = "DDR-A1"


def unique(rows: list[ddr.Row]) -> dict[str, ddr.Row]:
    by = {r["ts_code"]: r for r in rows}
    if len(by) != len(rows):
        raise FeedError("DDR 行情截面有重复证券")
    return by


def daily(feed: CloseFeed, d: date) -> dict[str, tuple[float, float, float]]:
    def calculate() -> dict[str, tuple[float, float, float]]:
        bars = feed.panel(d)
        adj = unique(feed.rows("adj_factor", trade_date=stamp(d)))
        values = {}
        for s, b in bars.items():
            if not ACTIVE.fullmatch(s):
                continue
            factor = float(adj.get(s, {}).get("adj_factor") or 0)
            if not isfinite(factor) or factor <= 0:
                raise FeedError(f"{d} 缺少有效复权因子")
            values[s] = (b["close"], factor, b["amount"] * 1000)
        if len(values) < 4500:
            raise FeedError(f"{d} 沪深行情覆盖不足")
        return values

    values = cached_projection(
        "ddr-daily-v1",
        [feed.source.key, str(d)],
        TypeAdapter(dict[str, tuple[float, float, float]]),
        calculate,
        ttl=86400 * 30,
    )
    feed.panels.pop(d, None)
    feed.proof.update(str((d, sorted(values.items()))).encode())
    return values


def window(feed: CloseFeed, day: date) -> ddr.Row:
    raw = (INPUTS / "ddr_seed.npz").read_bytes()
    if (
        sha256(raw).hexdigest() != SEED
        or day <= START
        or START not in feed.days
        or day not in feed.days
    ):
        raise FeedError("DDR 预热数据或接续日历不完整")
    feed.proof.update((SEED + VERSION).encode())
    with np.load(BytesIO(raw), allow_pickle=False) as seed:
        symbols = seed["names"].tolist()
        days = [d for d in feed.days if START < d <= day][-1000:]
        values = daily(feed, day)
        symbols = sorted(set(symbols) | values.keys())
        index = {s: i for i, s in enumerate(symbols)}
        price = np.full((len(symbols), 1000), np.nan)
        amount = np.full((len(symbols), 100), np.nan)
        ids = [index[s] for s in seed["names"].tolist()]
        if len(days) < 1000:
            price[ids, : -len(days)] = seed["price"][:, len(days) :]
        if len(days) < 100:
            amount[ids, : -len(days)] = seed["amount"][:, len(days) :]
        for i, d in enumerate(days, -len(days)):
            frame = values if d == day else daily(feed, d)
            for s, (px, f, m) in frame.items():
                if s in index:
                    price[index[s], i] = px * f
                    if i >= -100:
                        amount[index[s], i] = m
        return dict(symbols=symbols, price=price, amount=amount, values=values, index=index)


def growth(feed: CloseFeed, s: str, d: date) -> bool:
    # 财报只取收盘日前已经公告的合并报表，按累计数还原滚动十二个月。
    def facts(key: str, col: str) -> dict[str, float]:
        seen: dict[str, tuple[str, float]] = {}
        for r in feed.rows(key, ts_code=s, start_date=f"{d.year - 4}0101", end_date=stamp(d)):
            pub = r["f_ann_date"] or r["ann_date"]
            end = r["end_date"]
            if (
                not pub
                or pub >= stamp(d)
                or not end
                or end > pub
                or str(r["report_type"]) != "1"
                or r[col] is None
            ):
                continue
            if pub > seen.get(end, ("", 0))[0] and isfinite(r[col]):
                seen[end] = (pub, r[col])
        return {k: v for k, (_, v) in seen.items()}

    income = facts("income", "n_income_attr_p")
    cash = facts("cashflow", "n_cashflow_act")
    return signals.growth(income, cash, d)


def screening(w: ddr.Row, cap: set[str]) -> tuple[list[str], bool]:
    pool, _, opened = signals.rebound(w, cap, "A1")
    return pool, opened


def weekly(
    w: ddr.Row, feed: CloseFeed, d: date, eligible: set[str], sector: dict[str, str]
) -> dict[str, float]:
    # A1 周截面独立生成三路候选，不复用研究观察账户的成交路径。
    days = [x for x in feed.days if x <= d]
    ends = [
        i - len(days)
        for i, x in enumerate(days)
        if x.isocalendar()[:2] != feed.days[i + 1].isocalendar()[:2]
    ][-14:]
    return signals.weekly(w, ends, eligible, sector)


def market(feed: CloseFeed, d: date, held: set[str]) -> ddr.Row:
    w = window(feed, d)
    names = {
        r.symbol: r.name
        for r in read_market_listings(feed.source)
        if r.name and r.listed_on <= d and (not r.delisted_on or r.delisted_on > d)
    }
    labels = {r.code: r.name for r in read_shenwan_level_two(feed.source)}
    history = [
        IndustryMembership(r.symbol, r.level_two, r.effective_from, r.effective_to)
        for parent in shenwan_catalog(feed.source)
        for r in read_shenwan_memberships(feed.source, parent)
        if r.level_two in labels
    ]
    sectors = industry_assignments(d, history)
    caps = unique(feed.rows("daily_basic", trade_date=stamp(d)))
    st = set(unique(feed.rows("stock_st", trade_date=stamp(d))))
    suspended = feed.suspended(d)
    covered = set(w["values"]) & caps.keys() & names.keys() & sectors.keys()
    if len(covered) < 0.90 * len(w["values"]):
        raise FeedError("DDR 证券、流通市值或行业覆盖不足")
    cap = {s for s, r in caps.items() if (r["circ_mv"] or 0) > 0}
    eligible = {
        s
        for s in covered & cap - st - suspended
        if "退" not in str(names[s]) and "ST" not in str(names[s]).upper()
    }
    pool, gate = screening(w, cap)
    picks = [s for s in pool if gate and s in eligible and growth(feed, s, d)]
    picks = signals.auction_order(picks, d)
    targets = weekly(w, feed, d, eligible, sectors)
    bars: dict[str, ddr.Row] = {}
    unpriced = (held & suspended) - set(ddr.FUNDS)
    for s in (held | set(picks[:60]) | targets.keys()) - set(ddr.FUNDS):
        if s in unpriced:
            continue
        if s not in w["values"] or s in suspended:
            raise FeedError(f"{s} 停牌或缺少行情，请核对后重算")
        px, f, m = w["values"][s]
        bars[s] = dict(
            name=names.get(s) or s,
            sector=labels.get(sectors.get(s, ""), "未分类"),
            close=px,
            amount=m,
            factor=f,
        )
    funds = unique(feed.rows("fund_daily", trade_date=stamp(d)))
    for s, name in zip(ddr.FUNDS, ("国债 ETF", "货币 ETF", "黄金 ETF"), strict=True):
        r = funds.get(s, {})
        if not all(
            isfinite(float(r.get(k) or 0)) and (r.get(k) or 0) > 0 for k in ("close", "vol")
        ):
            raise FeedError(f"{s} 行情不完整")
        bars[s] = dict(name=name, sector="闲资", close=r["close"], volume=r["vol"] * 100)
    feed.proof.update(
        str((sorted(names.items()), sorted(sectors.items()), targets, picks)).encode()
    )
    return dict(
        day=str(d),
        bars=bars,
        targets=targets,
        order=picks[:60],
        gate=gate,
        source=feed.proof.hexdigest(),
        version=VERSION,
        unpriced=sorted(unpriced),
    )
