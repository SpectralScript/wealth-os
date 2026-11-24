"""同一运行表的有界本人索引与宿主事件；日志只投影显式允许的字段。"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.application.program_run_console import summary
from app.application.program_runs import ExecutionForbiddenError, ExecutionRecord, query_execution
from app.infrastructure.program_runs.repository import SqlExecutionRepository, decode
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord

EVENTS = {
    "program_run.submitted": "已登记固定输入与执行环境。",
    "program_run.strategy_access_rejected": "派发前策略或回测来源授权已失效，已拒绝本次运行。",
    "program_run.environment_rejected": "执行环境已变化，已在派发前拒绝本次运行。",
    "program_run.published": "运行消息已派发。",
    "program_run.transitioned": "运行状态或租约已更新。",
    "program_run.cancel_requested": "已请求取消，等待确认退出。",
    "program_run.received": "已接收本次尝试的执行结果。",
    "program_run.process_reaped": "已记录失联运行的宿主处置。",
    "program_run.recovery_claimed": "已接管过期租约，准备校验保存结果。",
    "program_run.recovery_deferred": "恢复读取暂不可用，等待下次有界接管。",
    "program_run.recovery_received": "已完成保存结果的恢复处置。",
    "program_run.projection_restored": "已通过公共 reader 修复展示投影。",
}


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def cursor(value: datetime, identity: str) -> str:
    return base64.urlsafe_b64encode(
        json.dumps([utc(value).isoformat(), identity]).encode()
    ).decode()


def parse_cursor(value: str | None) -> tuple[datetime, str] | None:
    if value is None:
        return None
    try:
        if len(value) > 256:
            raise ValueError
        date, identity = json.loads(base64.b64decode(value, altchars=b"-_", validate=True))
        if not isinstance(date, str) or not isinstance(identity, str):
            raise ValueError
        parsed = datetime.fromisoformat(date)
        if parsed.tzinfo is None or str(UUID(identity)) != identity:
            raise ValueError
        return utc(parsed), identity
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("分页位置无效，请返回首页重试。") from error


def list_runs(
    db: Session,
    *,
    owner: str,
    active: bool,
    now: datetime,
    limit: int,
    before: str | None,
    status: str | None,
    operation: str | None = None,
    domain_ref: str | None = None,
) -> dict[str, Any]:
    if not active:
        raise ExecutionForbiddenError("当前用户不可查询执行请求。")
    statement = select(ProgramRunRecord).where(ProgramRunRecord.owner_user_id == owner)
    position = parse_cursor(before)
    if status:
        statement = statement.where(ProgramRunRecord.status == status)
    if operation:
        statement = statement.where(
            ProgramRunRecord.snapshot["runner"]["name"].as_string() == operation
        )
    if domain_ref:
        statement = statement.where(
            ProgramRunRecord.snapshot["domain_run_ref"].as_string() == domain_ref
        )
    if position:
        date, identity = position
        statement = statement.where(
            or_(
                ProgramRunRecord.created_at < date,
                and_(ProgramRunRecord.created_at == date, ProgramRunRecord.id < identity),
            )
        )
    rows = list(
        db.scalars(
            statement.order_by(
                ProgramRunRecord.created_at.desc(),
                ProgramRunRecord.id.desc(),
            ).limit(limit + 1)
        )
    )
    visible = rows[:limit]
    return {
        "items": [summary(decode(row), now) for row in visible],
        "sampled_at": now,
        "next_cursor": cursor(visible[-1].created_at, visible[-1].id)
        if len(rows) > limit
        else None,
    }


def events(
    db: Session,
    *,
    owner: str,
    active: bool,
    run_id: str,
    before: str | None,
    limit: int,
) -> dict[str, Any]:
    record: ExecutionRecord = query_execution(
        SqlExecutionRepository(db), owner=owner, active=active, run_id=run_id
    )
    statement = select(AuditLog).where(
        AuditLog.entity_type == "ProgramRun",
        AuditLog.entity_id == run_id,
        AuditLog.user_id == owner,
        AuditLog.action.in_(EVENTS),
    )
    position = parse_cursor(before)
    if position:
        date, identity = position
        statement = statement.where(
            or_(
                AuditLog.created_at < date,
                and_(AuditLog.created_at == date, AuditLog.id < identity),
            )
        )
    rows = list(
        db.scalars(
            statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit + 1)
        )
    )
    visible = rows[:limit]
    projected = []
    for row in visible:
        number = row.details.get("attempt")
        projected.append(
            {
                "event_id": row.id,
                "occurred_at": utc(row.created_at),
                "code": row.action,
                "message": EVENTS[row.action],
                "attempt_number": number
                if isinstance(number, int)
                and not isinstance(number, bool)
                and 1 <= number <= len(record.run.attempts)
                else None,
            }
        )
    return {
        "items": projected,
        "next_cursor": cursor(visible[-1].created_at, visible[-1].id)
        if len(rows) > limit
        else None,
    }
