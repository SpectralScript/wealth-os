"""按受管来源、规则版本和已结束的交易周隔离增量，跨周只前进不回写。"""

import gzip
import json
from collections.abc import Callable
from datetime import date
from functools import lru_cache
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.db.session import SessionLocal
from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_kernel import FeedError, Row, dividend_roll
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.series import statements
from app.infrastructure.wealth_quant.series.dividend import roll as roll
from app.infrastructure.wealth_quant.series.market import CloseFeed
from app.models.resonance import ResonanceReplayDay


def key(source: ManagedTushareSource) -> str:
    return statements.digest([source.key, roll.SEED, roll.RULES])


def last_week(feed: CloseFeed, day: date) -> date | None:
    return max(dividend_roll.completed_weeks(feed.days, day), default=None)


def decode(item: ResonanceReplayDay) -> Row:
    if sha256(item.payload).hexdigest() != item.digest:
        raise FeedError("红利周包内容指纹不一致")
    frame: Row = json.loads(gzip.decompress(item.payload))
    if (
        frame["day"] != str(item.day)
        or frame["source"] != item.source
        or frame["rules"] != roll.RULES
    ):
        raise FeedError("红利周包来源、日期或规则版本不匹配")
    dividend_roll.validate_targets(frame["targets"], item.day)
    return frame


def verify_anchor(seed: Row) -> None:
    from app.infrastructure.wealth_quant.series.dividend.manual import weekly_target

    for name, record in seed["targets"].items():
        code, phase = name.split("/")
        old = weekly_target(code, int(phase))
        if (
            any(old[k] != record[k] for k in ("weak", "day", "rebalance", "equity"))
            or old["weights"].keys() != record["weights"].keys()
            or any(abs(old["weights"][s] - v) > 1e-9 for s, v in record["weights"].items())
        ):
            raise FeedError(f"{name} 历史衔接失败，暂停发布")


def weekly_frames(seed: Row, day: date) -> list[Row]:
    if day == roll.ANCHOR:
        return initial_frames()
    return dividend_roll.weekly_frames(seed, day)


def pack(seed: Row) -> ResonanceReplayDay:
    day = date.fromisoformat(seed["day"])
    dividend_roll.validate_targets(seed["targets"], day)
    if day > roll.ANCHOR:
        weekly_frames(seed, day)
    raw = gzip.compress(
        json.dumps(seed, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(),
        compresslevel=3,
        mtime=0,
    )
    return ResonanceReplayDay(
        source=seed["source"], day=day, digest=sha256(raw).hexdigest(), payload=raw
    )


def publish(db: Session) -> int:
    cut = market_data_cutoff()
    feed = CloseFeed(roll.START, cut)
    source = key(feed.source)
    last = db.scalar(
        select(ResonanceReplayDay)
        .filter_by(source=source)
        .order_by(ResonanceReplayDay.day.desc())
        .limit(1)
    )
    end = last_week(feed, cut)
    if not end or end < roll.ANCHOR:
        raise FeedError("未覆盖红利历史衔接周")
    if last and last.day >= end:
        decode(last)
        return 0
    load: Callable[[], Row] = roll.load
    advance: Callable[[Row, CloseFeed, list[date], date], Row] = roll.advance
    release: Callable[[Row, Row], Row] = roll.release
    seed = decode(last) if last else load()
    parent = last.digest if last else roll.SEED
    count = 0
    for day in dividend_roll.completed_weeks(feed.days, end):
        prev = date.fromisoformat(seed["day"])
        if day <= prev:
            continue
        dates = [d for d in feed.days if prev < d <= day]
        if prev not in feed.days or (day - prev).days > 24:
            raise FeedError("红利周度日历不连续")
        entry = advance(seed, feed, dates, day)
        rows = release(seed, entry)
        dividend_roll.validate_targets(rows, day)
        if day <= roll.ANCHOR:
            if entry["top"] != seed["checks"][str(day)]:
                raise FeedError("周榜未通过历史对齐")
            offset = feed.days.index(prev) - feed.days.index(roll.START)
            for phase in seed["phases"]:
                expected = phase["check"][offset : offset + len(dates)]
                if len(expected) != len(dates) or any(
                    abs(v - e) > 1e-5
                    for v, e in zip(phase["nav"][-len(dates) :], expected, strict=True)
                ):
                    raise FeedError("P0 逐日净值未通过历史对齐")
            if day < roll.ANCHOR:
                continue
            verify_anchor(seed)
            seed.pop("checks")
            for phase in seed["phases"]:
                phase.pop("check")
        active = enabled_tushare_source()
        if not active or key(active) != source:
            raise FeedError("发布中行情来源发生变化")
        seed.update(
            parent=parent,
            source=source,
            rules=roll.RULES,
            known_at=now_china().isoformat(),
            inputs=feed.proof.hexdigest(),
            ranking=entry["top"],
        )
        item = pack(seed)
        parent = item.digest
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(ResonanceReplayDay, (source, day)) is None:
                raise
            return count
        count += 1
    return count


@lru_cache(maxsize=1)
def initial_frames() -> list[Row]:
    load: Callable[[], Row] = roll.g4_seed
    book = load()
    dividend_roll.validate_g4(book, roll.ANCHOR)
    frames: list[Row] = book["frames"]
    return frames


def current(code: str, phase: int, week: date | None) -> Row:
    from app.infrastructure.wealth_quant.series.dividend import manual as manual

    if code in dividend_rules.G4_VARIANTS:
        active = manual.enabled_tushare_source()
        if not active:
            raise FeedError("行情来源未启用，暂停出单")
        if week == roll.ANCHOR:
            row = manual.weekly_target(code, phase)
            frame = initial_frames()[phase - 1]
            version = sha256((row["version"] + roll.G4_SEED).encode()).hexdigest()
            return dividend_roll.g4_target(
                code, week, frame, row["equity"], row["sectors"], version
            )
        if not week or week < roll.ANCHOR or not getattr(active, "key", None):
            raise FeedError("等待最新周度目标，请核对日期和行情来源")
        with SessionLocal() as db:
            item = db.get(ResonanceReplayDay, (key(active), week))
            if not item:
                raise FeedError(f"等待最新周度目标（{week}），发布后自动更新信号")
            data = decode(item)
            if data.get("g4", {}).get("day") != str(week):
                raise FeedError("等待最新周度五基准因子，暂停出单")
            return dividend_roll.current_g4_target(code, phase, week, data, item.digest)
    if week is None or week == roll.ANCHOR:
        return manual.weekly_target(code, phase)
    active = manual.enabled_tushare_source()
    if not active or not getattr(active, "key", None):
        raise FeedError("行情来源未启用，等待最新周度选股及防御数据")
    with SessionLocal() as db:
        item = db.get(ResonanceReplayDay, (key(active), week))
        if not item:
            raise FeedError(f"等待最新周度目标（{week}），发布后自动更新信号")
        return {**decode(item)["targets"][f"{code}/{phase}"], "version": item.digest}


def replay_week(db: Session, feed: CloseFeed, day: date) -> tuple[Row, Row]:
    """按原来源取得已冻结周目标，同时保留全部周位用于行情覆盖检查。"""
    lookup = (key(feed.source), day)
    item = db.get(ResonanceReplayDay, lookup)
    if not item:
        publish(db)
        item = db.get(ResonanceReplayDay, lookup)
    if not item:
        raise FeedError("本周红利目标尚未就绪")
    seed = decode(item)
    frames = weekly_frames(seed, day)
    targets = seed["targets"]
    return dividend_roll.replay_week(targets, frames, day, item.digest), targets
