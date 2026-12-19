"""独立记录定时节点，不改动策略版本、信号或资金账本。"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.domain.strategy_core import STRATEGIES
from app.domain.strategy_kernel import FeedError, Row
from app.models.auth import AuditLog
from app.models.resonance import ResonanceRun

logger = logging.getLogger(__name__)
ACTION = "resonance.schedule"
CALENDAR = "resonance.calendar"


def save_calendar(schedule: dict[str, Any]) -> None:
    """按调度器实际加载的工作日规则留存版本，重启后仅影响此后的节点。"""
    from app.db.session import SessionLocal

    slots = []
    for name, kind in (
        ("dividend-auction-check", "auction"),
        ("dividend-auction-check-9", "auction"),
        ("dividend-weekly", "weekly"),
        ("update-resonance", "close"),
    ):
        entry = schedule.get(name)
        if not entry:
            continue
        for h in sorted(entry.schedule.hour):
            for m in sorted(entry.schedule.minute):
                stage = "warning" if kind == "auction" and (h, m) >= (9, 20) else kind
                slots.append([h, m, stage, entry.options["expires"]])
    if not slots:
        return
    try:
        with SessionLocal() as db:
            db.add(
                AuditLog(
                    action=CALENDAR,
                    entity_type="signal_calendar",
                    message="实盘定时规则生效",
                    details={"slots": slots},
                    created_at=now_china(),
                )
            )
            db.commit()
    except Exception:
        logger.exception("实盘日程版本保存失败")


def _calendar(
    db: Session, start: datetime, end: datetime, auction: bool, known: bool
) -> dict[datetime, tuple[str, int]]:
    versions = db.scalars(
        select(AuditLog)
        .where(AuditLog.action == CALENDAR, AuditLog.created_at < end)
        .order_by(AuditLog.created_at.desc())
    )
    plans: dict[datetime, tuple[str, int]] = {}
    until = end
    for version in versions:
        since = ensure_china_timezone(version.created_at)
        if start.weekday() < 5:
            for h, m, kind, ttl in cast(list[tuple[int, int, str, int]], version.details["slots"]):
                at = start.replace(hour=h, minute=m)
                if since <= at < until and (auction or kind not in ("auction", "warning")):
                    plans[at] = (kind, ttl)
        until = since
        if since <= start:
            break
    # 旧日期没有版本时只显示真实回执和快照，禁止用今天的规则回推。
    if known:
        plans[start.replace(hour=9, minute=25)] = ("cutoff", 0)
    return plans


def record(slot: Row, identity: str | None, **values: object) -> None:
    from app.db.session import SessionLocal

    try:
        with SessionLocal() as db:
            db.add(
                AuditLog(
                    action=ACTION,
                    entity_type="resonance_run" if identity else "signal_dispatch",
                    entity_id=identity,
                    message="实盘调度记录",
                    created_at=now_china(),
                    details={**slot, **values},
                )
            )
            db.commit()
    except Exception:
        logger.exception("实盘日程写入失败，继续执行原任务")


@contextmanager
def execution(
    slot: Row | None, identity: str | None = None, *, stage: str = "账户检查"
) -> Iterator[Row]:
    result: Row = {}
    if not slot:
        yield result
        return
    attempt = dict(attempt=uuid4().hex, started=now_china().isoformat(), stage=stage)
    record(slot, identity, **attempt, status="running", result=stage + "进行中")
    try:
        yield result
    except FeedError as exc:
        result.update(status="failed", result=str(exc))
        raise
    except Exception as exc:
        result.update(status="failed", result=f"{stage}异常（{type(exc).__name__}）")
        raise
    finally:
        record(
            slot,
            identity,
            **attempt,
            finished=now_china().isoformat(),
            status=result.get("status", "unknown"),
            result=result.get("result", "未收到任务结果"),
        )


def _time(value: str) -> datetime:
    return ensure_china_timezone(datetime.fromisoformat(value))


def history(db: Session, run: ResonanceRun, day: date) -> Row:
    now = now_china()
    start = ensure_china_timezone(datetime.combine(day, datetime.min.time()))
    end = start + timedelta(days=1)
    created = ensure_china_timezone(run.created_at)
    stopped = ensure_china_timezone(run.stopped_at) if run.stopped_at else now
    lower, upper = max(created, start), min(stopped, now)
    state = run.state
    rows: list[Row] = []
    if lower >= end or lower > upper:
        return dict(events=[])
    records = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.action == ACTION,
            (AuditLog.entity_id == run.id) | AuditLog.entity_id.is_(None),
            AuditLog.created_at >= start - timedelta(days=1),
            AuditLog.created_at < end + timedelta(days=1),
        )
        .order_by(AuditLog.created_at)
    )
    attempts: dict[str, Row] = {}
    roots: dict[str, Row] = {}
    queued: dict[str, Row] = {}
    account_queue: set[str] = set()
    for entry in records:
        data = dict(entry.details)
        at = str(data["at"])
        if not (lower <= _time(at) <= upper and _time(at) < end):
            continue
        if data["status"] == "enqueued":
            if entry.entity_id:
                account_queue.add(at)
            if entry.entity_id or at not in account_queue:
                queued[at] = data
            continue
        if entry.entity_id:
            attempts[str(data["attempt"])] = data
        else:
            # 周包任务先分发再返回，不能用上游的晚到回执覆盖下游结果。
            if (
                data.get("stage") != "周度配置发布"
                or roots.get(at, {}).get("stage") != "实盘任务分发"
            ):
                roots[at] = data
    rows.extend(attempts.values())
    seen = {row["at"] for row in rows}
    logs = [*state.get("revisions", []), *state.get("days", [])]
    cutoff = start.replace(hour=9, minute=25)
    known = state.get("due") == str(day) or any(
        log.get("auction_day") == str(day)
        or log.get("due") == str(day)
        or any(s.get("due") == str(day) for s in log.get("signals", []))
        for log in logs
    )
    strategy = STRATEGIES.get(run.strategy)
    plans = _calendar(db, start, end, bool(strategy and strategy.requires_preopen), known)
    for event in [*roots.values(), *queued.values()]:
        if (
            event["kind"] != "recovery"
            or event.get("status") == "failed"
            or event["at"] in account_queue
        ):
            plans.setdefault(_time(event["at"]), (event["kind"], 0))
    for planned, (kind, ttl) in plans.items():
        at = planned.isoformat()
        if planned >= end or planned < lower or planned > upper or at in seen:
            continue
        paused = False
        for change in state.get("interventions", []):
            if change.get("at") and _time(change["at"]) <= planned:
                paused = change.get("after", {}).get("paused", paused)
        root = roots.get(at)
        if paused:
            status, reason = "skipped", "当时实盘已暂停"
        elif planned == cutoff:
            status, reason = "cutoff", "计划按时间规则截止，无后台任务"
        elif at in queued and (at in account_queue or not root or root["status"] == "queued"):
            message = queued[at]
            expires = message.get("expires")
            overdue = (
                now > _time(expires)
                if expires
                else now - _time(message["published"]) > timedelta(minutes=30)
            )
            stage = "账户任务" if at in account_queue else "上游任务"
            message.update(
                status="unconfirmed" if overdue else "queued",
                result=stage + "已入队，到期仍无执行回执，无法确认是否执行"
                if overdue
                else stage + "已入队，等待执行回执",
            )
            rows.append(message)
            continue
        elif root:
            rows.append(root)
            continue
        elif ttl:
            if now >= planned + timedelta(seconds=ttl):
                status, reason = (
                    "unconfirmed",
                    "已过计划有效期，未收到入队或执行回执，无法确认是否执行",
                )
            else:
                status, reason = "queued", "计划时间已到，等待调度器发送回执"
        else:
            status, reason = "unconfirmed", "未收到该节点的执行回执"
        rows.append(dict(at=at, kind=kind, status=status, result=reason))
    for row in rows:
        if (
            row["status"] in ("running", "queued")
            and row.get("started")
            and now - _time(row["started"]) > timedelta(minutes=30)
        ):
            row.update(
                status="unconfirmed", result="已记录" + row["stage"] + "，超过 30 分钟仍无完成回执"
            )
    # 历史快照只证明计算发生，不能倒推对应的调度批次。
    stamps = set()
    for log in logs:
        for field, kind in (("recorded", "close"), ("auction_recorded", "auction")):
            stamp = log.get(field)
            if not stamp or stamp in stamps or not stamp.startswith(str(day)):
                continue
            moment = _time(stamp)
            if (
                lower <= moment <= upper
                and not any(r.get("snapshot_at") == stamp for r in rows)
                and not any(
                    r.get("started")
                    and r.get("finished")
                    and _time(r["started"]) <= moment <= _time(r["finished"])
                    for r in rows
                )
            ):
                stamps.add(stamp)
                rows.append(
                    dict(
                        kind=kind,
                        finished=stamp,
                        status="snapshot",
                        result="已保存信号快照，未关联到具体调度批次",
                    )
                )
    return dict(events=sorted(rows, key=lambda r: r.get("at") or r["finished"], reverse=True))
