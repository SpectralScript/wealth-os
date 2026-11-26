"""宿主风险请求的有界输入与不可变身份；不计算量化指标。"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

OPERATION = "risk.calculate"


def canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def content_hash(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def freeze_risk_input(
    covariance: Mapping[str, Mapping[str, float]], weights: Mapping[str, float], annualization: int
) -> str:
    assets = set(weights)
    if not 1 <= len(assets) <= 64 or any(not item or len(item) > 80 for item in assets):
        raise ValueError("风险请求须包含 1—64 个资产，资产标识长度须为 1—80。")
    if set(covariance) != assets or any(set(row) != assets for row in covariance.values()):
        raise ValueError("协方差行列必须完整覆盖权重资产。")
    if (
        isinstance(annualization, bool)
        or not isinstance(annualization, int)
        or not 1 <= annualization <= 366
    ):
        raise ValueError("年化参数须为 1—366 的整数。")
    values = [*weights.values(), *(value for row in covariance.values() for value in row.values())]
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
        for value in values
    ):
        raise ValueError("风险输入必须使用有限数值。")
    if any(value < 0 for value in weights.values()):
        raise ValueError("当前风险操作不支持负权重。")
    return canonical(
        {
            "covariance": {
                asset: {key: float(value) for key, value in row.items()}
                for asset, row in covariance.items()
            },
            "weights": {key: float(value) for key, value in weights.items()},
            "annualization_factor": annualization,
            "covariance_scale": "daily",
            "allow_short": False,
        }
    )


@dataclass(frozen=True)
class ExecutionSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str
    persist_result: bool = False

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key):
            raise ValueError("幂等键须为 1—128 个有效标识字符。")
        if not isinstance(self.persist_result, bool):
            raise ValueError("结果保存选项必须是布尔值。")
        value = json.loads(self.input_json)
        expected = freeze_risk_input(
            value["covariance"], value["weights"], value["annualization_factor"]
        )
        if expected != self.input_json:
            raise ValueError("输入快照不符合固定风险契约。")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.environment_profile_id):
            raise ValueError("执行环境配置身份无效。")

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": OPERATION,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
                **({"persist_result": True} if self.persist_result else {}),
            }
        )
