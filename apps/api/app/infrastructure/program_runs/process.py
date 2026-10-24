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
                    validate_response(response, set(json.loads(record.input_json)["weights"]))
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
        preparation=values if record.run.runner.name == "data.prepare" else None,
    )


def validate_response(
    response: Any, assets: set[str], *, preparation: dict[str, Any] | None = None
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
    if isinstance(response, dict) and set(response) == {"artifact_reference"}:
        ref = response["artifact_reference"]
        if (
            not isinstance(ref, dict)
            or ref.get("kind") != "risk_report"
            or ref.get("media_type") != "application/json"
            or isinstance(ref.get("byte_count"), bool)
            or not isinstance(ref.get("byte_count"), int)
            or not 0 <= ref["byte_count"] <= 32768
        ):
            raise ValueError("公共结果引用无效。")
        return
    if isinstance(response, dict) and set(response) == {"artifact_payload"}:
        validate_response({"result": response["artifact_payload"]}, assets)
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
        }
    ):
        return
    expected = {
        "daily_variance",
        "annualized_volatility",
        "daily_var_95",
        "daily_expected_shortfall_95",
        "concentration_hhi",
        "variance_contributions",
    }
    if preparation is not None:
        import re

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
        result = response.get("result") if isinstance(response, dict) else None
        if (
            not isinstance(response, dict)
            or set(response) != {"result"}
            or not isinstance(result, dict)
            or set(result) != expected_data
            or result["contract"] != "wealth-os.data-preparation/v1"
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
            or not 0 <= result["physical_rows"] <= 62
        ):
            raise ValueError("公共数据准备结果与冻结请求不一致。")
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
