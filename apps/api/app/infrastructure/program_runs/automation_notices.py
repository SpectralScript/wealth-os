"""从周期触发与宿主运行事实投影本人站内通知。"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import aliased

from app.application.automation_plans import AutomationPlans
from app.application.automation_scheduler import PAGE_SIZE, read_occurrence, utc
from app.application.program_run_console import failure_code, summary
from app.application.program_runs import ExecutionForbiddenError, ExecutionRecord
from app.domain.automation_plans import AutomationNotice, AutomationNotices, AutomationTiming
from app.domain.program_run import ProgramRunStatus
from app.domain.strategy_runs import NATIVE_LIMIT, OPERATION
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.repository import decode
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
    result_projection,
)
from app.infrastructure.program_runs.strategy import require_strategy_access
from app.models.automation_plan import AutomationOccurrence
from app.models.program_run import ProgramRunRecord

FAILURE_THRESHOLD = 2
INPUT_REASONS = {
    "data_stale": "固定 Dataset 已过期。请准备覆盖上一交易日的版本，并登记新的固定申请。",
    "input_not_ready": "固定输入尚未就绪。请核对数据授权、就绪报告和固定申请。",
}
MISSED_REASONS = {
    "deadline_passed": "到达截止时间。",
    "data_stale": "固定 Dataset 已过期。",
    "input_not_ready": "固定输入尚未就绪。",
    "calendar_unavailable": "当时可知的交易日历证据不足。",
    "environment_unavailable": "执行配置不可用。",
    "dispatch_unavailable": "派发不可用。",
    "plan_busy": "该计划已有运行进行中。",
    "owner_unavailable": "计划账号的权限不可用。",
}


def notices(
    service: AutomationPlans,
    plan_id: UUID,
    results: ManagedResults,
    now: datetime,
) -> AutomationNotices:
    plan = service._row(plan_id)
    original = aliased(ProgramRunRecord)
    # 终态重试保留原 correlation_id，单次触发只取最近的运行，attempt 不重复计数。
    latest_id = (
        select(ProgramRunRecord.id)
        .where(
            ProgramRunRecord.owner_user_id == service.owner,
            ProgramRunRecord.snapshot["automation_plan_ref"].as_string() == plan.id,
            ProgramRunRecord.snapshot["correlation_id"].as_string()
            == original.snapshot["correlation_id"].as_string(),
        )
        .order_by(ProgramRunRecord.created_at.desc(), ProgramRunRecord.id.desc())
        .limit(1)
        .correlate(original)
        .scalar_subquery()
    )
    rows = service.db.execute(
        select(AutomationOccurrence, ProgramRunRecord)
        .outerjoin(
            original,
            and_(
                original.id == AutomationOccurrence.run_id, original.owner_user_id == service.owner
            ),
        )
        .outerjoin(ProgramRunRecord, ProgramRunRecord.id == latest_id)
        .where(AutomationOccurrence.plan_id == plan.id)
        .order_by(AutomationOccurrence.scheduled_date.desc())
        .limit(PAGE_SIZE)
    ).all()

    items: list[AutomationNotice] = []
    runs: list[tuple[AutomationOccurrence, ExecutionRecord]] = []
    for event, row in rows:
        if row is not None:
            record = decode(row)
            if record.run.runner.name == OPERATION:
                runs.append((event, record))
        # 已补跑的错过仍保存在触发历史，站内处理列表只保留尚待处置的事实。
        if event.phase == "missed":
            cause = event.missed_outcome or event.outcome
            reason = MISSED_REASONS.get(cause, "截止前未登记运行。")
            items.append(
                AutomationNotice(
                    id=f"missed:{event.id}",
                    kind="missed",
                    reason_code=cause,
                    message=f"未能在时窗内登记。{reason}",
                    occurred_at=utc(event.missed_at or event.observed_at),
                    occurrence_id=UUID(event.id),
                    scheduled_date=event.scheduled_date,
                )
            )
        if event.phase in {"waiting", "missed"}:
            input_reason = event.missed_outcome if event.phase == "missed" else event.outcome
            if input_reason in ("data_stale", "input_not_ready"):
                items.append(
                    AutomationNotice(
                        id=f"{input_reason}:{event.id}",
                        kind=input_reason,
                        reason_code=input_reason,
                        message=INPUT_REASONS[input_reason],
                        occurred_at=utc(event.missed_at or event.observed_at),
                        occurrence_id=UUID(event.id),
                        scheduled_date=event.scheduled_date,
                    )
                )

    if not runs:
        return AutomationNotices(items=items)
    event, record = runs[0]
    streak = 0
    for _, previous in runs:
        if previous.run.status != ProgramRunStatus.FAILED:
            break
        streak += 1
    if streak >= FAILURE_THRESHOLD:
        items.append(
            AutomationNotice(
                id=f"consecutive_failures:{event.id}",
                kind="consecutive_failures",
                reason_code=failure_code(record.run.failures[-1].code) or "execution_failed",
                message=f"最近连续 {streak} 次已登记触发执行失败。请查看最近一次运行及恢复动作。",
                occurred_at=record.run.finished_at or record.run.updated_at,
                occurrence_id=UUID(event.id),
                scheduled_date=event.scheduled_date,
                run_id=UUID(record.run.run_id),
            )
        )
    for completed, successful in runs:
        if successful.run.status == ProgramRunStatus.SUCCEEDED:
            issue = _result_issue(service, results, successful)
            if issue is not None:
                code, message = issue
                items.append(
                    AutomationNotice(
                        id=f"result_unavailable:{successful.run.run_id}",
                        kind="result_unavailable",
                        reason_code=code,
                        message=message,
                        occurred_at=now,
                        occurrence_id=UUID(completed.id),
                        scheduled_date=completed.scheduled_date,
                        run_id=UUID(successful.run.run_id),
                    )
                )
            break

    timing = None
    occurrence = read_occurrence(event)
    if occurrence.submitted_at is not None and occurrence.mode is not None:
        totals = summary(record, now)
        timing = AutomationTiming(
            run_id=UUID(record.run.run_id),
            scheduled_date=event.scheduled_date,
            mode=occurrence.mode,
            trigger_delay_ms=max(
                0, int((occurrence.submitted_at - occurrence.scheduled_at).total_seconds() * 1000)
            ),
            queue_ms=totals["queue_ms"],
            execution_ms=totals["execution_ms"],
        )
    return AutomationNotices(
        items=sorted(items, key=lambda item: (item.scheduled_date, item.id), reverse=True),
        latest_timing=timing,
    )


def _result_issue(
    service: AutomationPlans, results: ManagedResults, record: ExecutionRecord
) -> tuple[str, str] | None:
    try:
        require_strategy_access(service.db, record, execute=False)
    except ExecutionForbiddenError:
        return "source_access_unavailable", "结果所依赖的授权已失效，请核对原固定输入的访问权限。"
    if record.result_reference is None:
        return "reference_missing", "运行缺少原生结果引用，请在运行控制台核对保存状态。"
    try:
        raw = results.read(record, max_bytes=NATIVE_LIMIT)
    except (ResultUnavailable, ResultTooLarge, IsolationUnavailable):
        return "artifact_unavailable", "原生结果未通过有界读取，请在运行控制台核验结果及存储。"
    if record.result_projection != result_projection(record, raw):
        return "projection_unavailable", "原生结果可读。请在运行控制台修复结果投影。"
    return None
