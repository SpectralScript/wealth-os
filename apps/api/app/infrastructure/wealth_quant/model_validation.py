"""在原生基线和固定开发窗上调用 WealthQuant 的切分与统计。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Final

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.model_baseline import BaselineReceipt, validate_baseline_result
from app.domain.model_validation import (
    ModelDevelopmentValidation,
    ModelValidationInput,
    ValidationLeakageAudit,
    ValidationSessionMetric,
    validate_model_validation_result,
)
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root
from app.infrastructure.wealth_quant.model_baseline import read, restore_native
from app.infrastructure.wealth_quant.model_experiment import assemble

if TYPE_CHECKING:
    from wealth_quant.datasets import DatasetSample
    from wealth_quant.modeling import PredictionTable


def _session_metrics(
    predictions: PredictionTable, samples: tuple[DatasetSample, ...]
) -> tuple[ValidationSessionMetric, ...]:
    from wealth_quant.data.quality.statistics import rank_correlation

    actual = {sample.sample_id: sample for sample in samples}
    if set(actual) != {row.sample_id for row in predictions.rows}:
        raise QuantGatewayInputError("验证标签与已保存预测无法按精确成员对齐。")
    sessions: dict[date, list[tuple[float, float]]] = defaultdict(list)
    for row in predictions.rows:
        sample = actual[row.sample_id]
        if (
            sample.label_value is None
            or sample.sample_date != row.sample_date
            or sample.entity_id != row.entity_id
        ):
            raise QuantGatewayInputError("固定预测的日期、证券或可知标签与验证样本不同。")
        sessions[row.sample_date].append((sample.label_value, row.value))
    result = []
    for session, pairs in sorted(sessions.items()):
        targets, scores = zip(*pairs, strict=True)
        if len(pairs) < 2:
            result.append(
                ValidationSessionMetric(
                    session=session,
                    paired_rows=len(pairs),
                    rank_ic=None,
                    unavailable_reason="insufficient_pairs",
                )
            )
        elif len(set(targets)) < 2 or len(set(scores)) < 2:
            result.append(
                ValidationSessionMetric(
                    session=session,
                    paired_rows=len(pairs),
                    rank_ic=None,
                    unavailable_reason="constant_values",
                )
            )
        else:
            result.append(
                ValidationSessionMetric(
                    session=session,
                    paired_rows=len(pairs),
                    rank_ic=rank_correlation(targets, scores),
                    unavailable_reason=None,
                )
            )
    return tuple(result)


def run(
    root: Path, inputs: ModelValidationInput, identity: str, *, source_store: Path, scratch: Path
) -> dict[str, object]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.errors import WealthQuantError

    frozen = inputs.baseline.experiment
    label: Final = "forward_adjusted_return_1d"
    if frozen.plan.label != label:
        raise QuantGatewayInputError("验证标签与冻结协议不一致。")
    if frozen.receipt.source_identity != identity:
        raise QuantGatewayInputError("验证与冻结基线源码身份不同。")
    try:
        payload = read(source_store, inputs.baseline_reference)
        validate_baseline_result(payload, inputs.baseline)
        baseline = BaselineReceipt.model_validate(payload["receipt"])
        model, predictions = restore_native(baseline, payload["model"], payload["predictions"])
        selected = dataset_root(root, inputs.baseline.workspace_key)
        preflight(selected)
        with TemporaryDirectory(dir=scratch, prefix="model-validation-") as dirname:
            # 原始 Dataset 以只读方式挂载，公共 select 只向沙箱暂存目录登记选择。
            working = Path(dirname) / "dataset"
            copytree(selected, working)
            with open_workspace(WorkspaceConfig(root=working)) as workspace:
                receipt, dataset, spec, split = assemble(workspace, frozen.plan, identity)
                if receipt != frozen.receipt or model.spec.spec_hash != spec.spec_hash:
                    raise QuantGatewayInputError("验证的模型规格或时间切分与冻结证据不同。")
                (fold,) = split.folds
                end = fold.validation_end + timedelta(days=1)
                features = dataset.select(start=fold.validation_start, end=end, labels=())
                if predictions.dataset_id != features.dataset_id:
                    raise QuantGatewayInputError("预测制品未绑定该验证窗的特征 Dataset。")
                labeled = dataset.select(
                    start=fold.validation_start, end=end, labels=(frozen.plan.label,)
                )
                samples = labeled.samples(label=frozen.plan.label)
                if {row.sample_id for row in samples} != set(fold.validation_sample_ids):
                    raise QuantGatewayInputError("验证窗未精确保留公开切分的开发成员。")
                maturity = tuple(
                    max(row.label_known_at.date(), row.label_observation_end_at.date())
                    for row in samples
                    if row.label_known_at is not None and row.label_observation_end_at is not None
                )
                if len(maturity) != len(samples) or max(maturity) >= receipt.test.start:
                    raise QuantGatewayInputError("验证标签在锁定测试前的成熟时间无法确认。")
                metrics = _session_metrics(predictions, samples)
                labeled_id = str(labeled.dataset_id)
        audit = fold.audit
        value = ModelDevelopmentValidation(
            baseline_run_id=inputs.baseline_run_id,
            baseline_artifact_hash=str(inputs.baseline_reference["artifact_hash"]),
            experiment_snapshot_hash=frozen.snapshot_hash,
            model_hash=baseline.model_hash,
            prediction_hash=baseline.prediction_hash,
            prediction_dataset_id=baseline.prediction_dataset_id,
            labeled_validation_dataset_id=labeled_id,
            split_plan_hash=receipt.split_plan_hash,
            label=label,
            feature_fields=receipt.feature_fields,
            history_mode=receipt.history_mode,
            training=receipt.training,
            validation=receipt.validation,
            locked_test=receipt.test,
            session_metrics=metrics,
            leakage_audit=ValidationLeakageAudit(
                purged_training_samples=len(audit.purged_sample_ids),
                overlapping_label_count=audit.overlapping_label_count,
                unavailable_label_count=audit.unavailable_label_count,
                separation_sessions=audit.separation_sessions,
                maximum_training_label_end=audit.maximum_training_label_end,
                maximum_training_label_known=audit.maximum_training_label_known,
                maximum_validation_label_known=max(maturity),
            ),
        ).model_dump(mode="json")
        validate_model_validation_result(value, inputs)
        return value
    except QuantGatewayInputError:
        raise
    except (WealthQuantError, OSError, ValueError, TypeError, KeyError) as error:
        raise QuantGatewayArtifactError("固定基线制品或时间验证证据无法完整回读。") from error
