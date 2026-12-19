"""服务端源码环境目录；请求仅选择摘要，不接收源码路径、凭证或环境正文。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.application.program_runs import ExecutionEnvironmentError
from app.domain.execution_identity import canonical, content_hash
from app.infrastructure.wealth_quant.source import verify_source_runtime

CATALOG = Path(__file__).with_name("catalog.json")
API_ROOT = Path(__file__).resolve().parents[3]
CODE = (
    "app/__init__.py",
    "app/application/__init__.py",
    "app/application/quant_gateway.py",
    "app/infrastructure/__init__.py",
    "app/infrastructure/wealth_quant/__init__.py",
    "app/infrastructure/wealth_quant/gateway.py",
    "app/infrastructure/wealth_quant/source.py",
    "app/infrastructure/program_runs/child.py",
)
PREPARATION_CODE = (
    "app/application/data_preparation.py",
    "app/domain/data_preparation.py",
    "app/domain/risk_execution.py",
    "app/infrastructure/wealth_quant/data_preparation.py",
    "app/infrastructure/wealth_quant/fixed_data.py",
    "app/infrastructure/program_runs/preparation.py",
    "app/infrastructure/program_runs/process.py",
    "app/infrastructure/program_runs/worker.py",
    "app/infrastructure/program_runs/isolation.py",
)
DATASET_CODE = (
    "app/application/dataset_execution.py",
    "app/application/input_configuration.py",
    "app/domain/dataset_execution.py",
    "app/domain/input_configuration.py",
    "app/infrastructure/wealth_quant/dataset_execution.py",
    "app/infrastructure/wealth_quant/input_configuration.py",
    "app/models/input_configuration.py",
    "app/models/fixed_data.py",
    "app/application/dataset_readiness.py",
    "app/domain/dataset_readiness.py",
    "app/infrastructure/wealth_quant/dataset_inspection.py",
)


FACTOR_CODE = (
    "app/application/factor_execution.py",
    "app/domain/factor_execution.py",
    "app/infrastructure/wealth_quant/factor_execution.py",
    "app/infrastructure/program_runs/results.py",
)


STRATEGY_CODE = (
    "app/domain/model_adoption.py",
    "app/application/model_adoptions.py",
    "app/infrastructure/wealth_quant/model_baseline.py",
    "app/domain/strategy_applications.py",
    "app/domain/strategy_runs.py",
    "app/domain/strategy_versions.py",
    "app/application/strategy_applications.py",
    "app/application/strategy_versions.py",
    "app/infrastructure/strategy_packages.py",
    "app/infrastructure/wealth_quant/dataset_execution.py",
    "app/infrastructure/wealth_quant/strategy_execution.py",
    "app/infrastructure/program_runs/strategy.py",
    "app/infrastructure/program_runs/results.py",
)


BACKTEST_CODE = (
    "app/domain/fixed_backtest.py",
    "app/infrastructure/program_runs/fixed_backtest.py",
    "app/infrastructure/wealth_quant/backtest_market.py",
    "app/infrastructure/wealth_quant/fixed_backtest.py",
)


BASELINE_CODE = (
    "app/domain/model_baseline.py",
    "app/domain/model_experiments.py",
    "app/application/model_experiments.py",
    "app/infrastructure/program_runs/model_baseline.py",
    "app/infrastructure/program_runs/results.py",
    "app/infrastructure/wealth_quant/model_baseline.py",
    "app/infrastructure/wealth_quant/model_experiment.py",
    "app/infrastructure/wealth_quant/dataset_execution.py",
)


ADJUSTMENT_CODE = (
    "app/domain/adjustment_proposals.py",
    "app/domain/portfolio_risk.py",
    "app/domain/portfolio_opening.py",
    "app/domain/risk_execution.py",
    "app/infrastructure/program_runs/process.py",
)

MODEL_VALIDATION_CODE = (
    "app/domain/model_validation.py",
    "app/infrastructure/program_runs/model_validation.py",
    "app/infrastructure/wealth_quant/model_validation.py",
)


class FixedEnvironmentCatalog:
    def entries(self) -> list[dict[str, Any]]:
        try:
            catalog = json.loads(CATALOG.read_text())
            if catalog["schema_version"] != "wealth-os.execution-environment-catalog/v2":
                raise ValueError("源码环境目录版本无效。")
            identity = verify_source_runtime()
            result = []
            for item in catalog["environments"]:
                code = {
                    name: hashlib.sha256((API_ROOT / name).read_bytes()).hexdigest()
                    for name in (
                        *CODE,
                        *(
                            PREPARATION_CODE
                            if item["operation"]
                            in {
                                "data.prepare",
                                "dataset.create",
                                "dataset.check",
                                "factor.evaluate",
                                "strategy.run",
                                "backtest.fixed",
                                "model.baseline",
                                "model.validate",
                            }
                            else ()
                        ),
                        *(
                            DATASET_CODE
                            if item["operation"]
                            in {"dataset.create", "dataset.check", "factor.evaluate"}
                            else ()
                        ),
                        *(ADJUSTMENT_CODE if item["operation"] == "portfolio.adjust" else ()),
                        *(FACTOR_CODE if item["operation"] == "factor.evaluate" else ()),
                        *(
                            STRATEGY_CODE
                            if item["operation"] in {"strategy.run", "backtest.fixed"}
                            else ()
                        ),
                        *(BACKTEST_CODE if item["operation"] == "backtest.fixed" else ()),
                        *(
                            BASELINE_CODE
                            if item["operation"] in {"model.baseline", "model.validate"}
                            else ()
                        ),
                        *(MODEL_VALIDATION_CODE if item["operation"] == "model.validate" else ()),
                    )
                }
                profile = {
                    **item,
                    **identity,
                    "source_commit": identity["git_commit"],
                    "code_sha256": code,
                    "adapter_hash": content_hash(code),
                    "isolation_entry_sha256": hashlib.sha256(
                        (
                            API_ROOT / "app/infrastructure/program_runs/container_entry.py"
                        ).read_bytes()
                    ).hexdigest(),
                }
                profile["profile_id"] = "sha256:" + content_hash(profile)
                result.append(profile)
            return result
        except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
            raise ExecutionEnvironmentError(
                "源码执行环境不可用，请核对工作树、依赖锁和调用代码。"
            ) from error

    def resolve(self, profile_id: str) -> str:
        for item in self.entries():
            if item["profile_id"] == profile_id:
                return canonical(item)
        raise ExecutionEnvironmentError("执行环境未列入当前目录或源码已漂移，请重新选择后提交。")
