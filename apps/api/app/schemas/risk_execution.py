"""宿主风险运行的提交与查询 DTO。"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StringConstraints

from app.domain.risk_execution import ExecutionSubmission, freeze_risk_input
from app.schemas.program_run import ProgramRunRead

Asset = Annotated[str, StringConstraints(min_length=1, max_length=80)]
Row = Annotated[dict[Asset, StrictFloat], Field(min_length=1, max_length=64)]


class RiskExecutionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["risk.calculate"]
    environment_profile_id: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    persist_result: bool = Field(default=False, strict=True)
    covariance: dict[Asset, Row] = Field(min_length=1, max_length=64)
    weights: Row
    annualization_factor: int = Field(default=252, strict=True, ge=1, le=366)

    def to_domain(self, key: str) -> ExecutionSubmission:
        return ExecutionSubmission(
            freeze_risk_input(self.covariance, self.weights, self.annualization_factor),
            self.environment_profile_id,
            key,
            self.persist_result,
        )


class RiskExecutionRead(BaseModel):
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
    dispatch_status: Literal["not_dispatched", "pending", "published"] = "not_dispatched"
    persist_result: bool = False
    result_reference: dict[str, Any] | None = None
    recovery_attempts: int = 0
    projection_version: int = 0
    result_projection: dict[str, Any] | None = None
    reused: bool = False
    run: ProgramRunRead
    input_snapshot: dict[str, Any]
    environment_snapshot: dict[str, Any]


class CancelExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
    reason: str = Field(min_length=1, max_length=500)
    expected_version: int = Field(strict=True, ge=1)


class RecoveryExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(strict=True, ge=1)
