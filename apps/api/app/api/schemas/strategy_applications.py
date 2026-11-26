"""执行申请的 HTTP 输入和读取投影。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from app.domain.program_run import ProgramRunStatus
from app.domain.strategy_applications import FixedFields, StrategyExecutionPlan, StrategyPreflight
from app.domain.strategy_versions import Hash


class StrategyApplicationCreate(FixedFields):
    plan: StrategyExecutionPlan
    expected_snapshot_hash: Hash


class StrategyApplicationRead(StrategyPreflight):
    id: UUID
    created_at: datetime
    status: Literal["submitted"]
    reused: bool


class StrategyApplicationSummary(FixedFields):
    id: UUID
    strategy_version_id: UUID
    snapshot_hash: Hash
    created_at: datetime


class StrategyApplicationPage(FixedFields):
    items: list[StrategyApplicationSummary]
    next_cursor: UUID | None


class StrategyDatasetOption(FixedFields):
    id: UUID
    name: str
    dataset_id: Hash


class StrategyDatasetOptions(FixedFields):
    items: list[StrategyDatasetOption]
    next_cursor: UUID | None


class StrategyDispatchCreate(FixedFields):
    expected_snapshot_hash: Hash


class StrategyDispatchRead(FixedFields):
    run_id: UUID
    status: ProgramRunStatus
    reused: bool
