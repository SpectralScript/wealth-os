"""基线验证运行及有界的公开证据投影。"""

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.domain.model_baseline import ModelBaselineInput
from app.domain.model_experiments import ExperimentFields, ExperimentPartition
from app.domain.risk_execution import canonical, content_hash
from app.domain.strategy_versions import Hash

OPERATION = "model.validate"
RESULT_CONTRACT: Literal["wealth-os.model-development-validation/v1"] = (
    "wealth-os.model-development-validation/v1"
)


class ModelValidationCreate(ExperimentFields):
    baseline_artifact_hash: Hash


class ModelValidationInput(ExperimentFields):
    baseline_run_id: UUID
    baseline_reference: dict[str, object]
    baseline: ModelBaselineInput

    @classmethod
    def from_json(cls, body: str) -> "ModelValidationInput":
        value = cls.model_validate_json(body)
        if (
            canonical(value.model_dump(mode="json")) != body
            or len(body.encode()) > 20 * 1024
            or value.baseline_reference.get("kind") != "diagnostics"
        ):
            raise ValueError("模型验证输入与固定基线引用不同。")
        ModelBaselineInput.from_json(canonical(value.baseline.model_dump(mode="json")))
        return value


@dataclass(frozen=True)
class ModelValidationSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str

    operation = OPERATION
    persist_result = True

    def __post_init__(self) -> None:
        ModelValidationInput.from_json(self.input_json)
        if not re.fullmatch(
            r"sha256:[0-9a-f]{64}", self.environment_profile_id
        ) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key):
            raise ValueError("模型验证环境或幂等键无效。")

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": self.operation,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
                "persist_result": True,
            }
        )


class ValidationSessionMetric(ExperimentFields):
    session: date
    paired_rows: Annotated[int, Field(strict=True, ge=1, le=64)]
    rank_ic: Annotated[float, Field(ge=-1.000000000000001, le=1.000000000000001)] | None
    unavailable_reason: Literal["insufficient_pairs", "constant_values"] | None

    @model_validator(mode="after")
    def check_availability(self) -> "ValidationSessionMetric":
        if (self.rank_ic is None) == (self.unavailable_reason is None):
            raise ValueError("缺少统计量时必须记录具体原因。")
        return self


class ValidationLeakageAudit(ExperimentFields):
    purged_training_samples: int
    overlapping_label_count: int
    unavailable_label_count: int
    separation_sessions: int
    maximum_training_label_end: date
    maximum_training_label_known: date
    maximum_validation_label_known: date


class ModelDevelopmentValidation(ExperimentFields):
    contract: Literal["wealth-os.model-development-validation/v1"] = RESULT_CONTRACT
    baseline_run_id: UUID
    baseline_artifact_hash: Hash
    experiment_snapshot_hash: Hash
    model_hash: Hash
    prediction_hash: Hash
    prediction_dataset_id: Hash
    labeled_validation_dataset_id: Hash
    split_plan_hash: Hash
    label: Literal["forward_adjusted_return_1d"]
    feature_fields: tuple[str, ...]
    history_mode: str
    training: ExperimentPartition
    validation: ExperimentPartition
    locked_test: ExperimentPartition
    leakage_audit: ValidationLeakageAudit
    session_metrics: tuple[ValidationSessionMetric, ...]
    reliability_status: Literal["insufficient_evidence"] = "insufficient_evidence"


def validate_model_validation_result(value: Any, inputs: ModelValidationInput) -> None:
    report = ModelDevelopmentValidation.model_validate(value)
    experiment = inputs.baseline.experiment
    receipt = experiment.receipt
    sessions = tuple(metric.session for metric in report.session_metrics)
    leakage = report.leakage_audit
    if (
        len(canonical(value).encode()) > 16 * 1024
        or report.baseline_run_id != inputs.baseline_run_id
        or report.baseline_artifact_hash != inputs.baseline_reference["artifact_hash"]
        or report.experiment_snapshot_hash != experiment.snapshot_hash
        or report.label != experiment.plan.label
        or report.feature_fields != receipt.feature_fields
        or report.history_mode != receipt.history_mode
        or report.split_plan_hash != receipt.split_plan_hash
        or report.training != receipt.training
        or report.validation != receipt.validation
        or report.locked_test != receipt.test
        or leakage.purged_training_samples != receipt.purged_training_samples
        or max(leakage.maximum_training_label_end, leakage.maximum_training_label_known)
        >= receipt.validation.start
        or leakage.maximum_validation_label_known >= receipt.test.start
        or not sessions
        or tuple(sorted(set(sessions))) != sessions
        or any(
            not receipt.validation.start <= session <= receipt.validation.end
            for session in sessions
        )
        or sum(metric.paired_rows for metric in report.session_metrics)
        != receipt.validation.sample_count
    ):
        raise ValueError("开发验证结果与固定基线窗口、切分或统计预算不同。")
