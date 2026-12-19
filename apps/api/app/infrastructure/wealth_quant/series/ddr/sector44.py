"""合并版只从受管截面生成排名，不加载研究名单或账户。"""

from __future__ import annotations

from bisect import bisect_right
from datetime import date
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from typing import TYPE_CHECKING

import numpy as np

from app.domain.strategy_kernel import FeedError, ddr, ddr_overlay
from app.infrastructure.wealth_quant.series.ddr import INPUTS

if TYPE_CHECKING:
    from app.infrastructure.wealth_quant.series.market import CloseFeed

PROFILES = {k: ddr_overlay.PROFILES[k] for k in ("DDR-V16", "DDR-Q20")}
FILE = INPUTS / "ddr44_inputs.npz"
VERSION = "a6ca285c98cbec54b8429ec307f32f8ace3ed5f17af7a73b2feb02d95f070974"


@lru_cache(maxsize=1)
def decode(raw: bytes) -> ddr.Row:
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("合并截面版本校验失败")
    with np.load(BytesIO(raw), allow_pickle=False) as f:
        z = {k: f[k] for k in f.files}
    for v in z.values():
        v.flags.writeable = False
    return z


def bundle() -> ddr.Row:
    try:
        return decode(FILE.read_bytes())
    except OSError as ex:
        raise FeedError("缺少合并版受管截面") from ex


def lists(z: ddr.Row, profile: str, t: int) -> list[list[int]]:
    kind, depth = ddr_overlay.PROFILES[profile]
    end = bisect_right(z["updates"], t)
    return [
        ddr_overlay.shortlist(z["features"][i], kind, z["updates"][i] >= 251)
        for i in range(max(0, end - depth), end)
    ]


@lru_cache(maxsize=768)
def pool(profile: str, end: int, version: str) -> tuple[int, ...]:
    z = bundle()
    if version != VERSION or end < 1 or end > len(z["updates"]):
        raise FeedError("合并版排名时点异常")
    if profile.startswith("DDR-QB25-X-"):
        value = ddr_overlay.alternating(
            list(pool("DDR-Q20", end, version)), list(pool("DDR-V16", end, version))
        )
        return tuple(value)
    if profile == "DDR-VXR" or profile.startswith("DDR-VXR-HT-"):
        return tuple(
            ddr_overlay.cross(
                list(pool("DDR-V16", end, version)), list(pool("DDR-Q20", end, version))
            )
        )
    return tuple(
        ddr_overlay.vote(
            lists(z, profile, int(z["updates"][end - 1])), ddr_overlay.PROFILES[profile][1]
        )
    )


def as_of(data: ddr.Row, profile: str, t: int) -> tuple[int, ...]:
    if data.get("overlay_version") != VERSION:
        raise FeedError("缺少对应版本的合并版回放输入")
    if "pool" in (tail := data.get("daily_tail", {}).get(t, {})):
        return tuple(tail["pool"])
    end = bisect_right(data["overlay_dates"], t)
    return pool(profile, end, VERSION) if end else ()


@lru_cache(maxsize=1)
def extend(version: str, source: str) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history

    data = ddr23_history.decode(ddr23_history.FILE.read_bytes())
    z = bundle()
    if str(z["source"]) != data["version"] or version != VERSION or source != data["source"]:
        raise FeedError("合并版与原版数据源不一致")
    # 原行情保留原编号，只给固定回放追加必要证券的行情。
    symbols = np.concatenate([data["symbols"], z["extra"]])
    bars = np.concatenate([data["bars"], z["bars"]])
    tail = len(data["dates"]) - len(z["amount"])
    for t, amount in enumerate(z["amount"], tail):
        lo, hi = data["offset"][t : t + 2]
        bars[lo:hi, 5] = amount[symbols[lo:hi]]
    sector = np.concatenate([data["sector"], np.full(len(z["extra"]), -1)])
    result = dict(
        data,
        symbols=symbols,
        bars=bars,
        sector=sector,
        overlay_dates=z["updates"],
        overlay_offset=z["offset"] + len(data["symbols"]),
        overlay_sector=z["sector"],
        overlay_cols={int(s): j for j, s in enumerate(z["codes"])},
        overlay_version=VERSION,
        version=sha256((VERSION + data["version"]).encode()).hexdigest(),
    )
    for key in ("symbols", "bars", "sector", "overlay_offset"):
        result[key].flags.writeable = False
    return result


CALENDAR = "69d5349f39b5dd9c76a3de6616e36e0f5aba99baaf5091ee8ffa2dfeafdd4624"


def online(feed: CloseFeed, day: date, profile: str) -> list[str]:
    import gzip
    import json

    try:
        raw = FILE.with_name("ddr44_calendar.json.gz").read_bytes()
    except OSError as ex:
        raise FeedError("合并版交易日历缺失") from ex
    if sha256(raw).hexdigest() != CALENDAR:
        raise FeedError("合并版日历校验失败")
    dates, names, key = json.loads(gzip.decompress(raw))
    if key != feed.source.key or day not in feed.days:
        raise FeedError("合并版来源或日历不一致")
    z = bundle()
    end = date.fromisoformat(dates[-1])
    if day <= end:
        if str(day) not in dates:
            raise FeedError("合并版交易日缺失")
        count = bisect_right(z["updates"], dates.index(str(day)))
        return [names[i] for i in pool(profile, count, VERSION)] if count else []
    return roll(feed, day, profile, z, dates, names)


def roll(
    feed: CloseFeed, day: date, profile: str, z: ddr.Row, dates: list[str], names: list[str]
) -> list[str]:

    from app.domain.strategy_kernel import ddr_overlay
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
    from app.infrastructure.wealth_quant.series.ddr import rebound as ddr_rebound
    from app.infrastructure.wealth_quant.series.ddr import refresh as ddr_refresh
    from app.infrastructure.wealth_quant.series.market import stamp

    end = date.fromisoformat(dates[-1])
    if end not in feed.days or day == feed.days[-1]:
        raise FeedError("合并版接续日历不完整")
    if profile.startswith("DDR-QB25-X-"):
        value = ddr_overlay.alternating(
            list(roll(feed, day, "DDR-Q20", z, dates, names)),
            list(roll(feed, day, "DDR-V16", z, dates, names)),
        )
        return value
    if profile == "DDR-VXR" or profile.startswith("DDR-VXR-HT-"):
        return ddr_overlay.cross(
            roll(feed, day, "DDR-V16", z, dates, names), roll(feed, day, "DDR-Q20", z, dates, names)
        )
    kind, depth = ddr_overlay.PROFILES[profile]
    history = [[names[i] for i in row] for row in lists(z, profile, len(dates) - 1)]
    counter = int(z["remainder"])
    anchor = feed.days.index(end)
    previous = anchor
    events: dict[int, dict[str, float]] = {}
    for i in range(anchor + 1, feed.days.index(day) + 1):
        t = feed.days[i]
        if t.isocalendar()[:2] == feed.days[i + 1].isocalendar()[:2]:
            continue
        counter += 1
        if counter % 4:
            continue
        w = ddr_live.window(feed, t)
        syms = names + sorted(set(w["symbols"]) - set(names))
        ids = {s: j for j, s in enumerate(syms)}
        if kind == "Q":
            for j in range(max(previous + 1, i - 251), i + 1):
                u = feed.days[j]
                seen = set()
                values = None
                for r in feed.dividend_events(u):
                    s = r["ts_code"]
                    if s not in ids or r["div_proc"] != "实施" or not r["cash_div_tax"]:
                        continue
                    if (
                        s in seen
                        or r["ex_date"] != stamp(u)
                        or not r["imp_ann_date"]
                        or r["imp_ann_date"] >= stamp(u)
                    ):
                        raise FeedError("合并版除息时点异常")
                    seen.add(s)
                    if values is None:
                        values = ddr_live.daily(feed, u)
                    if s not in values:
                        raise FeedError("合并版除息日缺少复权因子")
                    events.setdefault(j, {})[s] = float(r["cash_div_tax"]) * values[s][1]
            previous = i
        div = np.zeros(len(syms))
        if kind == "Q":
            keep = max(0, 252 - (i - anchor))
            if keep:
                div[[ids[s] for s in names]] = z["div"][
                    np.arange(len(dates) - keep, len(dates)) % 252
                ].sum(0)
            for j in range(max(anchor + 1, i - 251), i + 1):
                for s, v in events.get(j, {}).items():
                    if s in ids:
                        div[ids[s]] += v
        sectors = ddr_rebound.industries(feed, t)
        rows = feed.bars(t, set(w["values"]))
        eligible = np.zeros(len(syms), bool)
        for s, r in rows.items():
            if (
                s in ids
                and s in sectors
                and r["open"]
                and r["upper"]
                and 0 < r["open"] < r["upper"]
            ):
                eligible[ids[s]] = True
        price = np.zeros((121, len(syms)))
        amount = np.zeros(len(syms))
        ix = [ids[s] for s in w["symbols"]]
        price[:, ix] = np.nan_to_num(w["price"][:, -121:].T)
        amount[ix] = np.nansum(w["amount"][:, -20:], axis=1) / 20
        nine = ddr_refresh.predictions(feed, t)["observation"]["nine"] if kind == "Q" else []
        x = ddr_overlay.features(price, amount, eligible, div, syms, nine, str(t))
        history.append([syms[j] for j in ddr_overlay.shortlist(x, kind)])
    universe = names + sorted({s for row in history[-depth:] for s in row} - set(names))
    mapping = {s: j for j, s in enumerate(universe)}
    return [
        universe[i]
        for i in ddr_overlay.vote([[mapping[s] for s in row] for row in history[-depth:]], depth)
    ]


SECTOR_VERSION = "90f53242ae9ee715f205ab2811e5e4213920145239f08c8cb33e3f1aca691000"


@lru_cache(maxsize=1)
def sector_data(source: str) -> ddr.Row:
    data = extend(VERSION, source)
    try:
        raw = FILE.with_name("ddr50_sector.npy").read_bytes()
    except OSError as ex:
        raise FeedError("缺少行业约束版回放输入") from ex
    if sha256(raw).hexdigest() != SECTOR_VERSION:
        raise FeedError("行业约束版输入校验失败")
    tail = np.load(BytesIO(raw), allow_pickle=False)
    sector = data["sector"].copy()
    start = len(data["dates"]) - len(tail)
    columns = data["overlay_cols"]
    for t in range(len(data["dates"])):
        lo, hi = data["overlay_offset"][t : t + 2]
        sector[lo:hi] = data["overlay_sector"][t, [columns[int(s)] for s in data["symbols"][lo:hi]]]
        if t >= start:
            lo, hi = data["offset"][t : t + 2]
            sector[lo:hi] = tail[t - start, data["symbols"][lo:hi]]
    sector.flags.writeable = False
    return dict(
        data,
        sector=sector,
        sector_version=SECTOR_VERSION,
        version=sha256((SECTOR_VERSION + data["version"]).encode()).hexdigest(),
    )
