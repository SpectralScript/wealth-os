"""平台 Worker 管理候选子进程；只传固定输入，不传数据库或 broker 凭证。"""

from __future__ import annotations

import json
import math
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.application.program_runs import ExecutionRecord
from app.domain.adjustment_proposals import OPERATION as ADJUSTMENT_OPERATION
from app.domain.adjustment_proposals import AdjustmentInput, validate_adjustment_result
from app.domain.factor_execution import validate_factor_result
from app.domain.fixed_backtest import ARTIFACT_KIND as BACKTEST_ARTIFACT_KIND
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.fixed_backtest import FixedBacktestInput, validate_backtest_result
from app.domain.input_configuration import expected_dataset_features
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_baseline import ModelBaselineInput, validate_baseline_result
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.model_validation import ModelValidationInput, validate_model_validation_result
from app.domain.strategy_runs import (
    ARTIFACT_KIND,
    OPERATION,
    StrategyRunInput,
    validate_strategy_result,
)


class CandidateProcess:
    def __init__(self, root: Path | None, *, timeout: float = 60, pulse_seconds: float = 5):
        self.root = root
        self.timeout = timeout
        self.pulse_seconds = pulse_seconds

    def execute(self, record: ExecutionRecord, pulse: Callable[[], None]) -> dict[str, Any]:
        if self.root is None or not (self.root / ".venv/bin/python").is_file():
            return {"error": "environment_mismatch"}
        payload = json.dumps(
            {
                "input": json.loads(record.input_json),
                "environment": json.loads(record.environment_json),
            },
            ensure_ascii=False,
        )
        process = subprocess.Popen(
            [
                str(self.root / ".venv/bin/python"),
                "-I",
                "-B",
                str(Path(__file__).with_name("child.py")),
                str(self.root),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env={"PATH": os.defpath, "LANG": "C.UTF-8"},
        )
        started = time.monotonic()
        try:
            first = True
            while True:
                remaining = self.timeout - (time.monotonic() - started)
                if remaining <= 0:
                    return {"error": "execution_timeout"}
                try:
                    output, _ = process.communicate(
                        payload if first else None, timeout=min(self.pulse_seconds, remaining)
                    )
                    if process.returncode != 0 or len(output) > 32768:
                        return {"error": "execution_failed"}
                    response = json.loads(output)
                    validate_record_response(response, record)
                    return dict(response)
                except subprocess.TimeoutExpired:
                    first = False
                    pulse()
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()


def validate_record_response(response: Any, record: ExecutionRecord) -> None:
    values = json.loads(record.input_json)
    validate_response(
        response,
        set(values.get("weights", {})),
        adjustment=AdjustmentInput.model_validate(values)
        if record.run.runner.name == ADJUSTMENT_OPERATION
        else None,
        preparation=values if record.run.runner.name == "data.prepare" else None,
        dataset=values if record.run.runner.name == "dataset.create" else None,
        dataset_check=values if record.run.runner.name == "dataset.check" else None,
        model_validation=ModelValidationInput.from_json(record.input_json)
        if record.run.runner.name == VALIDATION_OPERATION
        else None,
        baseline=ModelBaselineInput.from_json(record.input_json)
        if record.run.runner.name == BASELINE_OPERATION
        else None,
        factor=values if record.run.runner.name == "factor.evaluate" else None,
        backtest=FixedBacktestInput.from_json(record.input_json)
        if record.run.runner.name == BACKTEST_OPERATION
        else None,
        strategy=StrategyRunInput.from_json(record.input_json)
        if record.run.runner.name == OPERATION
        else None,
    )


def validate_response(
    response: Any,
    assets: set[str],
    *,
    adjustment: AdjustmentInput | None = None,
    preparation: dict[str, Any] | None = None,
    dataset: dict[str, Any] | None = None,
    dataset_check: dict[str, Any] | None = None,
    factor: dict[str, Any] | None = None,
    strategy: StrategyRunInput | None = None,
    backtest: FixedBacktestInput | None = None,
    baseline: ModelBaselineInput | None = None,
    model_validation: ModelValidationInput | None = None,
) -> None:
    if isinstance(response, dict) and "isolation" in response:
        receipt = response["isolation"]
        if (
            not isinstance(receipt, dict)
            or receipt.get("exit_confirmed") is not True
            or receipt.get("reclaimed") is not True
        ):
            raise ValueError("尚无有效退出与回收回执。")
        response = {key: value for key, value in response.items() if key != "isolation"}
    if isinstance(response, dict) and "runtime" in response:
        runtime = response["runtime"]
        if (
            not isinstance(runtime, dict)
            or set(runtime) != {"elapsed_seconds", "cpu_seconds", "peak_rss_bytes"}
            or any(
                isinstance(x, bool)
                or not isinstance(x, (int, float))
                or not math.isfinite(x)
                or x < 0
                for x in runtime.values()
            )
        ):
            raise ValueError("宿主资源计量无效。")
        response = {key: value for key, value in response.items() if key != "runtime"}
    if adjustment is not None and isinstance(response, dict) and set(response) == {"result"}:
        validate_adjustment_result(response["result"], adjustment)
        return
    if (
        adjustment is not None
        and isinstance(response, dict)
        and ("artifact_reference" in response or "artifact_payload" in response)
    ):
        raise ValueError("调整候选只允许固定的有界结果。")
    if isinstance(response, dict) and set(response) == {"artifact_reference"}:
        ref = response["artifact_reference"]
        kind = (
            BACKTEST_ARTIFACT_KIND
            if backtest is not None
            else ARTIFACT_KIND
            if strategy is not None
            else "diagnostics"
            if factor is not None or baseline is not None or model_validation is not None
            else "risk_report"
        )
        if (
            not isinstance(ref, dict)
            or ref.get("kind") != kind
            or ref.get("media_type") != "application/json"
            or isinstance(ref.get("byte_count"), bool)
            or not isinstance(ref.get("byte_count"), int)
            or not 0 <= ref["byte_count"] <= 32768
        ):
            raise ValueError("公共结果引用无效。")
        return
    if isinstance(response, dict) and set(response) == {"artifact_payload"}:
        validate_response(
            {"result": response["artifact_payload"]},
            assets,
            factor=factor,
            strategy=strategy,
            backtest=backtest,
            baseline=baseline,
            model_validation=model_validation,
        )
        return
    if (
        isinstance(response, dict)
        and set(response) == {"error"}
        and response["error"]
        in {
            "input_invalid",
            "artifact_invalid",
            "environment_mismatch",
            "execution_timeout",
            "execution_failed",
            "execution_cancelled",
            "capacity_unavailable",
            "memory_limit",
            "resource_limit",
            "output_limit",
            "data_archive_missing",
            "source_unavailable",
            "data_access_conflict",
            "input_not_ready",
            "factor_no_samples",
        }
    ):
        return
    if adjustment is not None:
        raise ValueError("调整候选响应缺少固定结果。")
    expected = {
        "daily_variance",
        "annualized_volatility",
        "daily_var_95",
        "daily_expected_shortfall_95",
        "concentration_hhi",
        "variance_contributions",
    }
    if model_validation is not None:
        if not isinstance(response, dict) or set(response) != {"result"}:
            raise ValueError("模型验证响应缺少固定开发证据。")
        validate_model_validation_result(response["result"], model_validation)
        return
    if baseline is not None:
        if not isinstance(response, dict) or set(response) != {"result"}:
            raise ValueError("模型基线响应缺少固定结果。")
        validate_baseline_result(response["result"], baseline)
        return
    if backtest is not None:
        if not isinstance(response, dict) or set(response) != {"result"}:
            raise ValueError("固定回测响应缺少原生结果。")
        validate_backtest_result(response["result"], backtest)
        return
    if strategy is not None:
        if not isinstance(response, dict) or set(response) != {"result"}:
            raise ValueError("策略运行响应缺少技术结果。")
        validate_strategy_result(response["result"], strategy)
        return
    if factor is not None:
        if not isinstance(response, dict) or set(response) != {"result"}:
            raise ValueError("固定因子评估响应缺少结果。")
        validate_factor_result(response["result"], factor)
        return
    if dataset_check is not None:
        import re

        result = response.get("result") if isinstance(response, dict) else None
        if (
            not isinstance(result, dict)
            or set(response) != {"result"}
            or set(result)
            != {
                "contract",
                "configuration_id",
                "configuration_hash",
                "dataset_id",
                "snapshot_id",
                "policy_hash",
                "source_identity",
                "scope",
                "ready",
            }
            or result["contract"] != "wealth-os.dataset-check-result/v1"
            or any(
                result[k] != dataset_check[k]
                for k in ("configuration_id", "configuration_hash", "dataset_id", "policy_hash")
            )
            or result["source_identity"] != dataset_check["configuration"]["source_identity"]
            or not isinstance(result["snapshot_id"], str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", result["snapshot_id"])
            or result["scope"] != "universe_features"
            or result["ready"] is not True
        ):
            raise ValueError("公共就绪验证回执与冻结 Dataset 或策略不同。")
        return
    if dataset is not None:
        import re

        result = response.get("result") if isinstance(response, dict) else None
        config = dataset["configuration"]
        choice = config["selection"]
        expected_dataset = {
            "contract",
            "workspace_key",
            "configuration_id",
            "configuration_hash",
            "dataset_id",
            "snapshot_id",
            "source_identity",
            "source_versions",
            "standard_inputs",
            "components",
            "features",
            "labels",
            "symbols",
            "start",
            "end",
            "history_mode",
        }
        if (
            not isinstance(result, dict)
            or set(response) != {"result"}
            or set(result) != expected_dataset
            or result["contract"] != "wealth-os.dataset-result/v1"
            or any(
                result[k] != dataset[k]
                for k in ("workspace_key", "configuration_id", "configuration_hash")
            )
            or result["source_identity"] != config["source_identity"]
            or result["features"] != expected_dataset_features(choice)
            or any(result[k] != choice[k] for k in ("labels", "symbols", "start", "end"))
            or not all(
                isinstance(result[k], str) and re.fullmatch(r"sha256:[0-9a-f]{64}", result[k])
                for k in ("dataset_id", "snapshot_id")
            )
            or not isinstance(result["source_versions"], list)
            or not 1
            <= len(result["source_versions"])
            <= (512 if choice.get("observation_profile") else 64)
            or not isinstance(result["standard_inputs"], list)
            or len(result["standard_inputs"]) > 64
            or result["history_mode"] not in {"complete", "current_restated"}
            or (
                config["history_mode"] == "current_restated"
                and result["history_mode"] != "current_restated"
            )
            or (
                choice["required_history_mode"] == "complete"
                and result["history_mode"] != "complete"
            )
        ):
            raise ValueError("公共 Dataset 结果与宿主冻结选择不同。")
        for item in config["input_bindings"]:
            actual = {
                v["version_id"]
                for v in result["standard_inputs"]
                if v["data_name"] == item["data_name"]
            }
            if actual != {item["version_id"]}:
                raise ValueError("公共 Dataset 串用了未选择的同名标准版本。")
        return
    if preparation is not None:
        import re

        from app.domain.factor_observation_scope import observation_limits

        maximum_price_rows = (
            observation_limits(preparation.get("observation_profile")).price_rows
            if "plan_ids" in preparation
            else 62
        )
        expected_data = {
            "contract",
            "workspace_key",
            "plan_id",
            "version_id",
            "data_name",
            "history_mode",
            "source_identity",
            "physical_rows",
        }
        if "plan_ids" in preparation:
            expected_data.add("prepared_inputs")
        result = response.get("result") if isinstance(response, dict) else None
        if (
            not isinstance(response, dict)
            or set(response) != {"result"}
            or not isinstance(result, dict)
            or set(result) != expected_data
            or result["contract"]
            != (
                "wealth-os.data-preparation/v2"
                if "plan_ids" in preparation
                else "wealth-os.data-preparation/v1"
            )
            or result["workspace_key"] != preparation["workspace_key"]
            or result["source_identity"] != preparation["execution_environment_id"]
            or result["data_name"] != "daily_prices"
            or result["history_mode"] != "current_restated"
            or any(
                not isinstance(result[k], str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", result[k])
                for k in ("plan_id", "version_id")
            )
            or type(result["physical_rows"]) is not int
            or not 0 <= result["physical_rows"] <= maximum_price_rows
        ):
            raise ValueError("公共数据准备结果与冻结请求不一致。")
        if "plan_ids" in preparation:
            group = result["prepared_inputs"]
            plan_ids = preparation["plan_ids"]
            fixed_versions = preparation.get("fixed_versions", {})
            if not isinstance(group, dict) or set(group) != set(plan_ids) | set(fixed_versions):
                raise ValueError("准备输入组与固定计划不一致。")
            for name, item in group.items():
                if (
                    not isinstance(item, dict)
                    or set(item) != {"plan_id", "version_id"}
                    or item["plan_id"] != plan_ids.get(name)
                    or (name in fixed_versions and item["version_id"] != fixed_versions[name])
                    or not isinstance(item["version_id"], str)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", item["version_id"])
                ):
                    raise ValueError("准备依赖没有返回对应计划的精确版本。")
            if group["daily_prices"]["version_id"] != result["version_id"]:
                raise ValueError("准备输入组的主行情不一致。")
        return
    if not isinstance(response, dict) or set(response) != {"result"}:
        raise ValueError("候选结果协议无效。")
    result = response["result"]
    if not isinstance(result, dict) or set(result) != expected:
        raise ValueError("候选结果字段无效。")
    contributions = result["variance_contributions"]
    if not isinstance(contributions, dict) or set(contributions) != assets:
        raise ValueError("候选结果资产不一致。")
    values = [result[key] for key in expected - {"variance_contributions"}] + list(
        contributions.values()
    )
    if any(
        isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x)
        for x in values
    ):
        raise ValueError("候选结果包含无效数值。")
