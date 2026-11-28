"""两次固定回测的证据与人工复核契约。"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.time import ensure_china_timezone
from app.domain.fixed_backtest import Digest
from app.domain.strategy_versions import ParameterValue

ReviewDecision = Literal["adopt", "reject", "watch"]


class StrategyReviewSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_comparison_hash: Digest
    expected_revision: Annotated[int, Field(strict=True, ge=0, le=2_147_483_646)]
    decision: ReviewDecision
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class StrategyReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    comparison_hash: Digest
    decision: ReviewDecision
    reason: str
    revision: int
    updated_at: datetime

    @field_validator("updated_at")
    @classmethod
    def localize_updated_at(cls, value: datetime) -> datetime:
        return ensure_china_timezone(value)


class StrategyComparisonSide(BaseModel):
    run_id: str
    source_run_id: str
    strategy_name: str
    strategy_version: str
    implementation_hash: Digest
    parameters: dict[str, ParameterValue]
    request_hash: Digest
    result_hash: Digest
    artifact_hash: Digest
    manifest_hash: Digest


class StrategyComparisonCondition(BaseModel):
    key: str
    label: str
    baseline: str
    variant: str
    matches: bool


class StrategyComparisonMetrics(BaseModel):
    final_equity: Decimal
    total_return: Decimal
    maximum_drawdown: Decimal
    total_direct_cost: Decimal
    fill_count: int
    blocked_count: int


class StrategyRelativeReturns(BaseModel):
    observations: int
    mean_net_return: Decimal
    mean_baseline_return: Decimal
    mean_excess_return: Decimal


class StrategyComparisonRead(BaseModel):
    baseline: StrategyComparisonSide
    variant: StrategyComparisonSide
    conditions: list[StrategyComparisonCondition]
    comparison_hash: Digest
    comparable: bool
    currency: Literal["CNY"]
    benchmark_status: Literal["not_bound"] = "not_bound"
    baseline_metrics: StrategyComparisonMetrics | None
    variant_metrics: StrategyComparisonMetrics | None
    relative_returns: StrategyRelativeReturns | None = None
    can_review: bool
    review_revision: int
    review: StrategyReviewRead | None
