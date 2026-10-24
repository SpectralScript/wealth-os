"""候选解释器入口：校验固定调用代码与源码，调用唯一 Gateway，返回有界宿主 DTO。"""

from __future__ import annotations

import hashlib
import json
import platform
import resource
import sys
import time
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
        QuantGatewayArtifactError,
        QuantGatewayDependencyError,
        QuantGatewayIncompatibleError,
        QuantGatewayInputError,
        QuantRiskRequest,
    )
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
            if profile["operation"] == "data.prepare"
            else "/candidate/storage/work",
            environment_root=environment,
            expected_environment_id=profile["execution_environment_id"],
        )
        io = payload.get("artifact_request")
        if io:
            from datetime import datetime

            if io["action"] == "save":
                reference = gateway.save_risk_result(
                    io["value"],
                    store_root=Path("/result-store"),
                    created_at=datetime.fromisoformat(io["created_at"]),
                    metadata=io["metadata"],
                )
                # 写后由公共 reader 核验，不以 writer 返回引用冒充落盘成功。
                if (
                    gateway.read_risk_result(reference, store_root=Path("/result-store"))
                    != io["value"]
                ):
                    return {"error": "artifact_invalid"}
                return {"artifact_reference": reference}
            if io["action"] == "read":
                return {
                    "artifact_payload": gateway.read_risk_result(
                        io["reference"], store_root=Path("/result-store")
                    )
                }
            return {"error": "artifact_invalid"}
        values = payload["input"]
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
    except QuantGatewayArtifactError:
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
