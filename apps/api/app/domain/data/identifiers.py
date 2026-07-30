"""数据平台跨层共享的稳定标识。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import ClassVar

_KEY_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


@dataclass(frozen=True, order=True, slots=True)
class _StableKey:
    value: str

    max_length: ClassVar[int] = 128
    label: ClassVar[str] = "key"

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError(f"{self.label} 必须是字符串。")
        if not 1 <= len(self.value) <= self.max_length:
            raise ValueError(f"{self.label} 长度必须在 1 到 {self.max_length} 之间。")
        if _KEY_PATTERN.fullmatch(self.value) is None:
            raise ValueError(f"{self.label} 必须使用小写 snake_case，且只能包含 ASCII 字母和数字。")

    def __str__(self) -> str:
        return self.value

    def to_canonical_value(self) -> str:
        return self.value


class AssetKey(_StableKey):
    """跨环境稳定且永不复用的数据资产标识。"""

    label = "asset_key"


class SourceKey(_StableKey):
    """环境内稳定的已配置数据来源标识。"""

    max_length = 96
    label = "source_key"


class StreamKey(_StableKey):
    """环境内稳定的来源数据流标识。"""

    label = "stream_key"


class DefinitionCode(_StableKey):
    """代码注册表中的稳定物化定义标识。"""

    label = "definition_code"


class ConnectorCode(_StableKey):
    """跨环境稳定的 SourceConnector 类型标识。"""

    max_length = 96
    label = "connector_code"


class CapabilityCode(_StableKey):
    """跨 Connector 可比较的原始数据能力标识。"""

    max_length = 96
    label = "capability_code"


class ConnectorImplementationRef(_StableKey):
    """受控 Connector registry key，不是 Python import path。"""

    max_length = 96
    label = "implementation_ref"


class TransformRegistryKey(_StableKey):
    """受控转换函数 registry key，不是 Python import path 或用户代码。"""

    max_length = 128
    label = "transform_ref"


class PartitionPlannerRegistryKey(_StableKey):
    """受控分区规划器 registry key。"""

    max_length = 128
    label = "partition_planner_ref"


class AssetCheckCode(_StableKey):
    """跨定义稳定的资产检查代码。"""

    max_length = 96
    label = "asset_check_code"


class AssetCheckEvaluatorRef(_StableKey):
    """受控资产检查器 registry key，不是 Python import path 或用户代码。"""

    max_length = 128
    label = "asset_check_evaluator_ref"


class AutomationPolicyKey(_StableKey):
    """跨修订稳定的自动化政策标识。"""

    max_length = 128
    label = "automation_policy_key"


class TaskKey(_StableKey):
    """Run 内稳定、可用于幂等恢复的逻辑任务标识。"""

    max_length = 160
    label = "task_key"


@dataclass(frozen=True, order=True, slots=True)
class ContractVersion:
    """从 1 开始单调递增的数据契约版本。"""

    value: int

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise TypeError("contract_version 必须是整数。")
        if not 1 <= self.value <= 2_147_483_647:
            raise ValueError("contract_version 必须在 1 到 2147483647 之间。")

    def __int__(self) -> int:
        return self.value

    def __str__(self) -> str:
        return str(self.value)

    def to_canonical_value(self) -> int:
        return self.value
