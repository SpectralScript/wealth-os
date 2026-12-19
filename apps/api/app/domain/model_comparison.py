"""冻结两次独立开发验证及其比较口径。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import model_validator

from app.domain.execution_identity import content_hash
from app.domain.model_experiments import ExperimentFields, ModelExperimentReceipt, RidgeParameters
from app.domain.model_validation import ModelDevelopmentValidation
from app.domain.strategy_versions import Hash

ComparisonDifference = Literal[
    "dataset",
    "label_features",
    "source",
    "split",
    "holdout",
    "validation_members",
    "paired_coverage",
    "same_model_spec",
]


class ModelComparisonPair(ExperimentFields):
    baseline_validation_id: UUID
    candidate_validation_id: UUID

    @model_validator(mode="after")
    def require_distinct_runs(self) -> "ModelComparisonPair":
        if self.baseline_validation_id == self.candidate_validation_id:
            raise ValueError("请选择两条不同的开发验证运行。")
        return self


class ModelComparisonCreate(ModelComparisonPair):
    expected_comparison_hash: Hash


class ModelComparisonSide(ExperimentFields):
    validation_run_id: UUID
    validation_artifact_hash: Hash
    validation_manifest_hash: Hash
    experiment_id: UUID
    experiment_name: str
    parameters: RidgeParameters
    random_seed: int
    receipt: ModelExperimentReceipt
    report: ModelDevelopmentValidation
    cost_evidence: Literal["unavailable"] = "unavailable"


class ModelComparisonPreview(ExperimentFields):
    contract: Literal["wealth-os.model-comparison/v1"] = "wealth-os.model-comparison/v1"
    baseline: ModelComparisonSide
    candidate: ModelComparisonSide
    differences: tuple[ComparisonDifference, ...]
    comparison_hash: Hash


class ModelComparisonRead(ModelComparisonPreview):
    id: UUID
    created_at: datetime
    reused: bool = False


class ModelComparisonRunOption(ExperimentFields):
    run_id: UUID
    experiment_name: str
    alpha: float
    created_at: datetime


class ModelComparisonRunPage(ExperimentFields):
    items: list[ModelComparisonRunOption]
    next_cursor: UUID | None


class ModelComparisonListItem(ModelComparisonPair):
    id: UUID
    created_at: datetime


class ModelComparisonPage(ExperimentFields):
    items: list[ModelComparisonListItem]
    next_cursor: UUID | None


def compare(
    baseline: ModelComparisonSide, candidate: ModelComparisonSide
) -> ModelComparisonPreview:
    left, right = baseline.receipt, candidate.receipt
    a, b = baseline.report, candidate.report
    differences: list[ComparisonDifference] = []
    if (left.dataset_id, left.dataset_snapshot_id, left.dataset_as_of, left.history_mode) != (
        right.dataset_id,
        right.dataset_snapshot_id,
        right.dataset_as_of,
        right.history_mode,
    ):
        differences.append("dataset")
    if (left.label_definition_hash, left.feature_fields, a.label) != (
        right.label_definition_hash,
        right.feature_fields,
        b.label,
    ):
        differences.append("label_features")
    if (left.source_identity, left.implementation_reference, baseline.random_seed, a.contract) != (
        right.source_identity,
        right.implementation_reference,
        candidate.random_seed,
        b.contract,
    ):
        differences.append("source")
    if (
        left.protocol_hash,
        left.calendar_hash,
        left.split_spec_hash,
        left.split_plan_hash,
        a.training,
        a.validation,
    ) != (
        right.protocol_hash,
        right.calendar_hash,
        right.split_spec_hash,
        right.split_plan_hash,
        b.training,
        b.validation,
    ):
        differences.append("split")
    if (left.holdout_scope_reference, left.holdout_membership_hash, a.locked_test) != (
        right.holdout_scope_reference,
        right.holdout_membership_hash,
        b.locked_test,
    ):
        differences.append("holdout")
    if (a.prediction_dataset_id, a.labeled_validation_dataset_id) != (
        b.prediction_dataset_id,
        b.labeled_validation_dataset_id,
    ):
        differences.append("validation_members")
    if tuple((row.session, row.paired_rows) for row in a.session_metrics) != tuple(
        (row.session, row.paired_rows) for row in b.session_metrics
    ):
        differences.append("paired_coverage")
    if left.model_spec_hash == right.model_spec_hash:
        differences.append("same_model_spec")
    # 比较记录绑定公开制品的摘要和口径版本，回读时由公共 reader 验真原件。
    return ModelComparisonPreview(
        baseline=baseline,
        candidate=candidate,
        differences=tuple(differences),
        comparison_hash="sha256:"
        + content_hash(
            {
                "contract": "wealth-os.model-comparison/v1",
                "baseline": baseline.model_dump(mode="json"),
                "candidate": candidate.model_dump(mode="json"),
                "differences": differences,
            }
        ),
    )
