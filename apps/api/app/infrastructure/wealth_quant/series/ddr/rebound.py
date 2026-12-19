"""R1 反弹盘后接续。按交易日补算遗漏的候选，排序与真实账户的启用时间无关。"""

import json
from datetime import date
from functools import partial
from hashlib import sha256
from typing import Any

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership, industry_assignments
from wealth_quant.strategy.series.api import ddr_signals as signals

from app.domain.strategy_kernel import FeedError, ddr, ddr_stream
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_memberships,
    shenwan_catalog,
)
from app.infrastructure.wealth_quant.series.ddr import continuation as history  # noqa: F401
from app.infrastructure.wealth_quant.series.ddr import live as live
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp

# 独立逐日重算至 2026-09-04 消耗 45,200 个抽签值。之后 67 日均未开门。
ANCHOR = date(2026, 12, 11)
DRAWS = 45200
SCHEMA = TypeAdapter(dict[str, Any])


def eligible_name(feed: CloseFeed, symbol: str, day: date) -> bool:
    cutoff = stamp(day)
    rows = feed.rows("namechange", ts_code=symbol)
    active = [
        r
        for r in rows
        if r["ann_date"]
        and r["ann_date"] < cutoff
        and r["start_date"]
        and r["start_date"] <= cutoff
        and (not r["end_date"] or r["end_date"] >= cutoff)
    ]
    if not active:
        return False
    winner = max(active, key=lambda r: (r["start_date"], r["ann_date"]))
    if not winner["name"]:
        raise FeedError("缺少可知的证券名称")
    name = winner["name"].upper()
    return "退" not in name and "ST" not in name


def scan(feed: CloseFeed, day: date) -> ddr.Row:
    w = live.window(feed, day)
    caps = live.unique(feed.rows("daily_basic", trade_date=stamp(day)))
    eligible = {s for s, r in caps.items() if (r["circ_mv"] or 0) > 0}
    if len(eligible & w["values"].keys()) < 0.90 * len(w["values"]):
        raise FeedError("原版流通市值覆盖不足")
    pool, count, opened = signals.rebound(w, eligible, "R1")
    picks = []
    if opened:
        for s in pool:
            if eligible_name(feed, s, day) and live.growth(feed, s, day):
                picks.append(s)
    return dict(
        day=str(day),
        source=feed.source.key,
        gate=opened,
        picks=picks,
        base=count,
        shape=len(pool),
        proof=feed.proof.hexdigest(),
    )


def advance(feed: CloseFeed, day: date) -> ddr.Row:
    if ANCHOR not in feed.days or day not in feed.days or day < ANCHOR:
        raise FeedError("反弹排序接续日历或起点无效")
    consumed = DRAWS
    chain = sha256(f"{live.SEED}/{ANCHOR}/{DRAWS}".encode()).hexdigest()
    for d in feed.days[feed.days.index(ANCHOR) : feed.days.index(day) + 1]:
        item = cached_projection(
            "ddr-r1-eligible-v1",
            [feed.source.key, str(d), live.SEED, DRAWS],
            SCHEMA,
            partial(scan, feed, d),
            ttl=86400 * 120,
            renewable=True,
        )
        if (
            item["day"] != str(d)
            or item["source"] != feed.source.key
            or not item["proof"]
            or item["gate"] != (item["shape"] / max(item["base"], 1) >= 0.05)
            or (not item["gate"] and item["picks"])
            or len(item["picks"]) > item["shape"]
        ):
            raise FeedError("反弹截面日期、来源或候选校验失败")
        order, consumed = ddr_stream.rank(item["picks"], consumed)
        chain = sha256(
            (chain + json.dumps(item, sort_keys=True, allow_nan=False)).encode()
        ).hexdigest()
    return dict(day=str(day), gate=item["gate"], order=order, consumed=consumed, digest=chain)


def industries(feed: CloseFeed, day: date) -> dict[str, str]:
    members = [
        IndustryMembership(r.symbol, r.level_two, r.effective_from, r.effective_to)
        for parent in shenwan_catalog(feed.source)
        for r in read_shenwan_memberships(feed.source, parent)
        if r.level_two
    ]
    return dict(industry_assignments(day, members))
