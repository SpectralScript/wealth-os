"""原版观察目标与人工竞价账本的适配。禁止回退至周线排名。"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import numpy as np

from app.domain import ddr_auction as ddr_auction
from app.domain.ddr_core import NAMES as NAMES
from app.domain.ddr_core import ORIGINAL as ORIGINAL
from app.domain.ddr_core import decision_frame as decision_frame
from app.domain.ddr_core import plan as plan
from app.domain.strategy_kernel import FeedError, ddr, ddr_dynamic, ddr_overlay
from app.infrastructure.wealth_quant.series.ddr import continuation as continuation
from app.infrastructure.wealth_quant.series.ddr import history as ddr_history

if TYPE_CHECKING:
    from app.infrastructure.wealth_quant.series.market import CloseFeed


def verified(day: str) -> tuple[ddr.Row, int]:
    data = continuation.extend(ddr_history.bundle())
    if day > data["cut"] or day not in data["dates"]:
        raise FeedError(
            f"原版观察账户只核验至 {data['cut']}，请先补齐三路信号。不会切换到周线重选。"
        )
    return data, data["dates"].index(day)


def require_launch() -> None:
    from app.infrastructure.wealth_quant.series.ddr import refresh as ddr_refresh

    if not ddr_history.authorized():
        raise FeedError("行情来源未启用或未授权，无法启动原版跟踪")
    ddr_refresh.five_cursor()


def market(feed: CloseFeed, d: date, held: set[str], *, strategy: str = "") -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
    from app.infrastructure.wealth_quant.series.ddr import rebound as ddr_rebound
    from app.infrastructure.wealth_quant.series.ddr import refresh as ddr_refresh
    from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp

    order: list[str]
    unavailable: set[str] = set()
    if d < ddr_rebound.ANCHOR:
        raise FeedError("早于独立接续起点，请使用逐日回放，禁止在线读取归档")
    source = CloseFeed(date(2021, 1, 1), d)
    if source.source.key != feed.source.key:
        raise FeedError("行情来源修订已变化，须重新读取")
    rb = ddr_rebound.advance(source, d)
    status = ddr_refresh.observers(source, d)
    week = max(
        t
        for i, t in enumerate(source.days)
        if t <= d and t.isocalendar()[:2] != source.days[i + 1].isocalendar()[:2]
    )
    models = ddr_refresh.predictions(source, week)
    w = ddr_live.window(source, d)
    from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44

    profile = strategy.removesuffix("-R1")
    overlay = profile in ddr_overlay.PROFILES
    pool = ddr44.online(source, d, profile) if overlay else []
    targets = status["targets"]
    gate = rb["gate"]
    sectors = (
        ddr_rebound.industries(source, d)
        if pool or rb["order"] or targets or held - set(ddr.FUNDS)
        else {}
    )
    order = [s for s in rb["order"] if s in sectors]
    values = w["values"]
    version = status["digest"] + "/" + rb["digest"] + "/" + models["digest"]
    averages = {
        s: float(np.nansum(w["amount"][w["index"][s], -20:])) / 20
        for s in (set(order) | set(targets) | set(pool))
        if s in w["index"]
    }

    if overlay:
        version += "/" + ddr44.VERSION + "/" + ddr44.CALENDAR + "/" + source.proof.hexdigest()
    frame = _from_feed(
        feed,
        d,
        held | set(pool),
        order,
        targets,
        values,
        averages,
        sectors,
        gate,
        version,
        unavailable,
    )
    if overlay:
        frame.update(overlay_profile=profile, overlay_pool=pool)
    if profile in ddr_dynamic.DYNAMIC:
        frame["dividends"] = {}
        if held - set(ddr.FUNDS):
            previous = feed.days[feed.days.index(d) - 1]
            for event in feed.dividend_events(d):
                s = event["ts_code"]
                if event["div_proc"] != "实施" or s not in held:
                    continue
                if (
                    s in frame["dividends"]
                    or event["ex_date"] != stamp(d)
                    or event["record_date"] != stamp(previous)
                    or not event["imp_ann_date"]
                    or event["imp_ann_date"] > event["record_date"]
                ):
                    raise FeedError("趋势风控除息登记日异常")
                frame["dividends"][s] = float(event["cash_div_tax"] or 0)
        frame["previous_day"] = str(feed.days[feed.days.index(d) - 1])
        frame["source"] += "/" + feed.proof.hexdigest()
    return frame


def archive_market(feed: CloseFeed, d: date, held: set[str]) -> ddr.Row:
    """仅供旧版归档对照，在线和逐日回放均不调用。"""
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live

    unavailable: set[str] = set()
    data, i = verified(str(d))
    targets = {data["names"][int(j)]: float(w) for j, w in data["goal"][i] if j >= 0}
    order = [data["names"][int(j)] for j in data["order"][i] if j >= 0]
    values = ddr_live.daily(feed, d)
    lo, hi = data["offset"][i : i + 2]
    sectors = {
        data["names"][j]: str(data["sector"][k])
        for k, j in enumerate(data["symbols"][lo:hi], int(lo))
    }
    order = [s for s in order if sectors.get(s) != "-1"]
    # 与原版一致，固定截面无有效收盘且双向禁交易的空仓目标不参与买入。
    for k, j in enumerate(data["symbols"][lo:hi], int(lo)):
        s = data["names"][j]
        if s in targets and s not in held:
            bar = data["bars"][k]
            if not bar[1] > 0 and bar[3] == bar[4] == 0:
                unavailable.add(s)
    order = [s for s in order if s not in unavailable]
    version = data["version"]
    gate = bool(data["signal"][i])
    averages = {
        data["names"][j]: float(data["bars"][k, 5])
        for k, j in enumerate(data["symbols"][lo:hi], int(lo))
        if data["bars"][k, 5] > 0
    }

    return _from_feed(
        feed, d, held, order, targets, values, averages, sectors, gate, version, unavailable
    )


def _from_feed(
    feed: CloseFeed,
    d: date,
    held: set[str],
    order: list[str],
    targets: ddr.Row,
    values: ddr.Row,
    averages: ddr.Row,
    sectors: ddr.Row,
    gate: bool,
    version: str,
    unavailable: set[str],
) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
    from app.infrastructure.wealth_quant.series.market import stamp

    bars = {}
    for s in (held | set(order) | set(targets)) - set(ddr.FUNDS) - unavailable:
        if s not in values or (order and s not in sectors):
            raise FeedError("原版持仓或候选行情缺失，暂停生成计划")
        px, f, m = values[s]
        bars[s] = dict(
            name=s, sector=sectors.get(s, "未分类"), close=px, amount=averages.get(s, m), factor=f
        )
    funds = ddr_live.unique(feed.rows("fund_daily", trade_date=stamp(d)))
    for s in ddr.FUNDS:
        row = funds.get(s, {})
        if not (row.get("close") or 0) > 0 or not (row.get("vol") or 0) > 0:
            raise FeedError("原版基金行情不完整")
        bars[s] = dict(name=s, sector="闲资", close=row["close"], volume=row["vol"] * 100)
    return decision_frame(
        str(d), bars, targets, order, gate, version + "/" + feed.proof.hexdigest(), unavailable
    )


def restore_entries(feed: CloseFeed, state: ddr.Row, frame: ddr.Row, actual: ddr.Row) -> None:
    """迟录和更正按实际首日成交价、当日受管复权因子恢复入场基准。"""
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live

    last = state["days"][-1].get("ddr", {}).get("meta", {}) if state["days"] else {}
    factors = {}
    for position in state["positions"]:
        symbol, bought = position["symbol"], position["bought"]
        if symbol in ddr.FUNDS or bought >= frame["day"]:
            continue
        buys = [
            t
            for t in actual.get("trades_by_day", {}).get(bought, [])
            if t["side"] == "买入" and t["symbol"].split(".")[0] == symbol[:6]
        ]
        if not buys:
            continue
        price = sum(t["qty"] * t["price"] for t in buys) / sum(t["qty"] for t in buys)
        old = last.get(symbol, {})
        if old.get("bought") == bought and old.get("entry_price") == price and old.get("entry"):
            continue
        if bought not in factors:
            factors[bought] = ddr_live.unique(
                feed.rows("adj_factor", trade_date=bought.replace("-", ""))
            )
        factor = float(factors[bought].get(symbol, {}).get("adj_factor") or 0)
        if not np.isfinite(factor) or factor <= 0:
            raise FeedError(f"{symbol} 缺少 {bought} 买入日复权基准，请核对行情后重算")
        frame.setdefault("restored_entries", {})[symbol] = (price, price * factor)
