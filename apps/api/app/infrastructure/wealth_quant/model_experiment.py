"""固定 Dataset 的模型规格与时间切分只读适配。"""

from __future__ import annotations

import hashlib
from inspect import getfile
from pathlib import Path
from typing import TYPE_CHECKING

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.execution_identity import content_hash
from app.domain.model_experiments import (
    ExperimentPartition,
    ModelExperimentPlan,
    ModelExperimentReceipt,
)
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root

if TYPE_CHECKING:
    from wealth_quant.datasets import Dataset, TemporalSplitPlan
    from wealth_quant.modeling import ModelSpec
    from wealth_quant.workspace import Workspace

MAX_PREFLIGHT_ROWS = 4096


def describe(
    root: Path, plan: ModelExperimentPlan, *, workspace_key: str, source_identity: str
) -> ModelExperimentReceipt:
    from wealth_quant import WorkspaceConfig, open_workspace

    path = dataset_root(root, workspace_key)
    preflight(path)
    with open_workspace(WorkspaceConfig(root=path)) as opened:
        receipt, _, _, _ = assemble(opened, plan, source_identity)
        return receipt


def assemble(
    workspace: Workspace, plan: ModelExperimentPlan, source_identity: str
) -> tuple[ModelExperimentReceipt, Dataset, ModelSpec, TemporalSplitPlan]:
    from wealth_quant.datasets import TemporalSplitSpec, build_temporal_split_plan
    from wealth_quant.datasets.splitting import TrainingWindowMode, temporal_sample_metadata
    from wealth_quant.datasets.storage import DatasetRepository
    from wealth_quant.modeling import (
        BuiltinLinearTrainer,
        ModelSpec,
        RidgeTrainer,
        validate_prediction_baseline,
    )

    dataset = workspace.datasets.load(plan.dataset.dataset_id)
    manifest = dataset.manifest
    if (
        manifest is None
        or not dataset.replayable
        or str(dataset.input_hash) != plan.dataset.dataset_id
        or manifest.environment.get("execution_environment_id") != source_identity
    ):
        raise QuantGatewayArtifactError("固定 Dataset 与当前源码或绑定身份不一致。")
    if not dataset.feature_fields or plan.label not in dataset.label_names:
        raise QuantGatewayInputError("所选 Dataset 需要固定特征和所选收益标签。")
    if (dataset.end - dataset.start).days > 366:
        raise QuantGatewayInputError("时间切分最多检查一个 366 天的固定 Dataset。")
    if any(component.row_count > MAX_PREFLIGHT_ROWS for component in dataset.components.values()):
        raise QuantGatewayInputError("固定 Dataset 超出同步预检的分区预算，请准备更小的 Dataset。")
    try:
        if plan.prediction_task_id is not None:
            validate_prediction_baseline(plan.prediction_task_id, dataset, plan.label)
        sessions = DatasetRepository(workspace.data.repository).sessions(
            manifest, dataset.start, dataset.end, lambda: None
        )
        samples = temporal_sample_metadata(dataset, label=plan.label)
        fixed_hash = type(dataset.content_hash)
        scope = {
            "contract": "wealth-os.model-experiment-split/v1",
            "dataset_id": plan.dataset.dataset_id,
            "label": plan.label,
            "windows": plan.windows.model_dump(),
        }
        protocol = fixed_hash("sha256:" + content_hash(scope))
        holdout = fixed_hash("sha256:" + content_hash({**scope, "partition": "locked_test"}))
        window = plan.windows
        spec = TemporalSplitSpec(
            split_id="single_development_fold",
            dataset_id=dataset.content_hash,
            protocol_hash=protocol,
            locked_holdout_dataset_reference=holdout,
            mode=TrainingWindowMode.EXPANDING,
            initial_training_sessions=window.training_sessions,
            validation_sessions=window.validation_sessions,
            step_sessions=max(len(sessions), window.validation_sessions),
            purge_sessions=window.purge_sessions,
            embargo_sessions=window.embargo_sessions,
            locked_holdout_sessions=window.test_sessions,
        )
        partition = build_temporal_split_plan(samples, sessions, spec)
        (fold,) = partition.folds
        test = partition.locked_holdout
        # 仅检查库返回的开发成员，锁定测试的标签区间不得参与开发验证。
        validation_ids = set(fold.validation_sample_ids)
        if any(
            max(row.label_end_session, row.label_known_session) >= test.start
            for row in samples
            if row.sample_id in validation_ids
        ):
            raise ValueError("验证标签与锁定测试期重叠，请增加隔离会话或缩短验证窗口。")
        RidgeTrainer(**plan.parameters.model_dump(), random_seed=plan.random_seed)
        implementation = fixed_hash(
            "sha256:" + hashlib.sha256(Path(getfile(BuiltinLinearTrainer)).read_bytes()).hexdigest()
        )
        model = ModelSpec(
            model_id=plan.prediction_task_id or "ridge_baseline",
            algorithm=plan.algorithm,
            feature_fields=dataset.feature_fields,
            label_field=plan.label,
            parameters=plan.parameters.model_dump(),
            random_seed=plan.random_seed,
            implementation_reference=implementation,
            environment={"execution_environment_id": source_identity},
        )
    except (TypeError, ValueError) as error:
        raise QuantGatewayInputError(f"训练规格无法通过预检：{error}") from error
    receipt = ModelExperimentReceipt(
        dataset_id=plan.dataset.dataset_id,
        dataset_snapshot_id=str(manifest.snapshot_id),
        dataset_as_of=manifest.as_of,
        history_mode=dataset.history_mode.value,
        source_identity=source_identity,
        feature_fields=dataset.feature_fields,
        label_definition_hash=str(dataset.label_definition(plan.label).definition_hash),
        provider="wealth_quant.builtin_linear",
        implementation_reference=str(implementation),
        model_spec_hash=str(model.spec_hash),
        split_spec_hash=str(spec.spec_hash),
        split_plan_hash=str(partition.plan_hash),
        calendar_hash=str(partition.calendar_hash),
        protocol_hash=str(protocol),
        holdout_scope_reference=str(holdout),
        holdout_membership_hash=str(test.membership_hash),
        training=ExperimentPartition(
            start=fold.training_start,
            end=fold.training_end,
            sample_count=len(fold.training_sample_ids),
        ),
        validation=ExperimentPartition(
            start=fold.validation_start,
            end=fold.validation_end,
            sample_count=len(fold.validation_sample_ids),
        ),
        test=ExperimentPartition(start=test.start, end=test.end, sample_count=test.sample_count),
        purged_training_samples=len(fold.audit.purged_sample_ids),
    )
    return receipt, dataset, model, partition
