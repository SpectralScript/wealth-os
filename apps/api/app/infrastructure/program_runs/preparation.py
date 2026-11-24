"""现有平台执行器的数据目录借用与互斥；不另建队列或 Worker。"""

from __future__ import annotations

import fcntl
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.application.program_run_worker import CancellationRequested
from app.application.program_runs import ExecutionRecord
from app.application.quant_gateway import QuantGatewayError
from app.core.config import get_settings
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.fixed_backtest import FixedBacktestInput
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.model_validation import ModelValidationInput
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.domain.strategy_runs import StrategyRunInput
from app.domain.strategy_versions import StrategyPackageError
from app.infrastructure.program_runs.isolation import DockerSandbox
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.data_preparation import preflight, workspace_root


class PlatformExecutor:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().absolute()

    def execute_strategy(
        self, record: ExecutionRecord, pulse: Callable[[], None]
    ) -> dict[str, Any]:
        from app.infrastructure.program_runs.results import ManagedResults
        from app.infrastructure.wealth_quant.dataset_execution import dataset_root

        try:
            inputs = StrategyRunInput.from_json(record.input_json)
            workspaces = {
                item.workspace_key: dataset_root(self.root, item.workspace_key)
                for item in inputs.snapshot.datasets.values()
            }
            for selected in workspaces.values():
                preflight(selected)
            settings = get_settings()
            packages = StrategyPackages(settings.strategy_package_root)
            binding = inputs.snapshot.model_binding
            store = None
            if binding is not None:
                results = ManagedResults(settings.program_run_result_root)
                store = results.run_directory(str(binding.baseline_run_id), create=False) / "store"
            with packages.stage(inputs.snapshot.receipt) as mount:
                return DockerSandbox(
                    strategy_datasets=workspaces,
                    strategy_packages=mount,
                    storage=store,
                    storage_readonly=True,
                ).execute(record, pulse)
        except (OSError, ValueError, QuantGatewayError, StrategyPackageError):
            return {
                "error": "artifact_invalid",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }

    def execute(self, record: ExecutionRecord, pulse: Callable[[], None]) -> dict[str, Any]:
        if record.run.runner.name in {BACKTEST_OPERATION, VALIDATION_OPERATION}:
            from app.infrastructure.program_runs.results import ManagedResults, ResultUnavailable

            try:
                results = ManagedResults(get_settings().program_run_result_root)
                if record.run.runner.name == VALIDATION_OPERATION:
                    from app.infrastructure.wealth_quant.dataset_execution import dataset_root

                    validation = ModelValidationInput.from_json(record.input_json)
                    key = validation.baseline.workspace_key
                    selected = dataset_root(self.root, key)
                    preflight(selected)
                    store = (
                        results.run_directory(str(validation.baseline_run_id), create=False)
                        / "store"
                    )
                    return DockerSandbox(
                        storage=store,
                        storage_readonly=True,
                        dataset_workspace=selected,
                        dataset_key=key,
                        dataset_readonly=True,
                    ).execute(record, pulse)
                inputs = FixedBacktestInput.from_json(record.input_json)
                store = results.run_directory(str(inputs.source_run_id), create=False) / "store"
                return DockerSandbox(storage=store, storage_readonly=True).execute(record, pulse)
            except (OSError, ValueError, ResultUnavailable, QuantGatewayError):
                return {
                    "error": "artifact_invalid",
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
        if record.run.runner.name == STRATEGY_OPERATION:
            return self.execute_strategy(record, pulse)
        if record.run.runner.name in {"dataset.check", "factor.evaluate", BASELINE_OPERATION}:
            from app.infrastructure.wealth_quant.dataset_execution import dataset_root

            values = json.loads(record.input_json)
            try:
                selected = dataset_root(self.root, values["workspace_key"])
                preflight(selected)
            except (OSError, QuantGatewayError):
                return {
                    "error": "artifact_invalid",
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
            return DockerSandbox(
                dataset_workspace=selected,
                dataset_key=values["workspace_key"],
                dataset_readonly=True,
            ).execute(record, pulse)
        if record.run.runner.name == "dataset.create":
            return self.execute_dataset(record, pulse)
        if record.run.runner.name != "data.prepare":
            return DockerSandbox().execute(record, pulse)
        values = json.loads(record.input_json)
        try:
            selected = workspace_root(self.root, values["workspace_key"])
            if not selected.is_dir():
                return {
                    "error": "data_archive_missing",
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
            if selected.parent.stat().st_mode & 0o077:
                raise OSError("准备根目录须仅允许宿主用户遍历。")
            for count, _entry in enumerate(selected.parent.iterdir(), 1):
                if count > 128:
                    raise OSError("准备目录已达到 128 个范围的保留预算。")
            preflight(selected)
            descriptor = os.open(
                selected / ".host-preparation.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
            )
            try:
                started = time.monotonic()
                while True:
                    pulse()
                    try:
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() - started > 60:
                            return {
                                "error": "capacity_unavailable",
                                "isolation": {"exit_confirmed": True, "reclaimed": True},
                            }
                        time.sleep(0.2)
                # 上级 0700 保留宿主隔离，有限叶目录借给容器 UID；只调整权限，不解释技术文件。
                for path in (selected, *selected.rglob("*")):
                    if path.name != ".host-preparation.lock":
                        os.chmod(path, 0o777 if path.is_dir() else 0o666)
                response = DockerSandbox(
                    preparation_workspace=selected, preparation_key=values["workspace_key"]
                ).execute(record, pulse)
                preflight(selected)
                return response
            finally:
                os.close(descriptor)
        except CancellationRequested:
            return {
                "error": "execution_cancelled",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }
        except (OSError, QuantGatewayError):
            return {
                "error": "artifact_invalid",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }

    def execute_dataset(self, record: ExecutionRecord, pulse: Callable[[], None]) -> dict[str, Any]:
        from app.infrastructure.wealth_quant.dataset_execution import dataset_root

        values = json.loads(record.input_json)
        try:
            selected = dataset_root(self.root, values["workspace_key"])
            selected.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if (
                selected.parent.stat().st_mode & 0o077
                or len(list(selected.parent.iterdir())) >= 128
            ):
                raise OSError("Dataset 目录权限或保留数量超限。")
            selected.mkdir(exist_ok=True, mode=0o777)
            os.chmod(selected, 0o777)
            preflight(selected)
            inputs = {}
            for binding in values["configuration"]["input_bindings"]:
                key = binding["workspace_key"]
                if not key:
                    raise OSError("Dataset 依赖须为受管准备目录。")
                inputs[key] = workspace_root(self.root, key)
                preflight(inputs[key])
            descriptor = os.open(
                selected / ".host-dataset.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
            )
            try:
                started = time.monotonic()
                while True:
                    pulse()
                    try:
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() - started > 60:
                            return {
                                "error": "capacity_unavailable",
                                "isolation": {"exit_confirmed": True, "reclaimed": True},
                            }
                        time.sleep(0.2)
                result = DockerSandbox(
                    dataset_workspace=selected,
                    dataset_key=values["workspace_key"],
                    input_workspaces=inputs,
                ).execute(record, pulse)
                preflight(selected)
                return result
            finally:
                os.close(descriptor)
        except CancellationRequested:
            return {
                "error": "execution_cancelled",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }
        except (OSError, QuantGatewayError):
            return {
                "error": "artifact_invalid",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }
