"""按受管来源逐日冻结七条回放路径的共同输入，不创建用户运行实例。"""

import json
import math
import zlib
from datetime import date
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.resonance import BENCHMARKS
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.series.market import CloseFeed, stamp
from app.infrastructure.wealth_quant.series.resonance.history import VERSION, history_version
from app.models.resonance import ResonanceReplayDay


def source_id() -> str:
    source = enabled_tushare_source()
    if not source:
        raise FeedError("行情来源未启用或未授权")
    return sha256(source.key.encode()).hexdigest()


def current_history(db: Session) -> Row:
    base = history_version()
    source = source_id()
    data = dict(
        base, dates=list(base["dates"]), index=list(base["index"]), frames={}, version=VERSION
    )
    for item in db.scalars(
        select(ResonanceReplayDay).filter_by(source=source).order_by(ResonanceReplayDay.day)
    ):
        if sha256(item.payload).hexdigest() != item.digest:
            raise FeedError("历史增量校验失败")
        frame = json.loads(zlib.decompress(item.payload))
        day = str(item.day)
        if (
            frame["parent"] != data["version"]
            or frame["source"] != source
            or frame["day"] != day
            or data.get("next_day", day) != day
            or day <= data["dates"][-1]
        ):
            raise FeedError("历史增量不连续")
        data["dates"].append(day)
        data["index"].append(frame["index"])
        data["frames"][day] = dict(frame, digest=item.digest)
        data.update(version=item.digest, next_day=frame["due"])
    return data


def update_history_days(db: Session) -> int:
    cut = market_data_cutoff()
    source = source_id()
    data = current_history(db)
    last = date.fromisoformat(data["dates"][-1])
    if last >= cut:
        return 0
    # 任意回放起点只可能持有曾经入选的证券，保留全部历史候选而不绑定某个账户。
    symbols = {
        row["symbol"]
        for signals in data["signals"].values()
        for candidates in signals.values()
        for row in candidates
    }
    for previous in data["frames"].values():
        symbols.update(
            row["symbol"] for candidates, _ in previous["plans"].values() for row in candidates
        )
    parent = data["version"]
    feed = CloseFeed(last, cut)
    if sha256(feed.source.key.encode()).hexdigest() != source or last not in feed.days:
        raise FeedError("历史回放来源或交易日历不连续")
    count = 0
    for i, day in enumerate(feed.days):
        if not last < day <= cut:
            continue
        if i + 1 >= len(feed.days) or (
            not count and str(day) != data.get("next_day", "2026-12-14")
        ):
            raise FeedError("交易日历不完整，请等待补齐")
        index = feed.rows(
            "index_daily", ts_code="000001.SH", start_date=stamp(day), end_date=stamp(day)
        )
        if (
            len(index) != 1
            or index[0]["trade_date"] != stamp(day)
            or not math.isfinite(index[0]["close"])
            or index[0]["close"] <= 0
        ):
            raise FeedError("缺少当日上证指数收盘数据")
        bars = feed.bars(day, symbols.intersection(feed.panel(day)))
        plans = {code: feed.select(code, day) for code in BENCHMARKS}
        symbols.update(row["symbol"] for candidates, _ in plans.values() for row in candidates)
        frame = dict(
            parent=parent,
            source=source,
            day=str(day),
            due=str(feed.days[i + 1]),
            index=index[0]["close"],
            bars=bars,
            suspended=sorted(feed.suspended(day)),
            plans=plans,
            proof=feed.proof.hexdigest(),
        )
        payload = zlib.compress(json.dumps(frame, sort_keys=True, allow_nan=False).encode())
        parent = sha256(payload).hexdigest()
        if source_id() != source:
            raise FeedError("行情来源已变更，请重新更新")
        db.add(ResonanceReplayDay(source=source, day=day, payload=payload, digest=parent))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(ResonanceReplayDay, (source, day)) is None:
                raise
            return count
        count += 1
    return count
