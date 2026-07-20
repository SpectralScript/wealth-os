from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrategyVersionRead(BaseModel):
    id: str
    strategy_id: str
    version: str
    parameters: dict[str, Any]
    description: str | None
    language: str
    source_code: str | None
    runtime: str
    data_items: list[str]
    is_active: bool
    lifecycle_status: Literal["active", "paused", "retired"] = "active"
    lifecycle_version: int = 0
    lifecycle_reason: str | None = None
    lifecycle_updated_at: datetime | None = None
    health_status: Literal["unknown", "healthy", "attention", "blocked"] = "unknown"
    health_policy_version: str = "personal-strategy-health-v1"
    health_findings: list[dict[str, Any]] = Field(default_factory=list)
    health_checked_at: datetime | None = None
    promotion_status: Literal["not_promoted", "promoted", "revoked"] = "not_promoted"
    promotion_id: str | None = None
    exploration_research_run_id: str | None = None
    validation_research_run_id: str | None = None
    promotion_policy_version: str | None = None
    promoted_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PythonStrategyCreateRequest(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    version: str = Field(default="v1", min_length=1)
    source_code: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    data_items: list[str] = Field(default_factory=lambda: ["cn_a_daily_bars"], min_length=1)


class StrategyVersionLifecycleUpdate(BaseModel):
    target_status: Literal["active", "paused", "retired"]
    reason: str = Field(min_length=5, max_length=1000)
    expected_version: int = Field(ge=0)


class StrategyHealthCheckRead(BaseModel):
    id: str
    scan_run_id: str | None
    strategy_version_id: str
    policy_version: str
    trigger: Literal[
        "scheduled",
        "manual",
        "lifecycle_resume",
        "live_admission",
        "order_submission",
        "system",
    ]
    status: Literal["healthy", "attention", "blocked"]
    findings: list[dict[str, Any]]
    lifecycle_status_before: Literal["active", "paused", "retired"]
    lifecycle_status_after: Literal["active", "paused", "retired"]
    lifecycle_version: int
    auto_action: Literal["none", "review_required", "paused"]
    checked_on: date
    checked_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StrategyVersionPromotionCreate(BaseModel):
    exploration_research_run_id: str = Field(min_length=36, max_length=36)
    strategy_code: str = Field(min_length=1, max_length=80)
    strategy_name: str = Field(min_length=1, max_length=160)
    version: str = Field(min_length=1, max_length=40)
    note: str = Field(min_length=5, max_length=2000)


class StrategyVersionPromotionRead(BaseModel):
    id: str
    owner_user_id: str
    strategy_version_id: str
    exploration_research_run_id: str
    validation_research_run_id: str
    validation_review_version: int
    status: str
    policy_version: str
    code_hash: str
    evidence: dict[str, Any]
    promoted_at: datetime
    promoted_by_user_id: str
    revoked_at: datetime | None
    revocation_reason: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StrategyRead(BaseModel):
    id: str
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    current_version: StrategyVersionRead | None


class SignalRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_run_id: str
    strategy_code: str
    strategy_version: str
    market: str
    symbol: str
    signal_date: date
    signal_type: str
    direction: str
    confidence: Decimal
    status: str
    reason: str
    expires_at: datetime | None
    details: dict[str, Any]
    created_at: datetime


class StrategyRunRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_code: str
    strategy_version: str
    run_type: str
    status: str
    universe: dict[str, Any]
    start_date: date | None
    end_date: date | None
    started_at: datetime
    finished_at: datetime | None
    message: str | None
    created_at: datetime
