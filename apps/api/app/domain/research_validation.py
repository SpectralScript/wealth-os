"""研究证据层次及样本外、前向验证的冻结区间。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import ResearchReturnDistribution
from app.domain.strategy_versions import Hash, Identifier, ParameterValue

ResearchEvidenceLevel = Literal[
    "market_observation", "factor_study", "strategy_backtest", "out_of_sample_forward"
]
ResearchEvidenceFilter = ResearchEvidenceLevel | Literal["unclassified"]
ValidationMode = Literal["out_of_sample", "forward"]


class ResearchValidationPlan(FixedFields):
    mode: ValidationMode
    strategy_version_id: UUID
    training_end: date | None = None
    start: date
    end: date
    benchmark: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    parameter_overrides: dict[Identifier, ParameterValue] = Field(
        default_factory=dict, max_length=24
    )

    @model_validator(mode="after")
    def check_period(self) -> "ResearchValidationPlan":
        if self.start >= self.end:
            raise ValueError("验证期的结束日须晚于起始日，且不计入验证期。")
        if self.mode == "out_of_sample" and (
            self.training_end is None or self.training_end >= self.start
        ):
            raise ValueError("样本外验证的训练截止日须早于验证起始日。")
        if self.mode == "forward" and self.training_end is not None:
            raise ValueError("前向验证按冻结时间核对，请留空训练截止日。")
        return self


class FrozenResearchValidation(ResearchValidationPlan):
    artifact_id: Hash
    parameters_hash: Hash


class ResearchBacktestTrace(FixedFields):
    strategy_version_id: UUID
    strategy_artifact_id: Hash
    parameters_hash: Hash
    market_policy: Literal["synthetic_sse_main_v1", "archived_sse_main_v1"]
    start: date
    end: date
    strategy_run_created_at: AwareDatetime
    strategy_run_finished_at: AwareDatetime
    signal_generated_at: AwareDatetime
    first_session_open_at: AwareDatetime
    asset_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    initial_cash: str | None = Field(default=None, exclude_if=lambda value: value is None)
    daily_certification: dict[date, tuple[Decimal, Decimal, Decimal, Decimal, int, int]] = Field(
        default_factory=dict, exclude=True
    )
    closed_trades: tuple[tuple[date, date, Decimal, Decimal], ...] = Field(default=(), exclude=True)
    distribution: ResearchReturnDistribution | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


def matches_frozen_validation(
    plan: FrozenResearchValidation, registered_at: datetime, trace: ResearchBacktestTrace
) -> bool:
    """核对现有回测事实、冻结区间及原信号运行的时间边界。"""
    if (
        trace.market_policy != "archived_sse_main_v1"
        or trace.strategy_version_id != plan.strategy_version_id
        or trace.strategy_artifact_id != plan.artifact_id
        or trace.parameters_hash != plan.parameters_hash
        or (trace.start, trace.end) != (plan.start, plan.end)
        or trace.strategy_run_created_at < registered_at
        or trace.signal_generated_at >= trace.first_session_open_at
        or trace.signal_generated_at > trace.strategy_run_finished_at
    ):
        return False
    return plan.mode == "out_of_sample" or (
        registered_at <= trace.signal_generated_at <= trace.strategy_run_finished_at
        and trace.strategy_run_finished_at < trace.first_session_open_at
    )
