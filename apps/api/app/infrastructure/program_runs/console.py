"""同一运行表的有界本人索引与宿主事件；日志只投影显式允许的字段。"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import JSON, and_, cast, func, or_, select, type_coerce
from sqlalchemy.orm import Session, aliased

from app.application.data_preparation import validate_preparation_source
from app.application.dataset_execution import validate_dataset_sources
from app.application.program_run_console import summary
from app.application.program_runs import ExecutionForbiddenError, ExecutionRecord, query_execution
from app.application.source_control_contracts import CatalogAccessError
from app.domain.program_run import ProgramRunStatus
from app.infrastructure.program_runs.repository import SqlExecutionRepository, decode
from app.infrastructure.program_runs.strategy import require_run_result_access
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord

EVENTS = {
    "program_run.submitted": "已登记固定输入与执行环境。",
    "program_run.strategy_access_rejected": "派发前固定输入授权已失效，已拒绝本次运行。",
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

type RunIndexScope = Literal["attention", "search"]

CORE_OPERATIONS = (
    "risk.calculate",
    "data.prepare",
    "dataset.create",
    "dataset.check",
    "factor.evaluate",
    "strategy.run",
    "backtest.fixed",
)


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
    readable_results: bool = False,
    scope: RunIndexScope | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    if not active:
        raise ExecutionForbiddenError("当前用户不可查询执行请求。")
    statement = select(ProgramRunRecord).where(ProgramRunRecord.owner_user_id == owner)
    position = parse_cursor(before)
    runner = ProgramRunRecord.snapshot["runner"]["name"].as_string()
    if scope is not None:
        statement = statement.where(runner.in_(CORE_OPERATIONS))
    if scope == "attention":
        successor = aliased(ProgramRunRecord)
        handed_off = (
            select(successor.id)
            .where(
                successor.owner_user_id == owner,
                successor.snapshot["retry_of_run_id"].as_string() == ProgramRunRecord.id,
            )
            .exists()
        )
        statement = statement.where(
            ProgramRunRecord.status == ProgramRunStatus.FAILED.value, ~handed_off
        )
    if status:
        statement = statement.where(ProgramRunRecord.status == status)
    if readable_results:
        statement = statement.where(ProgramRunRecord.status == ProgramRunStatus.SUCCEEDED.value)
    if operation:
        statement = statement.where(runner == operation)
    if query is not None:
        term = query.strip().lower()
        if scope != "search" or not term:
            raise ValueError("请输入有效的运行检索词。")
        frozen = (
            type_coerce(ProgramRunRecord.input_json, JSON)
            if db.get_bind().dialect.name == "sqlite"
            else cast(ProgramRunRecord.input_json, JSON)
        )
        names = (
            runner,
            frozen["factor"].as_string(),
            frozen["strategy_name"].as_string(),
            frozen[("snapshot", "receipt", "package", "name")].as_string(),
            frozen[("snapshot", "receipt", "package", "title")].as_string(),
        )
        statement = statement.where(
            or_(
                ProgramRunRecord.id.startswith(term, autoescape=True),
                *(func.lower(name).contains(term, autoescape=True) for name in names),
            )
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
    items = []
    for row in visible:
        record = decode(row)
        if readable_results and record.result_reference is None:
            continue
        if readable_results or scope is not None:
            try:
                require_run_result_access(db, record)
                if scope is not None:
                    if record.run.runner.name == "data.prepare":
                        validate_preparation_source(db, record)
                    elif record.run.runner.name in {"dataset.create", "dataset.check"}:
                        validate_dataset_sources(db, record)
            except (ExecutionForbiddenError, CatalogAccessError, ValueError):
                continue
        items.append(
            summary(record, now, include_strategy_name=readable_results or scope is not None)
        )
    return {
        "items": items,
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
