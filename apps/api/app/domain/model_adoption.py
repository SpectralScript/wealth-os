"""策略版本的人工模型决定与固定技术引用。"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.strategy_versions import Hash

ModelAction = Literal["adopt", "pause", "retire", "rollback"]
ModelUseState = Literal["active", "paused", "retired"]


class AdoptionFields(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelResultReference(AdoptionFields):
    artifact_hash: Hash
    manifest_hash: Hash
    byte_count: Annotated[int, Field(strict=True, gt=0, le=32768)]
    kind: Literal["diagnostics"]
    media_type: Literal["application/json"]
    locator: Annotated[
        str, StringConstraints(pattern=r"^file:artifacts/sha256/[a-f0-9]{2}/[a-f0-9]{64}\.json$")
    ]


class StrategyModelBinding(AdoptionFields):
    decision_id: UUID
    adoption_id: UUID
    comparison_id: UUID
    side: Literal["baseline", "candidate"]
    validation_run_id: UUID
    validation_artifact_hash: Hash
    baseline_run_id: UUID
    baseline_reference: ModelResultReference
    source_identity: Hash
    source_dataset_id: Hash
    model_hash: Hash
    prediction_hash: Hash
    reliability_status: Literal["insufficient_evidence"]


class ModelDecisionCommand(AdoptionFields):
    action: ModelAction
    expected_revision: Annotated[int, Field(strict=True, ge=0)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    comparison_id: UUID | None = None
    side: Literal["baseline", "candidate"] | None = None
    target_adoption_id: UUID | None = None

    @model_validator(mode="after")
    def explicit_target(self) -> "ModelDecisionCommand":
        if self.action == "adopt":
            valid = (
                self.comparison_id is not None
                and self.side is not None
                and self.target_adoption_id is None
            )
        elif self.action == "rollback":
            valid = (
                self.comparison_id is None
                and self.side is None
                and self.target_adoption_id is not None
            )
        else:
            valid = (
                self.comparison_id is None and self.side is None and self.target_adoption_id is None
            )
        if not valid:
            raise ValueError("采用须选择比较及一侧，回滚须选择确切的历史采用记录。")
        return self


class ModelDecisionRead(AdoptionFields):
    id: UUID
    revision: int
    action: ModelAction
    status: ModelUseState
    reason: str
    binding: StrategyModelBinding
    created_at: datetime


class ModelDecisionPage(AdoptionFields):
    current: ModelDecisionRead | None
    items: list[ModelDecisionRead]
    next_before: int | None
