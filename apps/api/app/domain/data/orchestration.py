"""运行创建时相互正交的领域维度。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

_POLICY_REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")


class TriggerOrigin(StrEnum):
    """谁或什么机制创建 Run。"""

    MANUAL = "manual"
    AUTOMATION = "automation"


class SelectionMode(StrEnum):
    """如何选择本次运行的输入范围。"""

    INCREMENTAL = "incremental"
    RANGE = "range"
    PARTITIONS = "partitions"
    REPLAY = "replay"


class RunTarget(StrEnum):
    """本次运行执行到数据闭环的哪个阶段。"""

    END_TO_END = "end_to_end"
    EXTRACT_ONLY = "extract_only"
    MATERIALIZE_ONLY = "materialize_only"
    CHECK_ONLY = "check_only"
    PUBLISH_EXISTING = "publish_existing"


class MaterializationKind(StrEnum):
    """物化定义的实现类别。"""

    INGESTION = "ingestion"
    TRANSFORMATION = "transformation"
    IMPORT = "import"
    DOCUMENT = "document"


@dataclass(frozen=True, slots=True)
class RunIntent:
    """创建 Run 时冻结的正交选择，不包含执行状态。"""

    trigger_origin: TriggerOrigin
    selection_mode: SelectionMode
    run_target: RunTarget
    materialization_kind: MaterializationKind
    automation_policy_ref: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.trigger_origin, TriggerOrigin):
            raise TypeError("trigger_origin 必须是 TriggerOrigin。")
        if not isinstance(self.selection_mode, SelectionMode):
            raise TypeError("selection_mode 必须是 SelectionMode。")
        if not isinstance(self.run_target, RunTarget):
            raise TypeError("run_target 必须是 RunTarget。")
        if not isinstance(self.materialization_kind, MaterializationKind):
            raise TypeError("materialization_kind 必须是 MaterializationKind。")
        if self.trigger_origin is TriggerOrigin.MANUAL:
            if self.automation_policy_ref is not None:
                raise ValueError("手工运行不能绑定临时 AutomationPolicy。")
            return
        if (
            not isinstance(self.automation_policy_ref, str)
            or not 1 <= len(self.automation_policy_ref) <= 128
            or _POLICY_REFERENCE_PATTERN.fullmatch(self.automation_policy_ref) is None
        ):
            raise ValueError("自动运行必须冻结有效的 automation_policy_ref。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "trigger_origin": self.trigger_origin,
            "selection_mode": self.selection_mode,
            "run_target": self.run_target,
            "materialization_kind": self.materialization_kind,
            "automation_policy_ref": self.automation_policy_ref,
        }
