"""R1 收盘核验。接续独立重放生成的五路收盘状态。"""

import json
from collections.abc import Callable
from datetime import date
from hashlib import sha256

import numpy as np
from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership, industry_assignments
from wealth_quant.strategy.series.api import ddr_regime as regime_kernel

from app.domain.strategy_kernel import FeedError, ddr, ddr_parent
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_memberships,
    shenwan_catalog,
)
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.ddr import continuation as continuation  # noqa: F401
from app.infrastructure.wealth_quant.series.ddr import live as live
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp
from app.infrastructure.wealth_quant.series.statements import financials

INDICES = regime_kernel.INDICES
SCHEMA = TypeAdapter(dict[str, object])


def risk(feed: CloseFeed, d: date, *, details: ddr.Row | None = None) -> ddr.Row:
    days = [stamp(t) for t in feed.days if t <= d][-129:]
    if len(days) != 129:
        raise FeedError("原版市场预热期不足")
    series = []
    for symbol in INDICES:
        rows = feed.rows("index_daily", ts_code=symbol, start_date=days[0], end_date=days[-1])
        prices = {r["trade_date"]: r["close"] for r in rows}
        if len(prices) != len(rows) or sorted(prices) != days:
            raise FeedError(f"{symbol} 指数日历不完整")
        series.append([prices[t] for t in days])
    return regime_kernel.risk(series, d, details=details)


WEEK_SEED = "2aa8c17f1a09cd95d25d5630425c5da1e4a9341104422d16c9efc14d6cdede96"


def warm(
    window: ddr.Row, dates: list[date], ends: list[int], months: list[int], feed: CloseFeed
) -> np.ndarray[tuple[int, int], np.dtype[np.float64]]:
    from io import BytesIO

    from app.infrastructure.wealth_quant.series.ddr import INPUTS

    raw = (INPUTS / "ddr23_week.npz").read_bytes()
    if sha256(raw).hexdigest() != WEEK_SEED:
        raise FeedError("原版周线预热版本不符")
    feed.proof.update(WEEK_SEED.encode())
    turnover = np.zeros((len(window["symbols"]), 120))
    with np.load(BytesIO(raw), allow_pickle=False) as data:
        symbols = data["symbols"].tolist()
        mapping = window["index"]
        a, b = zip(*[(mapping[s], i) for i, s in enumerate(symbols) if s in mapping], strict=True)
        prices = data["price"]
        cols = data["dates"].tolist()
        days = data["days"].tolist()
        for j in set(ends + months):
            stamp_day = str(dates[j])
            if stamp_day <= cols[-1]:
                if stamp_day not in cols:
                    raise FeedError("原版周月日历不匹配")
                window["price"][list(a), j] = prices[list(b), cols.index(stamp_day)]
        amounts = data["amount"]
        for j, t in enumerate(dates[-120:], -120):
            if str(t) in days:
                turnover[list(a), j] = amounts[list(b), days.index(str(t))]
            elif j >= -100:
                turnover[:, j] = np.nan_to_num(window["amount"][:, j], nan=0.0)
            else:
                for symbol, (_, _, money) in live.daily(feed, t).items():
                    if symbol in mapping:
                        turnover[mapping[symbol], j] = money
    return turnover


market_width = regime_kernel.market_width


def weekly(feed: CloseFeed, d: date) -> ddr.Row:
    def build() -> ddr.Row:
        i = feed.days.index(d)
        dates = feed.days[: i + 1]
        ends = [
            j - len(dates)
            for j, t in enumerate(dates)
            if t.isocalendar()[:2] != feed.days[j + 1].isocalendar()[:2]
        ][-53:]
        if len(ends) != 53 or ends[-1] != -1:
            raise FeedError("周末交易日尚未确认")
        months = [j - len(dates) for j, t in enumerate(dates) if t.month != feed.days[j + 1].month][
            -6:
        ]
        if len(months) != 6:
            raise FeedError("月线预热期不足")
        daily: ddr.Row = {}
        regime = risk(feed, d, details=daily)
        window = live.window(feed, d)
        turnover = warm(window, dates, ends, months, feed)
        members = [
            IndustryMembership(r.symbol, r.level_two, r.effective_from, r.effective_to)
            for parent in shenwan_catalog(feed.source)
            for r in read_shenwan_memberships(feed.source, parent)
            if r.level_two
        ]
        groups = industry_assignments(d, members)
        seed: ddr.Row = {"track_availability": True, "stocks": {s: {} for s in window["values"]}}
        calculate: Callable[[ddr.Row, CloseFeed, date], int] = financials
        good = calculate(seed, feed, dates[-2])
        result = regime_kernel.weekly(
            window, dates, ends, months, turnover, groups, seed["stocks"], regime, daily, good
        )
        return dict(result, source=feed.source.key, proof=feed.proof.hexdigest())

    return cached_projection(
        "ddr-r1-week-v6",
        [feed.source.key, str(d), live.SEED, WEEK_SEED],
        SCHEMA,
        build,
        ttl=86400 * 120,
        renewable=True,
    )


BOOK_DIGEST = "e83a877a33d6be83ac2c86bce64262d0b2fa0fb11d53abff75d7a882c84fe4d5"


def opening_books(anchor: date, accounts: ddr.Row) -> ddr.Row:
    raw = (INPUTS / "ddr23_parents.json").read_bytes()
    if sha256(raw).hexdigest() != BOOK_DIGEST:
        raise FeedError("五路原版账本摘要不符")
    try:
        books = {k: v.encode() for k, v in json.loads(raw).items()}
        state = dict(ddr_parent.advance_books(anchor, None, books, {}), books=books)
    except ValueError as exc:
        raise FeedError("五路原版账本日期或内容不符") from exc
    if set(accounts) != state["legs"].keys():
        raise FeedError("三路观察账户不完整")
    for label, row in state["balances"].items():
        if row["holdings"] or row["pending"] or row["unsettled"] or row["cash"] != row["nav"]:
            raise FeedError("父账户或观察账户存在待接续事项")
        mode = label.split("-")[1]
        if mode != "parent" and accounts[mode] != {
            k: row[k] for k in ("cash", "holdings", "pending")
        }:
            raise FeedError("观察账户与独立复算账本不符")
    return state


STRENGTH = "f7f2a67b2f626f8dbaa5231d1479a508718d70078a8944c69c7b5174e1c0c679"


def warm_observers() -> ddr.Row:
    import gzip

    raw = (INPUTS / "ddr23_strength.json.gz").read_bytes()
    if sha256(raw).hexdigest() != STRENGTH:
        raise FeedError("原版强度预热版本不符")
    opening: ddr.Row = json.loads(gzip.decompress(raw))
    return opening


def observation_input(
    feed: CloseFeed, t: date, due: date, record: ddr.Row | None, state: ddr.Row
) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr.execution import inputs

    x: ddr.Row = dict(day=str(t), next=str(due), **inputs(feed, t, due, state["books"]))
    if record is None:
        risk(feed, t, details=x)
        return x
    return attach_week(x, state, record, predictions(feed, t))


def attach_week(x: ddr.Row, state: ddr.Row, record: ddr.Row, model: ddr.Row) -> ddr.Row:
    if model["proof"] != record["proof"]:
        raise FeedError("候选与周线来源不符")
    view = model["observation"]
    names = {r["symbol"] for r in view["rows"] + view["nine"]} | {
        s for b in state["books"].values() for s in b["lots"]
    }
    paths = {}
    for s in names:
        prices = record["universe"].get(s, [])
        if len(prices) == 27 and all(prices[-10:]):
            paths[s] = prices if all(prices) else prices[-10:]
    x.update(
        **record["daily"],
        **view,
        market=record["market"],
        scores=model["scores"],
        score_day=model["day"],
        paths=paths,
    )
    return x


CURSOR = "70de5f985f5ec526dd3c8841f1c6c3bd6de90bcb4be445d82fb2f62ac1562807"


def five_cursor() -> ddr.Row:
    import gzip

    from app.domain.strategy_kernel import ddr_parent

    try:
        body = (INPUTS / "ddr23_cursor.json.gz").read_bytes()
        if sha256(body).hexdigest() != CURSOR:
            raise FeedError("五路接续状态指纹不符")
        state: ddr.Row = json.loads(gzip.decompress(body))
        if set(state["books"]) != set(ddr_parent.BOOKS) or state["active"]["next"] != "2026-12-11":
            raise FeedError("五路接续状态版本不符")
        return state
    except (OSError, ValueError, KeyError) as exc:
        raise FeedError("缺少有效的五路独立重放状态") from exc


def balances(state: ddr.Row) -> ddr.Row:
    return {
        k: dict(
            cash=b["cash"],
            nav=b["equity"],
            holdings=list(b["lots"]),
            pending=[r["symbol"] for r in b["pending"]],
            unsettled=bool(b["rights"]),
        )
        for k, b in state["books"].items()
    }


def observers(feed: CloseFeed, day: date) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import five as ddr_five

    state = five_cursor()
    anchor = date.fromisoformat(state["active"]["next"])
    if anchor not in feed.days or day not in feed.days or day < anchor or feed.days[-1] <= day:
        raise FeedError("观察账户日历不完整")
    opening = balances(state)
    chain = CURSOR
    for i in range(feed.days.index(anchor), feed.days.index(day) + 1):
        t, due = feed.days[i : i + 2]
        record = None
        if t.isocalendar()[:2] != due.isocalendar()[:2]:
            record = weekly(feed, t)
            if record["source"] != feed.source.key or record["regime"]["day"] != str(t):
                raise FeedError("原版观察行情日期或版本不符")
        elif t == anchor:
            raise FeedError("观察账户起始日不是完整周末")
        try:
            x = observation_input(feed, t, due, record, state)
            for key in ("held", "sales"):
                if any(x.pop(key, [])):
                    raise ValueError("禁止外部持仓和卖出记录")
            x.setdefault("events", [])
            x.setdefault("bars", {})
            state = ddr_five.advance(state, x, online=True)
        except (ValueError, KeyError) as exc:
            raise FeedError(f"{t} 观察账户接续失败，{exc}") from exc
        chain = sha256(
            chain.encode() + json.dumps(x, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
    closing = balances(state)
    accounts = {
        k[3:]: {field: b[field] for field in ("cash", "holdings", "pending")}
        for k, b in closing.items()
        if k[3:] != "parent"
    }
    active = state["active"]
    return dict(
        day=str(day),
        accounts=accounts,
        targets=state["targets"],
        digest=chain,
        opening=opening,
        risk=active["risk"],
        pools=active["pools"],
        closing=closing,
        next=active["next"],
    )


def check_projection(result: ddr.Row, day: date, source: str) -> None:
    if result.get("day") != str(day) or result.get("source") != source:
        raise FeedError("原版模型缓存日期或来源不符")
    payload = {k: v for k, v in result.items() if k not in ("n", "digest")}
    digest = sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if result.get("digest") != digest:
        raise FeedError("原版模型缓存内容与指纹不符")
    scores = result.get("scores", {})
    if (
        len(scores) != 27
        or result.get("n") != sum(map(len, scores.values()))
        or set(result.get("stats", {})) != {"l2", "wave48", "links"}
    ):
        raise FeedError("原版模型输出或接续状态不完整")


def predictions(feed: CloseFeed, week: date) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import features as ddr_features
    from app.infrastructure.wealth_quant.series.ddr import flows as ddr_flows
    from app.infrastructure.wealth_quant.series.ddr import levels as ddr_levels
    from app.infrastructure.wealth_quant.series.ddr import links as ddr_links
    from app.infrastructure.wealth_quant.series.ddr import models as ddr_models

    anchor = date(2026, 12, 11)
    if week < anchor:
        return {}
    if anchor not in feed.days or week not in feed.days or week >= feed.days[-1]:
        raise FeedError("原版模型接续日历不足")
    from app.infrastructure.wealth_quant.series.ddr import network as ddr_network

    prior = ddr_features.history()
    network = ddr_network.opening()
    result: ddr.Row = {}
    for i in range(feed.days.index(anchor), feed.days.index(week) + 1):
        d = feed.days[i]
        if d.isocalendar()[:2] == feed.days[i + 1].isocalendar()[:2]:
            continue

        def build(d: date = d, prior_network: ddr.Row = network) -> ddr.Row:
            row = weekly(feed, d)
            return project_week(
                d,
                feed.source.key,
                row,
                ddr_levels.levels(feed, d),
                ddr_flows.continuation(feed, d),
                prior,
                prior_network,
            )

        result = cached_projection(
            "ddr-r1-scores-v6",
            [
                feed.source.key,
                str(d),
                ddr_models.DIGEST,
                ddr_models.EXTRA_DIGEST,
                ddr_network.NETWORK,
                ddr_links.SEED,
                WEEK_SEED,
                ddr_flows.SEED,
                result.get("digest"),
            ],
            SCHEMA,
            build,
            ttl=86400 * 120,
            renewable=True,
        )
        check_projection(result, d, feed.source.key)
        network = result["network"]
        for k in ("l2", "wave48", "links"):
            prior[k][str(d)] = result["stats"][k]
    if result.get("day") != str(week):
        raise FeedError("模型未覆盖最新完整周")
    return result


def refresh(day: date) -> ddr.Row:
    feed = CloseFeed(date(2021, 1, 1), day)
    dates = [d for d in feed.days if d <= day]
    end = dates[-1]
    week = max(
        d for i, d in enumerate(dates) if d.isocalendar()[:2] != feed.days[i + 1].isocalendar()[:2]
    )
    record = weekly(feed, week)
    from app.infrastructure.wealth_quant.series.ddr import models as ddr_models
    from app.infrastructure.wealth_quant.series.ddr import rebound as ddr_rebound

    rebound = ddr_rebound.advance(feed, end) if end >= ddr_rebound.ANCHOR else None
    projections = predictions(feed, week)
    flows = projections.get("flow")
    return dict(
        models=dict(
            count=len(ddr_models.registry() | ddr_models.extra_registry()),
            extra_version=ddr_models.EXTRA_DIGEST,
            version=ddr_models.DIGEST,
            scored=projections.get("n"),
            digest=projections.get("digest"),
        ),
        flow={k: v for k, v in flows.items() if k != "panels"} if flows else None,
        rebound=rebound,
        observers=observers(feed, end),
        day=str(end),
        week=str(week),
        stocks=len(record["stocks"]),
        sectors=len(record["sectors"]),
        financials=record["financial_count"],
        regime=record["regime"],
        digest=sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest(),
    )


def validate_week_inputs(
    d: date, row: ddr.Row, flows: ddr.Row, prior: ddr.Row, network: ddr.Row
) -> None:
    """在推断前校验原始截面，覆盖未入选股票及预热状态。"""
    from app.infrastructure.wealth_quant.series.ddr import flows as ddr_flows

    panels = flows["panels"]
    expected = {"index_daily/" + s for s in ddr_flows.INDEX} | {
        k + "/" + s for k in ("etf_share_size", "fund_daily") for s in ddr_flows.ETF
    }
    if set(panels) != expected:
        raise FeedError("资金流标的集合不完整")
    dates = sorted(panels["index_daily/000001.SH"])
    if len(dates) < 3 or dates[-1] != stamp(d) or dates[-3] != flows["cut"]:
        raise FeedError("资金流截止日与指数日历不符")
    if dates[-2] != stamp(date.fromisoformat(row["financial_cut"])):
        raise FeedError("财务截止日与上一交易日不符")
    for key, series in panels.items():
        cut = dates[-1] if key.startswith("index_daily/") else dates[-3]
        if not series or max(series) != cut:
            raise FeedError("指数或基金序列超前或截断")
    if (
        sha256(json.dumps(panels, sort_keys=True, allow_nan=False).encode()).hexdigest()
        != flows["digest"]
    ):
        raise FeedError("资金流截面指纹不符")
    if network["day"] >= str(d) or any(
        not prior[k] or max(prior[k]) != network["day"] for k in ("links", "l2", "wave48")
    ):
        raise FeedError("上周行业和网络状态不同步或越界")
    for info in row["stocks"].values():
        available = info["available"]
        period = info["facts"][4]
        if (
            info["month_end"] > str(d)
            or (available and available > row["financial_cut"])
            or (period and (not available or period > available))
            or (not available and info["growth"] is not None)
        ):
            raise FeedError("个股财务可用日、报告期或月末越界")


def project_week(
    d: date,
    source: str,
    row: ddr.Row,
    tree: ddr.Row,
    flows: ddr.Row,
    prior: ddr.Row,
    prior_network: ddr.Row,
) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import features as ddr_features
    from app.infrastructure.wealth_quant.series.ddr import network as ddr_network

    if (
        row["source"] != source
        or flows["source"] != source
        or row["regime"]["day"] != str(d)
        or flows["day"] != str(d)
    ):
        raise FeedError("逐日行情或资金流版本不一致")
    validate_week_inputs(d, row, flows, prior, prior_network)
    stocks = row["stocks"]
    if any(tree["l2"].get(s) != r["sector"] for s, r in stocks.items()):
        raise FeedError("原版行业截面版本冲突")
    observation: ddr.Row = {}
    scores = ddr_features.infer(
        str(d),
        stocks,
        tree,
        {s: r["path"] for s, r in stocks.items()},
        flows,
        prior,
        observation=observation,
    )
    graph, nine = ddr_network.features(stocks, tree, row, prior_network)
    observation.update(nine=nine, calendar_week=graph["n"] + 1162)
    if len(scores) != 27:
        raise FeedError("原版当期模型数不符")
    payload = dict(
        day=str(d),
        source=source,
        scores=scores,
        network=graph,
        observation=observation,
        levels=tree,
        proof=row["proof"],
        flow={k: v for k, v in flows.items() if k != "panels"},
        stats={k: prior[k][str(d)] for k in ("l2", "wave48", "links")},
    )
    digest = sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return dict(payload, n=sum(map(len, scores.values())), digest=digest)
