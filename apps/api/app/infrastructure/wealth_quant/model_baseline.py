"""调用公开基线、预测及原生 ArtifactStore。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.model_baseline import (
    PREDICTION_LIMIT,
    BaselineArtifactReference,
    BaselineReceipt,
    ModelBaselineInput,
)
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root
from app.infrastructure.wealth_quant.model_experiment import assemble

if TYPE_CHECKING:
    from wealth_quant.artifacts import ArtifactRef, LocalArtifactStore
    from wealth_quant.modeling import ModelArtifact, PredictionTable


def _reference_value(reference: ArtifactRef) -> dict[str, object]:
    return {
        **reference.to_canonical_value(),
        "artifact_hash": str(reference.artifact_hash),
        "manifest_hash": str(reference.manifest_hash),
        "kind": reference.kind.value,
    }


def run(root: Path, inputs: ModelBaselineInput, identity: str, *, scratch: Path) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.artifacts import ArtifactKind, LocalArtifactStore
    from wealth_quant.errors import WealthQuantError
    from wealth_quant.modeling import fit_model, predict

    frozen = inputs.experiment
    if frozen.receipt.source_identity != identity:
        raise QuantGatewayInputError("基线运行环境与固定实验不同。")
    selected = dataset_root(root, inputs.workspace_key)
    preflight(selected)
    try:
        with TemporaryDirectory(dir=scratch, prefix="baseline-") as dirname:
            storage = Path(dirname)
            # 固定输入以只读方式挂载。公开 select 写入的派生选择仅落在本次沙箱暂存目录。
            working = storage / "dataset"
            copytree(selected, working)
            with open_workspace(WorkspaceConfig(root=working)) as workspace:
                receipt, dataset, model_spec, split = assemble(workspace, frozen.plan, identity)
                if receipt != frozen.receipt:
                    raise QuantGatewayInputError("公开模型规格或时间切分已经变化。")
                if receipt.validation.sample_count > PREDICTION_LIMIT:
                    raise QuantGatewayInputError("验证成员超出基线预测的有界容量。")
                (fold,) = split.folds
                train = dataset.select(
                    start=fold.training_start,
                    end=fold.training_end + timedelta(days=1),
                    labels=(frozen.plan.label,),
                )
                inference = dataset.select(
                    start=fold.validation_start,
                    end=fold.validation_end + timedelta(days=1),
                    labels=(),
                )
                if {row.sample_id for row in train.samples(label=frozen.plan.label)} != set(
                    fold.training_sample_ids
                ) or {row.sample_id for row in inference.samples()} != set(
                    fold.validation_sample_ids
                ):
                    raise QuantGatewayInputError("固定日期选择不能保留原生切分的精确开发成员。")
                model = fit_model(train, model_spec)
                predictions = predict(model, inference)
            store = LocalArtifactStore(storage / "artifacts", maximum_object_bytes=32768)
            model_ref = store.put_json(ArtifactKind.MODEL, model, created_at=receipt.dataset_as_of)
            prediction_ref = store.put_json(
                ArtifactKind.PREDICTIONS, predictions, created_at=receipt.dataset_as_of
            )
            summary = BaselineReceipt(
                snapshot_hash=frozen.snapshot_hash,
                source_dataset_id=receipt.dataset_id,
                dataset_as_of=receipt.dataset_as_of,
                split_plan_hash=receipt.split_plan_hash,
                model_spec_hash=receipt.model_spec_hash,
                training_dataset_id=str(train.dataset_id),
                prediction_dataset_id=str(inference.dataset_id),
                model_hash=str(model.model_hash),
                prediction_hash=str(predictions.content_hash),
                training_count=len(fold.training_sample_ids),
                prediction_count=len(predictions.rows),
                model_reference=BaselineArtifactReference.model_validate(
                    _reference_value(model_ref)
                ),
                prediction_reference=BaselineArtifactReference.model_validate(
                    _reference_value(prediction_ref)
                ),
            )
            return {
                "receipt": summary.model_dump(mode="json"),
                "model": store.read_json(model_ref),
                "predictions": store.read_json(prediction_ref),
            }
    except QuantGatewayInputError:
        raise
    except (WealthQuantError, OSError, ValueError, TypeError, KeyError) as error:
        raise QuantGatewayArtifactError("固定基线或制品无法完整执行和验真。") from error


def restore_native(
    summary: BaselineReceipt, model: Any, predictions: Any
) -> tuple[ModelArtifact, PredictionTable]:
    from wealth_quant.artifacts import ArtifactRef
    from wealth_quant.modeling import ModelArtifact, ModelSpec, PredictionRow, PredictionTable

    if not isinstance(model, dict) or not isinstance(predictions, dict):
        raise ValueError("模型与预测制品必须是对象。")
    spec = model["spec"]
    hash_id = type(ArtifactRef.from_dict(summary.model_reference.model_dump()).artifact_hash)
    artifact = ModelArtifact(
        spec=ModelSpec(
            model_id=spec["model_id"],
            algorithm=spec["algorithm"],
            feature_fields=tuple(spec["feature_fields"]),
            label_field=spec["label_field"],
            parameters=spec["parameters"],
            random_seed=spec["random_seed"],
            implementation_reference=hash_id(spec["implementation_reference"]),
            environment=spec["environment"],
        ),
        training_dataset_hash=hash_id(model["training_dataset_hash"]),
        state_schema_version=model["state_schema_version"],
        state=model["state"],
        model_hash=hash_id(model["model_hash"]),
    )
    artifact.linear_state()
    table = PredictionTable(
        model_hash=hash_id(predictions["model_hash"]),
        dataset_id=hash_id(predictions["dataset_id"]),
        rows=tuple(
            PredictionRow(
                row["sample_id"],
                date.fromisoformat(row["sample_date"]),
                row["entity_id"],
                row["value"],
            )
            for row in predictions["rows"]
        ),
        content_hash=hash_id(predictions["content_hash"]),
    )
    if (
        model["schema_version"] != artifact.identity_payload()["schema_version"]
        or spec["schema_version"] != artifact.spec.identity_payload()["schema_version"]
        or predictions["schema_version"] != table.identity_payload()["schema_version"]
        or str(artifact.spec.spec_hash) != spec["spec_hash"]
        or str(artifact.spec.spec_hash) != summary.model_spec_hash
        or str(artifact.model_hash) != summary.model_hash
        or str(artifact.training_dataset_hash) != summary.training_dataset_id
        or table.model_hash != artifact.model_hash
        or str(table.dataset_id) != summary.prediction_dataset_id
        or str(table.content_hash) != summary.prediction_hash
        or len(table.rows) != summary.prediction_count
    ):
        raise ValueError("公开模型和预测身份与基线回执不同。")
    return artifact, table


def _read_children(store: LocalArtifactStore, summary: BaselineReceipt) -> tuple[Any, Any]:
    from wealth_quant.artifacts import ArtifactKind, ArtifactRef

    model = ArtifactRef.from_dict(summary.model_reference.model_dump())
    predictions = ArtifactRef.from_dict(summary.prediction_reference.model_dump())
    if model.kind is not ArtifactKind.MODEL or predictions.kind is not ArtifactKind.PREDICTIONS:
        raise ValueError("基线制品类别不匹配。")
    return store.read_json(model), store.read_json(predictions)


def save(
    store_root: Path,
    value: Mapping[str, object],
    *,
    created_at: datetime,
    metadata: Mapping[str, object],
) -> Mapping[str, object]:
    from wealth_quant.artifacts import ArtifactKind, ArtifactRef, LocalArtifactStore

    index = BaselineReceipt.model_validate(value["receipt"])
    model, predictions = restore_native(index, value["model"], value["predictions"])
    store = LocalArtifactStore(store_root, maximum_object_bytes=32768)
    # 子制品引用独立于宿主运行 ID，重试仍对应相同的技术内容和 manifest。
    for kind, native, expected in (
        (ArtifactKind.MODEL, model, index.model_reference),
        (ArtifactKind.PREDICTIONS, predictions, index.prediction_reference),
    ):
        if store.put_json(kind, native, created_at=index.dataset_as_of) != ArtifactRef.from_dict(
            expected.model_dump()
        ):
            raise QuantGatewayArtifactError("公共 writer 返回的子制品身份不同。")
    stored = store.put_json(
        ArtifactKind.DIAGNOSTICS,
        index.model_dump(mode="json"),
        created_at=created_at,
        metadata=metadata,
    )
    return _reference_value(stored)


def read(store_root: Path, reference: Mapping[str, object]) -> dict[str, Any]:
    from wealth_quant.artifacts import ArtifactKind, ArtifactRef, LocalArtifactStore

    store = LocalArtifactStore(store_root, maximum_object_bytes=32768)
    ref = ArtifactRef.from_dict(reference)
    if ref.kind is not ArtifactKind.DIAGNOSTICS:
        raise ValueError("基线结果索引类别无效。")
    index = BaselineReceipt.model_validate(store.read_json(ref))
    model, predictions = _read_children(store, index)
    restore_native(index, model, predictions)
    return {"receipt": index.model_dump(mode="json"), "model": model, "predictions": predictions}
