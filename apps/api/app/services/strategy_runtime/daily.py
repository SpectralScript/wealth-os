"""独立冻结红利、深跌反弹和竞价深度。每次只提交完整交易日。"""

import json
import zlib
from datetime import date
from hashlib import sha256

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.strategy_kernel import FeedError
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.series.history import ANCHOR, Family, frames, identity
from app.infrastructure.wealth_quant.series.market import CloseFeed
from app.models.resonance import ResonanceReplayDay


def publish(db: Session, kind: Family) -> int:
    from app.infrastructure.wealth_quant.series import close as replay_close
    from app.services.strategy_runtime.dividend.publication import replay_week

    active = enabled_tushare_source()
    if not active:
        raise FeedError("受管行情未启用，暂停更新回放")
    key = identity(kind, active.key)
    history = frames(db, kind, active.key)
    cut = market_data_cutoff()
    previous = (
        date.fromisoformat(history[-1]["day"])
        if history
        else (date(2026, 12, 16) if kind == "auction" else ANCHOR)
    )
    if previous >= cut:
        return 0
    feed = CloseFeed(date(2021, 1, 1) if kind == "ddr" else previous, cut)
    if feed.source.key != active.key or previous not in feed.days:
        raise FeedError("历史回放行情来源或交易日历不连续")
    count = 0
    for i in range(feed.days.index(previous) + 1, len(feed.days)):
        day = feed.days[i]
        if day > cut:
            break
        due = (
            history[-1]["due"] if history else ("2026-12-17" if kind == "auction" else "2026-12-18")
        )
        if str(day) != due or i + 1 >= len(feed.days):
            raise FeedError("回放交易日历缺失，暂停推进")
        if kind == "dividend":
            body = replay_close.dividend_day(
                lambda source, session: replay_week(db, source, session), feed, day, history
            )
        elif kind == "ddr":
            body = replay_close.ddr_day(feed, day, history)
        else:
            body = replay_close.auction_day(feed, day)
        frame = dict(
            body,
            source=key,
            day=str(day),
            previous=str(previous),
            due=str(feed.days[i + 1]),
            parent=history[-1]["digest"] if history else key,
            proof=feed.proof.hexdigest(),
        )
        payload = zlib.compress(json.dumps(frame, allow_nan=False, separators=(",", ":")).encode())
        digest = sha256(payload).hexdigest()
        current = enabled_tushare_source()
        if not current or current.key != active.key:
            raise FeedError("受管来源已变更，停止发布")
        db.add(ResonanceReplayDay(day=day, source=key, digest=digest, payload=payload))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(ResonanceReplayDay, (key, day)) is None:
                raise
            break
        history.append(dict(frame, digest=digest))
        previous = day
        count += 1
    return count
