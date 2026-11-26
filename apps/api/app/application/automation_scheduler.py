"""用计划锁和发生记录协调周期请求，执行仍由 ProgramRun 持有。"""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.application.automation_plans import AutomationPlans
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionNotFoundError,
)
from app.core.time import CHINA_TZ, now_china
from app.domain.automation_plans import (
    AutomationOccurrencePage,
    AutomationOccurrenceRead,
    AutomationPlanRead,
    first_review,
    next_review,
    review_window,
)
from app.domain.program_run import (
    IdempotencyConflictError,
    ProgramRunStatus,
    ProgramRunTransitionError,
)
from app.domain.strategy_applications import StrategyApplicationConflict, StrategyPreflight
from app.models.automation_plan import AutomationOccurrence, AutomationPlan
from app.models.program_run import ProgramRunRecord
from app.services.auth import write_audit

log = logging.getLogger(__name__)
PAGE_SIZE = 20
TICK_LIMIT = 4
WAIT = timedelta(seconds=30)

StageRun = Callable[[AutomationPlans, AutomationPlanRead, StrategyPreflight, str, datetime], str]


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def read_occurrence(row: AutomationOccurrence) -> AutomationOccurrenceRead:
    return AutomationOccurrenceRead.model_validate(
        {
            "id": row.id,
            "plan_revision": row.plan_revision,
            "scheduled_date": row.scheduled_date,
            "scheduled_at": utc(row.scheduled_at),
            "deadline_at": utc(row.deadline_at),
            "observed_at": utc(row.observed_at),
            "phase": row.phase,
            "outcome": row.outcome,
            "message": row.message,
            "calendar_query_hash": row.calendar_query_hash,
            "missed_at": utc(row.missed_at) if row.missed_at else None,
            "missed_outcome": row.missed_outcome,
            "submitted_at": utc(row.submitted_at) if row.submitted_at else None,
            "execution_revision": row.execution_revision,
            "mode": row.mode,
            "run_id": row.run_id,
        }
    )


def _due(at: datetime) -> Any:
    return AutomationPlan.enabled.is_(True) & or_(
        AutomationPlan.next_review_at.is_(None), AutomationPlan.next_review_at <= utc(at)
    )


def _lock(
    db: Session, identifier: str, *, owner: str | None = None, due: datetime | None = None
) -> AutomationPlan | None:
    where = [AutomationPlan.id == identifier]
    if owner is not None:
        where.append(AutomationPlan.owner_user_id == owner)
    if due is not None:
        where.append(_due(due))
    if db.get_bind().dialect.name == "sqlite":
        # SQLite 在第一次写入时串行化写事务，避免先读后升级锁造成竞争。
        if (
            db.scalar(
                update(AutomationPlan)
                .where(*where)
                .values(id=AutomationPlan.id)
                .returning(AutomationPlan.id)
            )
            is None
        ):
            return None
    return db.scalar(
        select(AutomationPlan).where(*where).with_for_update(skip_locked=due is not None)
    )


def _busy(db: Session, row: AutomationPlan) -> bool:
    return (
        db.scalar(
            select(ProgramRunRecord.id)
            .where(
                ProgramRunRecord.owner_user_id == row.owner_user_id,
                ProgramRunRecord.snapshot["automation_plan_ref"].as_string() == row.id,
                ProgramRunRecord.status.in_(
                    [ProgramRunStatus.QUEUED.value, ProgramRunStatus.RUNNING.value]
                ),
            )
            .limit(1)
        )
        is not None
    )


def check_automation_retry_slot(db: Session, plan_id: str, owner: str, key: str) -> None:
    plan = _lock(db, plan_id, owner=owner)
    if plan is None:
        raise ProgramRunTransitionError("原运行的计划已不可引用。")
    existing = db.scalar(
        select(ProgramRunRecord.id).where(
            ProgramRunRecord.owner_user_id == owner, ProgramRunRecord.idempotency_key == key
        )
    )
    if existing is None and _busy(db, plan):
        raise ProgramRunTransitionError("该计划已有排队或执行中的运行。")


class _WindowClosed(RuntimeError):
    pass


class AutomationScheduler:
    def __init__(
        self,
        sessions: Callable[[], Session],
        plans_for: Callable[[Session, str], AutomationPlans],
        stage_run: StageRun,
        clock: Callable[[], datetime] = now_china,
    ) -> None:
        self.sessions, self.plans_for, self.stage_run, self.clock = (
            sessions,
            plans_for,
            stage_run,
            clock,
        )

    def list_occurrences(
        self, service: AutomationPlans, plan_id: UUID, before: date | None
    ) -> AutomationOccurrencePage:
        plan = service._row(plan_id)
        statement = select(AutomationOccurrence).where(AutomationOccurrence.plan_id == plan.id)
        if before is not None:
            statement = statement.where(AutomationOccurrence.scheduled_date < before)
        rows = service.db.scalars(
            statement.order_by(AutomationOccurrence.scheduled_date.desc()).limit(PAGE_SIZE + 1)
        ).all()
        return AutomationOccurrencePage(
            items=[read_occurrence(row) for row in rows[:PAGE_SIZE]],
            next_before=rows[PAGE_SIZE - 1].scheduled_date if len(rows) > PAGE_SIZE else None,
        )

    def tick(self) -> int:
        with self.sessions() as db:
            due = db.scalars(
                select(AutomationPlan.id)
                .where(_due(self.clock()))
                .order_by(AutomationPlan.next_review_at.asc().nulls_first(), AutomationPlan.id)
                .limit(TICK_LIMIT)
            ).all()
        processed = 0
        for identifier in due:
            try:
                with self.sessions() as db, db.begin():
                    row = _lock(db, identifier, due=self.clock())
                    if row is not None:
                        self._process(db, row, self.clock())
                        processed += 1
            except Exception:
                log.exception("运行计划 %s 的本次扫描失败，事务已回滚。", identifier)
        return processed

    def _process(self, db: Session, row: AutomationPlan, at: datetime) -> None:
        plan = AutomationPlans._read(row)
        if row.next_review_at is None:
            # 已启用的 S01 计划从首次看到的窗口接续。
            row.next_review_at = utc(first_review(plan.spec, at))
            if row.next_review_at > at:
                return
        day = utc(row.next_review_at).astimezone(CHINA_TZ).date()
        start, deadline = review_window(plan.spec, day)
        event = db.scalar(
            select(AutomationOccurrence).where(
                AutomationOccurrence.plan_id == row.id, AutomationOccurrence.scheduled_date == day
            )
        )
        if event is not None and event.phase != "waiting":
            row.next_review_at = utc(next_review(plan.spec, day))
            return
        if event is None:
            event = AutomationOccurrence(
                id=str(uuid4()),
                plan_id=row.id,
                plan_revision=plan.revision,
                scheduled_date=day,
                scheduled_at=utc(start),
                deadline_at=utc(deadline),
                observed_at=utc(at),
                phase="waiting",
                outcome="before_window",
                message="等待检查。",
            )
            db.add(event)
        prior = event.outcome
        outcome: str
        try:
            service = self.plans_for(db, row.owner_user_id)
            check, checked = service.evaluate(plan, day, at, mode="scheduled")
            outcome, message = check.outcome, check.message
            event.calendar_query_hash = check.calendar_query_hash
            if checked is not None:
                if _busy(db, row):
                    self._reason(event, "plan_busy", "该计划已有排队或执行中的运行。", at)
                    self._advance(row, plan, event, deadline, prior)
                    return
                self._submit(db, service, plan, event, checked, mode="scheduled")
                row.next_review_at = utc(next_review(plan.spec, day))
                return
        except ExecutionForbiddenError as error:
            outcome, message = "owner_unavailable", str(error)
        except (ExecutionEnvironmentError, IdempotencyConflictError) as error:
            outcome, message = "dispatch_unavailable", str(error)
        except _WindowClosed:
            outcome, message = "deadline_passed", "核验结束时已达到截止时间。"

        self._reason(event, outcome, message, self.clock())
        self._advance(row, plan, event, deadline, prior)

    @staticmethod
    def _reason(event: AutomationOccurrence, outcome: str, message: str, at: datetime) -> None:
        event.observed_at, event.outcome, event.message = utc(at), outcome, message[:500]

    @staticmethod
    def _advance(
        row: AutomationPlan,
        plan: AutomationPlanRead,
        event: AutomationOccurrence,
        deadline: datetime,
        prior: str,
    ) -> None:
        if event.outcome == "market_closed":
            event.phase = "skipped"
        elif event.observed_at >= deadline:
            event.phase = "missed"
            event.missed_at = event.observed_at
            event.missed_outcome = (
                prior
                if event.outcome == "deadline_passed" and prior != "before_window"
                else event.outcome
            )
        row.next_review_at = utc(
            min(deadline, event.observed_at + WAIT)
            if event.phase == "waiting"
            else next_review(plan.spec, event.scheduled_date)
        )

    def _submit(
        self,
        db: Session,
        service: AutomationPlans,
        plan: AutomationPlanRead,
        event: AutomationOccurrence,
        checked: StrategyPreflight,
        *,
        mode: Literal["scheduled", "backfill"],
    ) -> None:
        with db.begin_nested():
            at = self.clock()
            deadline = utc(event.deadline_at)
            if mode == "scheduled" and at >= deadline:
                raise _WindowClosed
            run_id = self.stage_run(service, plan, checked, event.id, at)
            registered_at = self.clock()
            if mode == "scheduled" and registered_at >= deadline:
                raise _WindowClosed
            event.phase = "submitted"
            self._reason(event, "ready", "计算请求已登记，等待平台派发。", registered_at)
            event.submitted_at, event.execution_revision = utc(registered_at), plan.revision
            event.mode, event.run_id = mode, run_id

    def backfill(
        self, service: AutomationPlans, plan_id: UUID, occurrence_id: UUID
    ) -> AutomationOccurrenceRead:
        service._require_editor()
        db = service.db
        row = _lock(db, str(plan_id), owner=service.owner)
        if row is None:
            raise ExecutionNotFoundError("未找到该运行计划。")
        plan = service._read(row)
        event = db.scalar(
            select(AutomationOccurrence).where(
                AutomationOccurrence.plan_id == row.id,
                AutomationOccurrence.id == str(occurrence_id),
            )
        )
        if event is None:
            raise ExecutionNotFoundError("未找到该计划的触发记录。")
        if event.phase == "submitted" and event.mode == "backfill":
            return read_occurrence(event)
        if not plan.enabled or event.phase != "missed":
            raise StrategyApplicationConflict("只有启用计划的错过记录可以补跑。")
        if _busy(db, row):
            raise StrategyApplicationConflict("该计划已有排队或执行中的运行。")
        check, checked = service.evaluate(plan, event.scheduled_date, self.clock(), mode="backfill")
        if checked is None:
            raise StrategyApplicationConflict(check.message)
        event.calendar_query_hash = check.calendar_query_hash
        self._submit(db, service, plan, event, checked, mode="backfill")
        write_audit(
            db,
            "automation_occurrence.backfilled",
            "AutomationOccurrence",
            "已人工登记计划补跑。",
            service.owner,
            event.id,
            {
                "run_id": event.run_id,
                "scheduled_date": event.scheduled_date.isoformat(),
                "execution_revision": plan.revision,
            },
        )
        result = read_occurrence(event)
        db.commit()
        return result
