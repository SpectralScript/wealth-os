"""组装受管策略的公开 Runner 调用及原生结果编解码。"""

from collections.abc import Mapping
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.core.time import CHINA_TZ
from app.domain.model_baseline import BaselineReceipt
from app.domain.strategy_runs import NATIVE_LIMIT, StrategyRunInput, validate_strategy_result
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root


def verify_result(value: Mapping[str, object]) -> None:
    from wealth_quant.strategy import RunResult

    try:
        RunResult.from_dict(value)
    except (ValueError, KeyError, TypeError) as error:
        raise QuantGatewayArtifactError("策略结果未通过 WealthQuant 原生读回验证。") from error


def run(
    root: Path,
    entry: object,
    inputs: StrategyRunInput,
    identity: str,
    *,
    scratch: Path,
    source_store: Path | None = None,
) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.artifacts import ArtifactKind, LocalArtifactStore
    from wealth_quant.errors import WealthQuantError
    from wealth_quant.strategy import Policy, PortfolioView, Runner

    snapshot = inputs.snapshot
    if snapshot.receipt.source_identity != identity:
        raise QuantGatewayInputError("策略执行环境与冻结申请不同。")
    try:
        predictions = None
        binding = snapshot.model_binding
        if binding is not None:
            from app.infrastructure.wealth_quant.model_baseline import read, restore_native

            if (
                source_store is None
                or binding.source_identity != identity
                or all(
                    dataset.dataset_id != binding.source_dataset_id
                    for dataset in snapshot.datasets.values()
                )
            ):
                raise QuantGatewayArtifactError("固定模型与策略执行输入不一致。")
            source = read(source_store, binding.baseline_reference.model_dump(mode="json"))
            receipt = BaselineReceipt.model_validate(source["receipt"])
            if (receipt.model_hash, receipt.prediction_hash, receipt.source_dataset_id) != (
                binding.model_hash,
                binding.prediction_hash,
                binding.source_dataset_id,
            ) or receipt.dataset_as_of > snapshot.logical_time:
                raise QuantGatewayArtifactError("模型、预测版本或数据时点与固定采用引用不同。")
            _, table = restore_native(receipt, source["model"], source["predictions"])
            if any(
                row.sample_date > snapshot.logical_time.astimezone(CHINA_TZ).date()
                for row in table.rows
            ):
                raise QuantGatewayArtifactError("预测包含晚于策略逻辑时间的会话。")
            predictions = {"adopted": table}
        with ExitStack() as resources:
            datasets = {}
            for slot, expected in snapshot.datasets.items():
                selected = dataset_root(root, expected.workspace_key)
                preflight(selected)
                workspace = resources.enter_context(open_workspace(WorkspaceConfig(root=selected)))
                dataset = workspace.datasets.load(expected.dataset_id)
                dataset.verify()
                manifest = dataset.manifest
                if (
                    manifest is None
                    or str(manifest.snapshot_id) != expected.snapshot_id
                    or manifest.as_of != expected.as_of
                    or manifest.environment.get("execution_environment_id") != identity
                    or dataset.name != expected.name
                    or dataset.start != expected.start
                    or dataset.end != expected.end
                    or str(dataset.input_hash) != expected.dataset_id
                    or not dataset.replayable
                ):
                    raise QuantGatewayArtifactError("沙箱内 Dataset 与冻结输入不同。")
                datasets[slot] = dataset
            fixed = snapshot.portfolio
            portfolio = None
            if fixed is not None:
                portfolio = PortfolioView(
                    fixed.as_of,
                    {key: Decimal(value) for key, value in fixed.positions.items()},
                    {key: Decimal(value) for key, value in fixed.cash.items()},
                    fixed.exposures,
                )
                if str(portfolio.view_hash) != fixed.view_hash:
                    raise QuantGatewayInputError("沙箱组合视图与冻结摘要不同。")
            with Runner(Policy(**snapshot.policy.model_dump())) as runner:
                result = runner.run(
                    entry,
                    data=next(iter(datasets.values()))
                    if snapshot.dataset_mode == "single"
                    else datasets,
                    predictions=predictions,
                    params=snapshot.parameters,
                    portfolio=portfolio,
                    time=snapshot.logical_time,
                )
        # 进程线协议复用公开 JSON writer 的原生编码，暂存制品随沙箱退出清理。
        with TemporaryDirectory(dir=scratch, prefix="strategy-result-") as directory:
            store = LocalArtifactStore(Path(directory), maximum_object_bytes=NATIVE_LIMIT)
            reference = store.put_json(
                ArtifactKind.STRATEGY_RUN_RESULT, result, created_at=snapshot.logical_time
            )
            value = store.read_json(reference)
        if not isinstance(value, dict):
            raise QuantGatewayArtifactError("策略制品正文无效。")
        verify_result(value)
        validate_strategy_result(value, inputs)
        return value
    except (WealthQuantError, OSError, ValueError, KeyError, TypeError) as error:
        raise QuantGatewayArtifactError("策略运行或原生制品超过边界，或未通过公共验真。") from error
