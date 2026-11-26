"""策略 ProgramRun 的固定申请与有界展示契约。"""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from app.domain.risk_execution import canonical, content_hash
from app.domain.strategy_applications import StrategyPreflight

OPERATION = "strategy.run"
RESULT_CONTRACT = "wealth-os.strategy-result/v1"
NATIVE_CONTRACT = "wealth-quant.strategy-run-result/v3"
ARTIFACT_KIND = "strategy_run_result"
NATIVE_LIMIT = 24 * 1024
HASH = re.compile(r"sha256:[0-9a-f]{64}")


class StrategyRunInput(StrategyPreflight):
    application_id: UUID

    @classmethod
    def from_json(cls, body: str) -> "StrategyRunInput":
        value = cls.model_validate_json(body)
        if (
            value.snapshot_hash
            != StrategyPreflight.freeze(value.plan, value.snapshot).snapshot_hash
            or value.snapshot.artifact_id != value.snapshot.receipt.artifact_id
            or canonical(value.model_dump(mode="json")) != body
            or len(body.encode()) > 128 * 1024
        ):
            raise ValueError("策略运行输入与固定申请摘要不同或超出容量。")
        return value


@dataclass(frozen=True)
class StrategyRunSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str

    operation = OPERATION
    persist_result = True

    def __post_init__(self) -> None:
        StrategyRunInput.from_json(self.input_json)
        self.validate_identity()

    def validate_identity(self) -> None:
        if not HASH.fullmatch(self.environment_profile_id) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key
        ):
            raise ValueError("策略运行环境或幂等键不符合固定规格。")

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": self.operation,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
                "persist_result": True,
            }
        )


def validate_strategy_result(value: Any, inputs: StrategyRunInput) -> None:
    snapshot = inputs.snapshot
    expected_datasets = {
        item.name if snapshot.dataset_mode == "single" else slot: item.dataset_id
        for slot, item in snapshot.datasets.items()
    }
    portfolio = snapshot.portfolio.view_hash if snapshot.portfolio else None
    try:
        if (
            not isinstance(value, dict)
            or len(canonical(value).encode()) > NATIVE_LIMIT
            or value["schema_version"] != NATIVE_CONTRACT
            or not all(HASH.fullmatch(value[k]) for k in ("run_id", "record_hash"))
            or value["strategy_hash"] != snapshot.receipt.reference.implementation_hash
            or datetime.fromisoformat(value["logical_time"]) != snapshot.logical_time
            or type(value["signals"]) is not list
            or len(value["signals"]) > 32
            or value["status"] not in {"succeeded", "failed"}
            or not isinstance(value["steps"], list)
            or type(value["observed_elapsed_seconds"]) not in {float, int}
            or value["observed_elapsed_seconds"] < 0
            or not isinstance(value["fingerprint"], dict)
            or any(
                not HASH.fullmatch(value["fingerprint"][name])
                for name in ("input_bindings_hash", "environment_hash")
            )
        ):
            raise ValueError
        if snapshot.model_binding is not None:
            usage = value.get("usage")
            if (
                not isinstance(usage, dict)
                or type(usage.get("prediction_count")) is not int
                or usage["prediction_count"] != 1
            ):
                raise ValueError("已绑定模型的运行必须返回一项预测输入的原生证据。")
        if value["status"] == "failed":
            failure = value["failure"]
            if (
                value["signals"]
                or value["decision_hash"] is not None
                or not isinstance(failure, dict)
                or any(not isinstance(failure[name], str) for name in ("code", "stage"))
            ):
                raise ValueError
            return
        if not value["signals"] or value["failure"] or not HASH.fullmatch(value["decision_hash"]):
            raise ValueError
        for index, signal in enumerate(value["signals"]):
            decision = signal["decision"]
            if (
                not HASH.fullmatch(signal["signal_id"])
                or type(signal["decision_index"]) is not int
                or signal["decision_index"] != index
                or signal["run_id"] != value["run_id"]
                or signal["strategy_hash"] != value["strategy_hash"]
                or signal["dataset_inputs"] != expected_datasets
                or signal["portfolio_hash"] != portfolio
                or datetime.fromisoformat(signal["generated_at"]) != snapshot.logical_time
                or datetime.fromisoformat(signal["effective_at"]) != snapshot.logical_time
                or not isinstance(decision["kind"], str)
                or (decision["reason"] is not None and not isinstance(decision["reason"], str))
                or not isinstance(decision["values"], dict)
            ):
                raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("技术运行、信号身份或容量与冻结策略运行不同。") from error


def strategy_result_view(value: dict[str, Any]) -> dict[str, Any]:
    signals = []
    for signal in value["signals"]:
        decision = signal["decision"]
        targets = (
            decision["values"]
            if decision["kind"] in {"target_weights", "target_quantities", "buy", "sell"}
            else {}
        )
        signals.append(
            {
                "signal_id": signal["signal_id"],
                "decision_index": signal["decision_index"],
                "kind": decision["kind"],
                "reason": decision["reason"],
                "effective_at": signal["effective_at"],
                "targets": {key: str(item) for key, item in targets.items()},
                "dataset_inputs": signal["dataset_inputs"],
            }
        )
    failure = value["failure"]
    return {
        "contract": RESULT_CONTRACT,
        "technical_status": value["status"],
        "technical_run_id": value["run_id"],
        "record_hash": value["record_hash"],
        "decision_hash": value["decision_hash"],
        "strategy_hash": value["strategy_hash"],
        "logical_time": value["logical_time"],
        "fingerprint": value["fingerprint"],
        "elapsed_seconds": value["observed_elapsed_seconds"],
        "steps": len(value["steps"]),
        "signals": signals,
        "failure": {"code": failure["code"], "stage": failure["stage"]} if failure else None,
    }
