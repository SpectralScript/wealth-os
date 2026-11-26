"""固定基线运行输入和宿主结果投影。"""

import json
import re
from dataclasses import dataclass
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from app.domain.model_experiments import ExperimentFields, ModelExperimentPreview
from app.domain.program_run import ProgramRunStatus
from app.domain.risk_execution import canonical, content_hash
from app.domain.strategy_applications import Timestamp
from app.domain.strategy_versions import Hash

OPERATION = "model.baseline"
RESULT_CONTRACT: Literal["wealth-os.model-baseline-result/v1"] = (
    "wealth-os.model-baseline-result/v1"
)
ARTIFACT_KIND = "diagnostics"
PREDICTION_LIMIT = 64


class ModelBaselineCreate(ExperimentFields):
    expected_snapshot_hash: Hash


class ModelBaselineDispatchRead(ExperimentFields):
    run_id: UUID
    status: ProgramRunStatus
    reused: bool


class ModelBaselineInput(ExperimentFields):
    experiment_id: UUID
    workspace_key: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    experiment: ModelExperimentPreview

    @classmethod
    def from_json(cls, body: str) -> "ModelBaselineInput":
        value = cls.model_validate_json(body)
        frozen = value.experiment
        if (
            ModelExperimentPreview.freeze(
                frozen.plan, frozen.dataset_name, frozen.configuration_hash, frozen.receipt
            )
            != frozen
            or frozen.plan.dataset.dataset_id != frozen.receipt.dataset_id
            or canonical(value.model_dump(mode="json")) != body
            or len(body.encode()) > 16 * 1024
        ):
            raise ValueError("基线运行与固定实验规格不同。")
        return value


@dataclass(frozen=True)
class ModelBaselineSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str

    operation = OPERATION
    persist_result = True

    def __post_init__(self) -> None:
        ModelBaselineInput.from_json(self.input_json)
        if not re.fullmatch(
            r"sha256:[0-9a-f]{64}", self.environment_profile_id
        ) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key):
            raise ValueError("基线运行环境或幂等键无效。")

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


class BaselineArtifactReference(ExperimentFields):
    artifact_hash: Hash
    manifest_hash: Hash
    byte_count: Annotated[int, Field(strict=True, gt=0, le=32768)]
    kind: Literal["model", "predictions"]
    media_type: Literal["application/json"]
    locator: Annotated[str, StringConstraints(max_length=110)]


class BaselineReceipt(ExperimentFields):
    contract: Literal["wealth-os.model-baseline-result/v1"] = RESULT_CONTRACT
    snapshot_hash: Hash
    source_dataset_id: Hash
    dataset_as_of: Timestamp
    split_plan_hash: Hash
    model_spec_hash: Hash
    training_dataset_id: Hash
    prediction_dataset_id: Hash
    model_hash: Hash
    prediction_hash: Hash
    training_count: Annotated[int, Field(strict=True, ge=1)]
    prediction_count: Annotated[int, Field(strict=True, ge=1, le=PREDICTION_LIMIT)]
    model_reference: BaselineArtifactReference
    prediction_reference: BaselineArtifactReference


def validate_baseline_result(value: Any, inputs: ModelBaselineInput) -> None:
    try:
        if not isinstance(value, dict) or set(value) != {"receipt", "model", "predictions"}:
            raise ValueError
        receipt = BaselineReceipt.model_validate(value["receipt"])
        proof = inputs.experiment.receipt
        model = value["model"]
        predictions = value["predictions"]
        if (
            len(canonical(value).encode()) > 30 * 1024
            or receipt.snapshot_hash != inputs.experiment.snapshot_hash
            or receipt.source_dataset_id != proof.dataset_id
            or receipt.dataset_as_of != proof.dataset_as_of
            or receipt.split_plan_hash != proof.split_plan_hash
            or receipt.model_spec_hash != proof.model_spec_hash
            or receipt.training_count != proof.training.sample_count
            or receipt.prediction_count != proof.validation.sample_count
            or len(predictions["rows"]) != receipt.prediction_count
            or receipt.model_reference.kind != "model"
            or receipt.prediction_reference.kind != "predictions"
            or receipt.model_hash != model["model_hash"]
            or receipt.model_spec_hash != model["spec"]["spec_hash"]
            or receipt.training_dataset_id != model["training_dataset_hash"]
            or receipt.prediction_dataset_id != predictions["dataset_id"]
            or receipt.model_hash != predictions["model_hash"]
            or receipt.prediction_hash != predictions["content_hash"]
            or receipt.source_dataset_id
            in {receipt.training_dataset_id, receipt.prediction_dataset_id}
            or receipt.training_dataset_id == receipt.prediction_dataset_id
            or any(
                not (
                    proof.validation.start.isoformat()
                    <= row["sample_date"]
                    <= proof.validation.end.isoformat()
                )
                for row in predictions["rows"]
            )
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("基线结果与固定输入、制品身份或预算不同。") from error


def baseline_result_view(value: dict[str, Any]) -> dict[str, Any]:
    receipt = BaselineReceipt.model_validate(value["receipt"])
    return receipt.model_dump(
        mode="json",
        exclude={
            "model_reference": {"locator"},
            "prediction_reference": {"locator"},
        },
    )
