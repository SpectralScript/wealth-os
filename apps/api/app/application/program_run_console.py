"""本人运行控制台的只读投影；不改变领域状态，不推测算法进度。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from app.application.program_run_recovery import TRANSIENT_CODES
from app.application.program_runs import ExecutionRecord

FAILURE_CODES = TRANSIENT_CODES | {
    "input_invalid",
    "input_not_ready",
    "factor_no_samples",
    "environment_mismatch",
    "memory_limit",
    "resource_limit",
    "output_limit",
    "artifact_invalid",
    "execution_failed",
    "execution_cancelled",
    "data_archive_missing",
    "source_unavailable",
    "data_access_conflict",
}


def failure_code(code: str | None) -> str | None:
    return code if code in FAILURE_CODES else "execution_failed" if code else None


def summary(
    record: ExecutionRecord, now: datetime, *, include_strategy_name: bool = False
) -> dict[str, Any]:
    run = record.run
    attempt = run.current_attempt
    if run.terminal:
        phase = run.status.value.lower()
    elif run.cancel_request is not None:
        phase = "cancelling"
    elif attempt.status.value == "QUEUED":
        phase = "retry_wait" if attempt.number > 1 else "queued"
    else:
        phase = "executing"
    queued_ms = sum(
        max(0, int(((a.started_at or a.finished_at or now) - a.queued_at).total_seconds() * 1000))
        for a in run.attempts
    )
    execution_ms = sum(
        max(0, int(((a.finished_at or now) - a.started_at).total_seconds() * 1000))
        for a in run.attempts
        if a.started_at is not None
    )
    code = failure_code(run.failures[-1].code if run.failures else None)
    factor_evaluation = None
    fixed_strategy = None
    if run.runner.name == "factor.evaluate":
        inputs = json.loads(record.input_json)
        factor_evaluation = {
            "factor": inputs["factor"],
            "horizon": inputs["parameters"]["horizon"],
            "direction": inputs["parameters"]["direction"],
        }
    if run.runner.name == "backtest.fixed":
        inputs = json.loads(record.input_json)
        fixed_strategy = {"name": inputs["strategy_name"], "version": inputs["strategy_version"]}
    if include_strategy_name and run.runner.name == "strategy.run":
        package = json.loads(record.input_json)["snapshot"]["receipt"]["package"]
        fixed_strategy = {"name": package["name"], "version": package["version"]}
    return {
        "fixed_strategy": fixed_strategy,
        "factor_evaluation": factor_evaluation,
        "run_id": run.run_id,
        "operation": run.runner.name,
        "status": run.status.value,
        "phase": phase,
        "attempt_number": attempt.number,
        "max_attempts": run.max_attempts,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "finished_at": run.finished_at,
        "queue_ms": queued_ms,
        "execution_ms": execution_ms,
        "retry_not_before": attempt.retry_not_before,
        "persist_result": record.persist_result,
        "has_result": record.result_reference is not None,
        "retry_of_run_id": run.retry_of_run_id,
        "failure_code": code,
        "can_cancel": not run.terminal and run.cancel_request is None,
        "can_retry": run.status.value == "CANCELLED"
        or run.status.value == "FAILED"
        and code in TRANSIENT_CODES,
        "lock_version": run.lock_version,
    }


def detail(record: ExecutionRecord, now: datetime) -> dict[str, Any]:
    environment = json.loads(record.environment_json)
    reference = record.result_reference
    return {
        "summary": summary(record, now, include_strategy_name=True),
        "sampled_at": now,
        "input_snapshot": json.loads(record.input_json),
        "environment": {
            "dependency_mode": environment.get("dependency_mode", "historical_wheel"),
            **{
                key: environment.get(key)
                for key in (
                    "profile_id",
                    "execution_environment_id",
                    "wealth_quant_version",
                    "python",
                    "platform",
                    "wheel_sha256",
                    "source_commit",
                    "source_tree_sha256",
                    "dependency_lock_sha256",
                )
            },
        },
        "fingerprint": record.run.fingerprint,
        "configuration_hash": record.run.configuration_hash,
        "environment_hash": record.run.environment_hash,
        "recovery_attempts": record.recovery_attempts,
        "projection_version": record.projection_version,
        "result_projection": record.result_projection,
        "result_reference": None
        if reference is None
        else {
            key: reference[key]
            for key in (
                "artifact_hash",
                "manifest_hash",
                "kind",
                "media_type",
                "byte_count",
            )
        },
        "attempts": [
            {
                "number": a.number,
                "status": a.status.value,
                "queued_at": a.queued_at,
                "started_at": a.started_at,
                "finished_at": a.finished_at,
                "retry_not_before": a.retry_not_before,
                "failure_code": failure_code(a.failure.code if a.failure else None),
            }
            for a in record.run.attempts
        ],
    }
