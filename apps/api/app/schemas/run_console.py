"""控制台只读 DTO：不暴露租约、原始审计详情或宿主路径。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.domain.program_run import ProgramAttemptStatus, ProgramRunStatus


class ExecutionEnvironmentRead(BaseModel):
    operation: Literal[
        "risk.calculate",
        "portfolio.adjust",
        "data.prepare",
        "dataset.create",
        "dataset.check",
        "factor.evaluate",
        "strategy.run",
        "backtest.fixed",
        "model.baseline",
        "model.validate",
    ] = "risk.calculate"
    profile_id: str
    execution_environment_id: str
    wealth_quant_version: str
    python: str
    platform: str
    dependency_mode: Literal["source", "historical_wheel"] = "historical_wheel"
    source_commit: str | None = None
    source_tree_sha256: str | None = None
    dependency_lock_sha256: str | None = None
    wheel_sha256: str | None = None
    dispatch_enabled: bool
    execution_enabled: bool
    result_storage_available: bool


class FactorRunSummary(BaseModel):
    factor: str
    horizon: Literal[1, 5]
    direction: Literal[-1, 1]


class FixedStrategyRunSummary(BaseModel):
    name: str
    version: str


class RunConsoleSummary(BaseModel):
    run_id: str
    operation: str
    factor_evaluation: FactorRunSummary | None = None
    fixed_strategy: FixedStrategyRunSummary | None = None
    status: ProgramRunStatus
    phase: Literal[
        "queued", "retry_wait", "executing", "cancelling", "succeeded", "failed", "cancelled"
    ]
    attempt_number: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None
    queue_ms: int
    execution_ms: int
    retry_not_before: datetime | None
    persist_result: bool
    has_result: bool
    retry_of_run_id: str | None
    failure_code: str | None
    can_cancel: bool
    can_retry: bool
    lock_version: int


class RunConsolePage(BaseModel):
    items: list[RunConsoleSummary]
    next_cursor: str | None
    sampled_at: datetime


class RunConsoleAttempt(BaseModel):
    number: int
    status: ProgramAttemptStatus
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    retry_not_before: datetime | None
    failure_code: str | None


class RunConsoleEnvironment(BaseModel):
    profile_id: str
    execution_environment_id: str
    wealth_quant_version: str
    python: str
    platform: str
    dependency_mode: Literal["source", "historical_wheel"] = "historical_wheel"
    source_commit: str | None = None
    source_tree_sha256: str | None = None
    dependency_lock_sha256: str | None = None
    wheel_sha256: str | None = None


class RunConsoleDetail(BaseModel):
    summary: RunConsoleSummary
    sampled_at: datetime
    environment: RunConsoleEnvironment
    input_snapshot: dict[str, Any]
    fingerprint: str
    configuration_hash: str
    environment_hash: str
    recovery_attempts: int
    projection_version: int
    attempts: list[RunConsoleAttempt]
    result_projection: dict[str, Any] | None
    result_reference: dict[str, Any] | None


class RunConsoleEvent(BaseModel):
    event_id: str
    occurred_at: datetime
    code: str
    message: str
    attempt_number: int | None


class RunConsoleEvents(BaseModel):
    items: list[RunConsoleEvent]
    next_cursor: str | None
