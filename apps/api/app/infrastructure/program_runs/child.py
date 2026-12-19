"""候选解释器入口：校验固定调用代码与源码，调用唯一 Gateway，返回有界宿主 DTO。"""

from __future__ import annotations

import hashlib
import json
import platform
import resource
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path


def run() -> dict[str, object]:
    payload = json.loads(sys.stdin.read(1048576))
    profile = payload["environment"]
    api_root = Path(__file__).resolve().parents[3]
    environment = Path(sys.argv[1]).resolve()
    code = profile["code_sha256"]
    for relative, expected in code.items():
        path = (api_root / relative).resolve()
        if (
            not path.is_relative_to(api_root / "app")
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            return {"error": "environment_mismatch"}
    adapter = hashlib.sha256(
        json.dumps(code, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if adapter != profile["adapter_hash"]:
        return {"error": "environment_mismatch"}
    sys.path.insert(0, str(api_root))
    from app.application.quant_gateway import (
        QuantDataPreparationRequest,
        QuantDatasetInspectionRequest,
        QuantDatasetNotReadyError,
        QuantDatasetRequest,
        QuantFactorEvaluationRequest,
        QuantFactorNoSamplesError,
        QuantGatewayArtifactError,
        QuantGatewayDependencyError,
        QuantGatewayIncompatibleError,
        QuantGatewayInputError,
        QuantRiskRequest,
    )
    from app.domain.strategy_versions import StrategyPackageError
    from app.infrastructure.wealth_quant import WealthQuantGateway

    try:
        from app.infrastructure.wealth_quant.source import verify_source_runtime

        if (
            platform.python_version() != profile["python"]
            or sys.platform + "-" + platform.machine() != profile["platform"]
        ):
            return {"error": "environment_mismatch"}
        current = verify_source_runtime(environment, profile["execution_environment_id"])
        if (
            profile.get("dependency_mode") != "source"
            or current["git_commit"] != profile["source_commit"]
            or current["source_tree_sha256"] != profile["source_tree_sha256"]
        ):
            return {"error": "environment_mismatch"}
        gateway = WealthQuantGateway(
            runtime_root="/data-root"
            if profile["operation"]
            in {
                "data.prepare",
                "dataset.create",
                "dataset.check",
                "factor.evaluate",
                "strategy.run",
                "model.baseline",
                "model.validate",
            }
            else "/candidate/storage/work",
            environment_root=environment,
            expected_environment_id=profile["execution_environment_id"],
        )
        factor_evaluation = profile["operation"] == "factor.evaluate"
        fixed_backtest = profile["operation"] == "backtest.fixed"
        strategy_run = profile["operation"] == "strategy.run"
        baseline = profile["operation"] == "model.baseline"
        model_validation = profile["operation"] == "model.validate"
        io = payload.get("artifact_request")
        if io:
            from datetime import datetime

            if model_validation:
                save, read = gateway.save_model_validation, gateway.read_model_validation
            elif baseline:
                save, read = gateway.save_model_baseline, gateway.read_model_baseline
            elif fixed_backtest:
                save, read = gateway.save_fixed_backtest, gateway.read_fixed_backtest
            elif strategy_run:
                save, read = gateway.save_strategy_result, gateway.read_strategy_result
            elif factor_evaluation:
                save, read = gateway.save_factor_result, gateway.read_factor_result
            else:
                save, read = gateway.save_risk_result, gateway.read_risk_result
            if io["action"] == "save":
                reference = save(
                    io["value"],
                    store_root=Path("/result-store"),
                    created_at=datetime.fromisoformat(io["created_at"]),
                    metadata=io["metadata"],
                )
                # 写后由公共 reader 核验，不以 writer 返回引用冒充落盘成功。
                if read(reference, store_root=Path("/result-store")) != io["value"]:
                    return {"error": "artifact_invalid"}
                return {"artifact_reference": reference}
            if io["action"] == "read":
                return {"artifact_payload": read(io["reference"], store_root=Path("/result-store"))}
            return {"error": "artifact_invalid"}
        values = payload["input"]
        if model_validation:
            from app.domain.execution_identity import canonical
            from app.domain.model_validation import ModelValidationInput

            return {
                "result": gateway.run_model_validation(
                    ModelValidationInput.from_json(canonical(values)),
                    source_store=Path("/result-store"),
                    scratch=Path("/candidate/storage/work"),
                )
            }
        if baseline:
            from app.domain.execution_identity import canonical
            from app.domain.model_baseline import ModelBaselineInput

            return {
                "result": gateway.run_model_baseline(
                    ModelBaselineInput.from_json(canonical(values)),
                    scratch=Path("/candidate/storage/work"),
                )
            }
        if fixed_backtest:
            from app.domain.execution_identity import canonical
            from app.domain.fixed_backtest import FixedBacktestInput

            return {
                "result": gateway.run_fixed_backtest(
                    FixedBacktestInput.from_json(canonical(values)),
                    source_store=Path("/result-store"),
                    scratch=Path("/candidate/storage/work"),
                )
            }
        if strategy_run:
            from app.domain.execution_identity import canonical
            from app.domain.strategy_runs import StrategyRunInput
            from app.infrastructure.strategy_packages import StrategyPackages

            inputs = StrategyRunInput.from_json(canonical(values))
            scratch = Path("/candidate/storage/work")
            packages = StrategyPackages(Path("/strategy-packages"))
            with (
                redirect_stdout(sys.stderr),
                packages.load(
                    gateway, inputs.snapshot.receipt, scratch=scratch, rebind_runtime=True
                ) as entry,
            ):
                return {
                    "result": gateway.run_strategy(
                        entry,
                        inputs,
                        scratch=scratch,
                        source_store=Path("/result-store")
                        if inputs.snapshot.model_binding
                        else None,
                    )
                }
        if factor_evaluation:
            from app.domain.execution_identity import canonical

            return {
                "result": gateway.evaluate_factor(QuantFactorEvaluationRequest(canonical(values)))
            }
        if profile["operation"] == "dataset.check":
            from app.domain.dataset_readiness import require_frozen_policy
            from app.domain.execution_identity import canonical

            report = gateway.require_dataset_ready(
                QuantDatasetInspectionRequest(
                    values["dataset_id"],
                    values["workspace_key"],
                    canonical(require_frozen_policy(values["configuration"])),
                )
            )
            return {
                "result": {
                    "contract": "wealth-os.dataset-check-result/v1",
                    "configuration_id": values["configuration_id"],
                    "configuration_hash": values["configuration_hash"],
                    "dataset_id": report["dataset_id"],
                    "snapshot_id": report["snapshot_id"],
                    "policy_hash": values["policy_hash"],
                    "source_identity": report["source_identity"],
                    "scope": "universe_features",
                    "ready": True,
                }
            }
        if profile["operation"] == "dataset.create":
            return {
                "result": dict(
                    gateway.create_dataset(
                        QuantDatasetRequest(
                            json.dumps(
                                values, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                            )
                        )
                    )
                )
            }
        if profile["operation"] == "data.prepare":
            return {
                "result": dict(
                    gateway.prepare_data(
                        QuantDataPreparationRequest(
                            json.dumps(
                                values, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                            )
                        )
                    )
                )
            }
        if profile["operation"] == "portfolio.adjust":
            from app.domain.adjustment_proposals import AdjustmentInput

            adjustment = AdjustmentInput.model_validate(values)
            return {"result": gateway.propose_adjustments(adjustment).model_dump(mode="json")}
        result = gateway.calculate_risk(
            QuantRiskRequest(
                values["covariance"],
                values["weights"],
                values["annualization_factor"],
            )
        )
        return {
            "result": {
                "daily_variance": result.daily_variance,
                "annualized_volatility": result.annualized_volatility,
                "daily_var_95": result.daily_var_95,
                "daily_expected_shortfall_95": result.daily_expected_shortfall_95,
                "concentration_hhi": result.concentration_hhi,
                "variance_contributions": dict(result.variance_contributions),
            }
        }
    except QuantFactorNoSamplesError:
        return {"error": "factor_no_samples"}
    except QuantDatasetNotReadyError:
        return {"error": "input_not_ready"}
    except (QuantGatewayArtifactError, StrategyPackageError):
        return {"error": "artifact_invalid"}
    except QuantGatewayInputError:
        return {
            "error": "data_archive_missing"
            if profile["operation"] == "data.prepare"
            else "input_invalid"
        }
    except (
        QuantGatewayDependencyError,
        QuantGatewayIncompatibleError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ImportError,
    ):
        return {"error": "environment_mismatch"}


if __name__ == "__main__":
    started = time.monotonic()
    try:
        response = run()
    except Exception:
        response = {"error": "execution_failed"}
    usage = resource.getrusage(resource.RUSAGE_SELF)
    response["runtime"] = {
        "elapsed_seconds": time.monotonic() - started,
        "cpu_seconds": usage.ru_utime + usage.ru_stime,
        "peak_rss_bytes": usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024),
    }
    print(json.dumps(response, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
