"""固定 Dataset 的宿主作业输入；不读取或计算量化表格。"""

import json
import re
from dataclasses import dataclass
from typing import Any

from app.domain.risk_execution import canonical, content_hash

OPERATION = "dataset.create"


def freeze_dataset_input(
    configuration_id: str, configuration_hash: str, snapshot: dict[str, Any]
) -> str:
    if snapshot.get("contract") not in {
        "wealth-os.input-configuration/v2",
        "wealth-os.input-configuration/v3",
    }:
        raise ValueError("旧配置没有冻结完整输入组，请另冻新配置。")
    if not snapshot.get("input_bindings") or snapshot.get("missing_inputs"):
        raise ValueError("所选定义仍缺精确授权依赖，请先准备完整输入组。")
    values = {
        "contract": "wealth-os.dataset-execution/v1",
        "configuration_id": configuration_id,
        "configuration_hash": configuration_hash,
        "configuration": snapshot,
    }
    values["workspace_key"] = content_hash(values)
    frozen = canonical(values)
    if len(frozen.encode()) > 65536:
        raise ValueError("Dataset 作业输入超过 64 KiB。")
    return frozen


@dataclass(frozen=True)
class DatasetSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str
    persist_result: bool = False

    def __post_init__(self) -> None:
        value = json.loads(self.input_json)
        if (
            freeze_dataset_input(
                value["configuration_id"], value["configuration_hash"], value["configuration"]
            )
            != self.input_json
            or self.persist_result
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.environment_profile_id)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key)
        ):
            raise ValueError("Dataset 作业未按宿主冻结契约登记。")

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
