"""定义研究范围内的因子阶段、人工证据和变更约束。"""

from collections.abc import Mapping
from typing import Any, Literal

Stage = Literal[
    "candidate", "implemented", "validated", "approved", "monitoring", "paused", "deprecated"
]
Action = Literal["advance", "pause", "resume", "deprecate", "observe"]
EvidenceKind = Literal[
    "unit_tests", "golden_dataset", "holdout_review", "incremental", "robustness"
]

_NEXT: dict[Stage, Stage] = {
    "candidate": "implemented",
    "implemented": "validated",
    "validated": "approved",
    "approved": "monitoring",
}
_EVIDENCE: dict[Stage, tuple[EvidenceKind, ...]] = {
    "implemented": ("unit_tests", "golden_dataset"),
    "validated": ("holdout_review",),
    "approved": ("incremental", "robustness"),
}


def required_evidence(stage: Stage) -> tuple[EvidenceKind, ...]:
    return _EVIDENCE.get(_NEXT.get(stage, stage), ()) if stage in _NEXT else ()


def advance_stage(
    stage: Stage,
    study: Mapping[str, Any],
    evidence: Mapping[EvidenceKind, str],
    *,
    has_policy: bool,
) -> Stage:
    """在已绑定的实测报告与人工复核材料都具备后推进一阶段。"""
    target = _NEXT.get(stage)
    if target is None:
        raise ValueError("当前阶段不能推进。")
    if set(evidence) != set(required_evidence(stage)):
        raise ValueError("请登记该阶段要求的全部复核证据摘要。")
    metrics = study["metrics"]
    scope = study["scope"]
    timing_checked = metrics.get("timing_status") in {"passed", "excluded"}
    if target == "implemented" and not timing_checked:
        raise ValueError("原评估须有可核对的数据时点检查，才能确认计算完成。")
    if target == "validated" and (
        not scope.get("holdout_start")
        or metrics.get("rank_ic") is None
        or metrics["rank_ic"] <= 0
        or metrics.get("paired_count", 0) < 3
        or not timing_checked
    ):
        raise ValueError("原评估须有明确的留出区间、有效配对及符合申报方向的预测结果。")
    if target == "monitoring" and not has_policy:
        raise ValueError("开始监控时须设置复查间隔。")
    return target


def monitor_identity(scope: Mapping[str, Any]) -> dict[str, Any]:
    """后续观察继承研究口径，保留各观察窗口自己的日期和标准数据版本。"""
    return {
        key: value
        for key, value in scope.items()
        if key
        not in {
            "start",
            "end",
            "holdout_start",
            "sample_start",
            "sample_end",
            "sample_dates",
            "standard_versions",
        }
    }
