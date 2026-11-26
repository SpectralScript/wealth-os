"""固定策略的周期计算政策与只读预检回执。"""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.time import CHINA_TZ
from app.domain.strategy_applications import FixedFields, StrategyExecutionPlan, Timestamp
from app.domain.strategy_versions import Hash

Clock = Annotated[str, StringConstraints(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
Revision = Annotated[int, Field(strict=True, ge=1, le=2_147_483_646)]
Outcome = Literal[
    "disabled",
    "off_schedule",
    "before_window",
    "deadline_passed",
    "calendar_unavailable",
    "market_closed",
    "environment_unavailable",
    "data_stale",
    "input_not_ready",
    "ready",
]


class AutomationBudget(FixedFields):
    wall_seconds: Annotated[int, Field(strict=True, ge=1, le=3600)]
    memory_mb: Annotated[int, Field(strict=True, ge=1, le=16384)]


class AutomationPlanSpec(FixedFields):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    application_id: UUID
    calendar_reference_id: UUID
    calendar_version_id: Hash
    calendar_id: Literal["sse_a_share", "szse_a_share"]
    timezone: Literal["Asia/Shanghai"] = "Asia/Shanghai"
    frequency: Literal["trading_daily", "weekly"]
    weekday: Annotated[int, Field(strict=True, ge=1, le=5)] | None = None
    scheduled_time: Clock
    deadline: Clock
    input_policy: Literal["fixed_require_previous_session"] = "fixed_require_previous_session"
    profile_id: Hash
    budget: AutomationBudget

    @model_validator(mode="after")
    def validate_schedule(self) -> "AutomationPlanSpec":
        if (self.frequency == "weekly") != (self.weekday is not None):
            raise ValueError("仅每周计划需要指定周一至周五中的一天。")
        if self.scheduled_time >= self.deadline:
            raise ValueError("截止时间须晚于同日的计划时刻。")
        return self


class AutomationPlanRead(FixedFields):
    id: UUID
    spec: AutomationPlanSpec
    spec_hash: Hash
    strategy_version_id: UUID
    application_hash: Hash
    enabled: bool
    revision: int
    created_at: datetime


class AutomationPlanPage(FixedFields):
    items: list[AutomationPlanRead]
    next_cursor: UUID | None


class AutomationAvailability(FixedFields):
    revision: Revision
    enabled: bool


class AutomationPreviewRequest(FixedFields):
    at: Timestamp


class AutomationCalculationRequest(FixedFields):
    plan_id: UUID
    revision: int
    profile_id: Hash
    strategy_plan: StrategyExecutionPlan
    snapshot_hash: Hash


class AutomationPreview(FixedFields):
    at: Timestamp
    scheduled_at: Timestamp
    deadline_at: Timestamp
    outcome: Outcome
    message: str
    calendar_query_hash: Hash | None = None
    request: AutomationCalculationRequest | None = None


class AutomationOccurrenceRead(FixedFields):
    id: UUID
    plan_revision: int
    scheduled_date: date
    scheduled_at: Timestamp
    deadline_at: Timestamp
    observed_at: Timestamp
    phase: Literal["waiting", "skipped", "missed", "submitted"]
    outcome: str
    message: str
    calendar_query_hash: Hash | None
    missed_at: Timestamp | None
    missed_outcome: str | None
    submitted_at: Timestamp | None
    execution_revision: int | None
    mode: Literal["scheduled", "backfill"] | None
    run_id: UUID | None


class AutomationOccurrencePage(FixedFields):
    items: list[AutomationOccurrenceRead]
    next_before: date | None


class AutomationNotice(FixedFields):
    id: str
    kind: Literal[
        "data_stale", "input_not_ready", "missed", "consecutive_failures", "result_unavailable"
    ]
    reason_code: str
    message: str
    occurred_at: Timestamp
    occurrence_id: UUID
    scheduled_date: date
    run_id: UUID | None = None


class AutomationTiming(FixedFields):
    run_id: UUID
    scheduled_date: date
    mode: Literal["scheduled", "backfill"]
    trigger_delay_ms: int
    queue_ms: int
    execution_ms: int


class AutomationNotices(FixedFields):
    items: list[AutomationNotice]
    latest_timing: AutomationTiming | None = None


def review_window(spec: AutomationPlanSpec, day: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day, time.fromisoformat(spec.scheduled_time), CHINA_TZ),
        datetime.combine(day, time.fromisoformat(spec.deadline), CHINA_TZ),
    )


def first_review(spec: AutomationPlanSpec, at: datetime) -> datetime:
    local = at.astimezone(CHINA_TZ)
    day = local.date()
    start, deadline = review_window(spec, day)
    if (spec.weekday is None or spec.weekday == day.isoweekday()) and local < deadline:
        return max(local, start)
    return next_review(spec, day)


def next_review(spec: AutomationPlanSpec, day: date) -> datetime:
    distance = 1 if spec.weekday is None else ((spec.weekday - day.isoweekday()) % 7 or 7)
    return review_window(spec, day + timedelta(days=distance))[0]
