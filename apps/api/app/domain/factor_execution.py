"""固定因子评估的宿主输入和结果契约。"""

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.domain.dataset_readiness import freeze_check_input
from app.domain.risk_execution import canonical, content_hash

OPERATION = "factor.evaluate"
RESULT_CONTRACT = "wealth-os.factor-evaluation-result/v1"
HORIZONS = (1, 5)
HASH = re.compile(r"sha256:[0-9a-f]{64}")


def freeze_factor_input(
    dataset_check: str, *, snapshot_id: str, factor: str, horizon: int, direction: int
) -> str:
    values = json.loads(dataset_check)
    configuration = values["configuration"]
    choice = configuration["selection"]
    if not HASH.fullmatch(snapshot_id):
        raise ValueError("固定 Dataset 缺少公共快照身份。")
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError("本轮只支持 1 或 5 个交易日的复权远期收益。")
    if type(direction) is not int or direction not in {-1, 1}:
        raise ValueError("因子方向须为正向或反向。")
    if len(choice["symbols"]) != 2 or choice["universe"] != "explicit":
        raise ValueError("本轮只支持二证券的显式股票池，请另冻对应 Dataset。")
    if factor not in choice["features"]:
        raise ValueError("所选因子不在该固定 Dataset 中。")
    label = f"forward_adjusted_return_{horizon}d"
    if label not in choice["labels"]:
        raise ValueError("固定 Dataset 未包含所选周期的复权远期收益标签。")
    definitions = {
        (item["kind"], item["name"]): item["definition_hash"]
        for item in configuration["definitions"]
    }
    feature_hash = definitions.get(("features", factor))
    label_hash = definitions.get(("labels", label))
    if any(
        not isinstance(value, str) or not HASH.fullmatch(value)
        for value in (feature_hash, label_hash)
    ):
        raise ValueError("固定因子或标签缺少公共定义身份。")
    return canonical(
        {
            **values,
            "contract": "wealth-os.factor-evaluation/v1",
            "snapshot_id": snapshot_id,
            "factor": factor,
            "feature_definition_hash": feature_hash,
            "label": label,
            "label_definition_hash": label_hash,
            "parameters": {"horizon": horizon, "direction": direction, "groups": 2},
        }
    )


def refreeze_factor_input(values: dict[str, Any], dataset_check: str | None = None) -> str:
    return freeze_factor_input(
        dataset_check
        or freeze_check_input(
            values["configuration_id"],
            values["configuration_hash"],
            values["configuration"],
            values["dataset_id"],
            values["workspace_key"],
        ),
        snapshot_id=values["snapshot_id"],
        factor=values["factor"],
        horizon=values["parameters"]["horizon"],
        direction=values["parameters"]["direction"],
    )


def evaluation_identity(values: dict[str, Any]) -> dict[str, Any]:
    configuration = values["configuration"]
    choice = configuration["selection"]
    return {
        **{
            key: values[key]
            for key in (
                "configuration_id",
                "configuration_hash",
                "dataset_id",
                "snapshot_id",
                "factor",
                "feature_definition_hash",
                "label",
                "label_definition_hash",
                "parameters",
                "policy_hash",
            )
        },
        "source_identity": configuration["source_identity"],
        "history_mode": configuration["history_mode"],
        "selection": {key: choice[key] for key in ("symbols", "start", "end", "universe")},
        "standard_inputs": [
            {key: ref[key] for key in ("data_name", "version_id", "plan_id")}
            for ref in configuration["input_bindings"]
        ],
    }


def validate_factor_result(result: Any, values: dict[str, Any]) -> None:
    keys = {
        "contract",
        "input",
        "library_input_hash",
        "summary",
        "ic_series",
        "group_series",
        "excluded_sections",
    }
    if (
        not isinstance(result, dict)
        or set(result) != keys
        or result["contract"] != RESULT_CONTRACT
        or result["input"] != evaluation_identity(values)
        or not isinstance(result["library_input_hash"], str)
        or not HASH.fullmatch(result["library_input_hash"])
    ):
        raise ValueError("因子评估结果身份与冻结输入不同。")
    summary = result["summary"]
    counts = {
        "total_count",
        "paired_count",
        "ic_observation_count",
        "ic_section_count",
        "group_section_count",
        "monotonicity_section_count",
    }
    metrics = {"ic", "rank_ic", "icir", "rank_icir", "long_short_return", "monotonicity"}
    if (
        not isinstance(summary, dict)
        or set(summary) != counts | metrics | {"horizon"}
        or type(summary["horizon"]) is not int
        or summary["horizon"] != values["parameters"]["horizon"]
        or any(type(summary[k]) is not int or not 0 <= summary[k] <= 62 for k in counts)
        or not (2 <= summary["paired_count"] <= summary["total_count"])
        or not 1 <= summary["ic_section_count"] <= 31
        or any(
            summary[k] is not None
            and (type(summary[k]) not in {int, float} or not math.isfinite(summary[k]))
            for k in metrics
        )
        or not isinstance(result["ic_series"], list)
        or len(result["ic_series"]) != summary["ic_section_count"]
        or not isinstance(result["group_series"], list)
        or len(result["group_series"]) != summary["group_section_count"] <= 31
        or not isinstance(result["excluded_sections"], dict)
        or len(result["excluded_sections"]) > 31
        or len(canonical(result).encode()) > 32768
    ):
        raise ValueError("公共因子评估投影超出结果契约。")

    _validate_ic_sections(result, values)
    _validate_group_sections(result, values)


def _validate_ic_sections(result: dict[str, Any], values: dict[str, Any]) -> None:
    choice = values["configuration"]["selection"]
    horizon = values["parameters"]["horizon"]
    sections = set()
    for point in result["ic_series"]:
        if (
            not isinstance(point, dict)
            or type(point.get("horizon")) is not int
            or point["horizon"] != horizon
            or type(point.get("observation_count")) is not int
            or not 2 <= point["observation_count"] <= len(choice["symbols"])
            or any(
                type(point.get(metric)) not in {int, float} or not -1 <= point[metric] <= 1
                for metric in ("ic", "rank_ic")
            )
        ):
            raise ValueError("IC 截面数据无效，或收益周期与原运行不同。")
        day = _section_day(point.get("cross_section"), choice)
        if day in sections:
            raise ValueError("IC 截面日期重复。")
        sections.add(day)
    for section, reason in result["excluded_sections"].items():
        day = _section_day(section, choice)
        if day in sections or not isinstance(reason, str) or not reason.strip():
            raise ValueError("排除截面与有效 IC 冲突，或缺少库侧原因。")


def _validate_group_sections(result: dict[str, Any], values: dict[str, Any]) -> None:
    summary = result["summary"]
    if (
        (summary["long_short_return"] is None) != (summary["group_section_count"] == 0)
        or (summary["monotonicity"] is None) != (summary["monotonicity_section_count"] == 0)
        or summary["monotonicity_section_count"] > 31
        or (summary["monotonicity"] is not None and not -1 <= summary["monotonicity"] <= 1)
    ):
        raise ValueError("分组收益或单调性的可用状态与截面数不同。")

    choice = values["configuration"]["selection"]
    parameters = values["parameters"]
    groups = {str(group) for group in range(1, parameters["groups"] + 1)}
    sections = set(result["excluded_sections"])
    for point in result["group_series"]:
        if (
            not isinstance(point, dict)
            or type(point.get("horizon")) is not int
            or point["horizon"] != parameters["horizon"]
            or not isinstance(point.get("returns_by_group"), dict)
            or set(point["returns_by_group"]) != groups
            or any(
                type(value) not in {int, float} or not math.isfinite(value)
                for value in (*point["returns_by_group"].values(), point.get("long_short_return"))
            )
        ):
            raise ValueError("分组收益截面缺少有效组别或与冻结收益周期不同。")
        day = _section_day(point.get("cross_section"), choice)
        if day in sections:
            raise ValueError("分组收益截面日期重复或与库排除日期冲突。")
        sections.add(day)


def _section_day(value: Any, choice: dict[str, Any]) -> str:
    if (
        not isinstance(value, str)
        or date.fromisoformat(value).isoformat() != value
        or not choice["start"] <= value < choice["end"]
    ):
        raise ValueError("截面日期与原运行的冻结区间不同。")
    return value


@dataclass(frozen=True)
class FactorEvaluationSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str

    operation = OPERATION
    persist_result = True

    def __post_init__(self) -> None:
        if (
            refreeze_factor_input(json.loads(self.input_json)) != self.input_json
            or not HASH.fullmatch(self.environment_profile_id)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key)
        ):
            raise ValueError("因子评估必须绑定固定输入、环境及幂等键。")

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": self.operation,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
                "persist_result": self.persist_result,
            }
        )
