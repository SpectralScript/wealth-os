"""模型实验的业务计划和有界技术回执。"""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.execution_identity import content_hash
from app.domain.strategy_applications import DatasetChoice, Seed, Timestamp
from app.domain.strategy_versions import Hash

TRAINING_LABEL = "forward_adjusted_return_1d"
TrainingSessionCount = Annotated[int, Field(strict=True, ge=1, le=252)]
SessionCount = Annotated[int, Field(strict=True, ge=1, le=31)]
GapCount = Annotated[int, Field(strict=True, ge=0, le=10)]


class ExperimentFields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ExperimentWindows(ExperimentFields):
    training_sessions: TrainingSessionCount
    validation_sessions: SessionCount
    test_sessions: SessionCount
    purge_sessions: GapCount
    embargo_sessions: GapCount


class RidgeParameters(ExperimentFields):
    alpha: Annotated[float, Field(strict=True, gt=0)]
    fit_intercept: Annotated[bool, Field(strict=True)]


class ModelExperimentPlan(ExperimentFields):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    objective: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    dataset: DatasetChoice
    label: Annotated[
        str,
        StringConstraints(
            pattern=r"^forward_(adjusted_return|maximum_drawdown)_(1|5|20|60)d$",
        ),
    ]
    prediction_task_id: (
        Annotated[
            str,
            StringConstraints(
                max_length=80,
                pattern=r"^[a-z]+(?:\.[a-z]+)+$",
            ),
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    algorithm: Literal["ridge"]
    parameters: RidgeParameters
    random_seed: Seed
    windows: ExperimentWindows

    @model_validator(mode="after")
    def require_task_for_extended_labels(self) -> "ModelExperimentPlan":
        if self.prediction_task_id is None:
            if self.label != TRAINING_LABEL:
                raise ValueError("请先选择支持该预测标签的分层任务。")
            if self.windows.training_sessions > 31:
                raise ValueError("通用一期基线最多使用 31 个训练会话。")
        return self


class ExperimentPartition(ExperimentFields):
    start: date
    end: date
    sample_count: int


class ModelExperimentReceipt(ExperimentFields):
    dataset_id: Hash
    dataset_snapshot_id: Hash
    dataset_as_of: Timestamp
    history_mode: str
    source_identity: Hash
    feature_fields: tuple[str, ...]
    label_definition_hash: Hash
    provider: Literal["wealth_quant.builtin_linear"]
    implementation_reference: Hash
    model_spec_hash: Hash
    split_spec_hash: Hash
    split_plan_hash: Hash
    calendar_hash: Hash
    protocol_hash: Hash
    holdout_scope_reference: Hash
    holdout_membership_hash: Hash
    training: ExperimentPartition
    validation: ExperimentPartition
    test: ExperimentPartition
    purged_training_samples: int


class ModelExperimentPreview(ExperimentFields):
    plan: ModelExperimentPlan
    dataset_name: str
    configuration_hash: Hash
    receipt: ModelExperimentReceipt
    snapshot_hash: Hash

    @classmethod
    def freeze(
        cls,
        plan: ModelExperimentPlan,
        dataset_name: str,
        configuration_hash: str,
        receipt: ModelExperimentReceipt,
    ) -> "ModelExperimentPreview":
        return cls(
            plan=plan,
            dataset_name=dataset_name,
            configuration_hash=configuration_hash,
            receipt=receipt,
            snapshot_hash="sha256:"
            + content_hash(
                {
                    "contract": "wealth-os.model-experiment/v1",
                    "plan": plan.model_dump(mode="json"),
                    "dataset_name": dataset_name,
                    "configuration_hash": configuration_hash,
                    "receipt": receipt.model_dump(mode="json"),
                }
            ),
        )


class ModelExperimentCreate(ExperimentFields):
    plan: ModelExperimentPlan
    expected_snapshot_hash: Hash


class ModelExperimentRead(ModelExperimentPreview):
    id: UUID
    created_at: datetime
    reused: bool = False


class ExperimentDatasetOption(ExperimentFields):
    id: UUID
    name: str
    dataset_id: Hash
    labels: tuple[str, ...]


class ModelExperimentListItem(ExperimentFields):
    id: UUID
    name: str
    created_at: datetime


class ExperimentDatasetPage(ExperimentFields):
    items: list[ExperimentDatasetOption]
    next_cursor: UUID | None


class ModelExperimentPage(ExperimentFields):
    items: list[ModelExperimentListItem]
    next_cursor: UUID | None
