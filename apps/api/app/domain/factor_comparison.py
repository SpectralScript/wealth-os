"""只比较冻结口径和库报告的样本覆盖。"""

from typing import Any


def compatibility_differences(left: dict[str, Any], right: dict[str, Any]) -> list[str]:
    left_input, right_input = left["input"], right["input"]
    differences = [
        label
        for label, path in (
            ("固定 Dataset", ("dataset_id",)),
            ("固定快照", ("snapshot_id",)),
            ("证券范围", ("selection", "symbols")),
            ("样本起日", ("selection", "start")),
            ("样本止日", ("selection", "end")),
            ("股票池口径", ("selection", "universe")),
            ("收益周期", ("parameters", "horizon")),
            ("收益标签", ("label",)),
            ("收益标签定义", ("label_definition_hash",)),
            ("因子方向", ("parameters", "direction")),
            ("分组数", ("parameters", "groups")),
            ("历史口径", ("history_mode",)),
            ("就绪策略", ("policy_hash",)),
            ("源码执行环境", ("source_identity",)),
        )
        if _at(left_input, path) != _at(right_input, path)
    ]
    if sorted_inputs(left_input) != sorted_inputs(right_input):
        differences.append("固定标准数据版本或读取计划")
    if _ic_coverage(left) != _ic_coverage(right):
        differences.append("IC 的有效截面或观测数")
    if {p["cross_section"] for p in left["group_series"]} != {
        p["cross_section"] for p in right["group_series"]
    }:
        differences.append("分组收益的有效截面")
    if left["summary"]["paired_count"] != right["summary"]["paired_count"]:
        differences.append("有效配对数")
    if left["excluded_sections"].keys() != right["excluded_sections"].keys():
        differences.append("库报告的排除截面")
    return differences


def _at(values: dict[str, Any], path: tuple[str, ...]) -> object:
    value: Any = values
    for key in path:
        value = value[key]
    return value


def sorted_inputs(values: dict[str, Any]) -> list[tuple[str, str, str]]:
    return sorted(
        (ref["data_name"], ref["version_id"], ref["plan_id"]) for ref in values["standard_inputs"]
    )


def _ic_coverage(result: dict[str, Any]) -> dict[str, int]:
    return {point["cross_section"]: point["observation_count"] for point in result["ic_series"]}
