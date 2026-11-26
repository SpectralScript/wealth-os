"""冻结检查策略和 Dataset 消费请求；质量判断只由公共库给出。"""

import json
import re
from dataclasses import dataclass
from typing import Any

from app.domain.risk_execution import canonical, content_hash

POLICY_CONTRACT = "wealth-os.readiness-policy/v1"
OPERATION = "dataset.check"


def freeze_policy(profile: str, policy: dict[str, Any]) -> dict[str, Any]:
    if profile not in {"standard", "complete_history"} or set(policy) != {
        "minimum_coverage",
        "minimum_eligible_samples_per_year",
        "require_complete_history",
    }:
        raise ValueError("公共就绪策略的名称或字段不符合当前契约。")
    value = {
        "contract": POLICY_CONTRACT,
        "profile": profile,
        "scope": "universe_features",
        "policy": policy,
    }
    return {**value, "policy_hash": "sha256:" + content_hash(value)}


def require_frozen_policy(snapshot: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("contract") != "wealth-os.input-configuration/v3":
        raise ValueError("旧配置没有冻结质量策略，请保留原输入并另冻新配置。")
    try:
        policy = snapshot["readiness_policy"]
        if (
            not isinstance(policy, dict)
            or freeze_policy(policy["profile"], policy["policy"]) != policy
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("冻结质量策略的身份不一致，不能使用临时阈值或绕过参数。") from error
    return dict(policy)


def freeze_check_input(
    configuration_id: str,
    configuration_hash: str,
    snapshot: dict[str, Any],
    dataset_id: str,
    workspace_key: str,
) -> str:
    policy = require_frozen_policy(snapshot)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", dataset_id) or not re.fullmatch(
        r"[0-9a-f]{64}", workspace_key
    ):
        raise ValueError("就绪验证须绑定已保存的精确 Dataset。")
    value = {
        "contract": "wealth-os.dataset-check/v1",
        "configuration_id": configuration_id,
        "configuration_hash": configuration_hash,
        "configuration": snapshot,
        "dataset_id": dataset_id,
        "workspace_key": workspace_key,
        "policy_hash": policy["policy_hash"],
    }
    frozen = canonical(value)
    if len(frozen.encode()) > 65536:
        raise ValueError("Dataset 验证请求超过 64 KiB。")
    return frozen


@dataclass(frozen=True)
class DatasetCheckSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str
    persist_result: bool = False

    def __post_init__(self) -> None:
        value = json.loads(self.input_json)
        if (
            freeze_check_input(
                value["configuration_id"],
                value["configuration_hash"],
                value["configuration"],
                value["dataset_id"],
                value["workspace_key"],
            )
            != self.input_json
            or self.persist_result
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.environment_profile_id)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key)
        ):
            raise ValueError("就绪验证未按冻结输入与策略登记。")

    @property
    def operation(self) -> str:
        return OPERATION

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": OPERATION,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
            }
        )
