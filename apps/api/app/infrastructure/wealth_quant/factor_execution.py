"""对只读公共 Dataset 调用纯因子评估，并映射公共诊断输出。"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from app.application.quant_gateway import (
    QuantDatasetNotReadyError,
    QuantFactorNoSamplesError,
    QuantGatewayArtifactError,
    QuantGatewayInputError,
)
from app.domain.dataset_readiness import require_frozen_policy
from app.domain.factor_execution import RESULT_CONTRACT, evaluation_identity, validate_factor_result
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root, project
from app.infrastructure.wealth_quant.market_cache import cached_projection


def evaluate(root: Path, values: dict[str, Any], identity: str) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy
    from wealth_quant.features import FeatureDefinition
    from wealth_quant.features.diagnostics.factors import get

    expected = evaluation_identity(values)
    if identity != expected["source_identity"]:
        raise QuantGatewayInputError("评估执行环境与冻结源码身份不同。")
    selected = dataset_root(root, values["workspace_key"])
    preflight(selected)
    with open_workspace(WorkspaceConfig(root=selected)) as workspace:
        dataset = workspace.datasets.load(values["dataset_id"])
        actual = project(dataset, identity)
        choice = values["configuration"]["selection"]
        if (
            any(
                actual[key] != expected[key]
                for key in ("dataset_id", "snapshot_id", "history_mode")
            )
            or any(
                actual[key] != choice[key]
                for key in ("symbols", "start", "end", "features", "labels")
            )
            or sorted((v["data_name"], v["version_id"]) for v in actual["standard_inputs"])
            != sorted((v["data_name"], v["version_id"]) for v in expected["standard_inputs"])
        ):
            raise QuantGatewayArtifactError(
                "评估的实际 Dataset、样本范围或来源版本与冻结输入不同。"
            )
        factor_name, label = values["factor"], values["label"]
        factor = get(factor_name)
        definition = dataset.components[f"features.{factor_name}"].provenance.get("definition")
        if not isinstance(definition, Mapping):
            raise QuantGatewayArtifactError("固定 Dataset 缺少公共因子定义。")
        stored_definition = FeatureDefinition.from_dict(definition)
        if (
            str(stored_definition.definition_hash) != values["feature_definition_hash"]
            or factor.definition is None
            or factor.definition.definition_hash != stored_definition.definition_hash
            or str(dataset.label_definition(label).definition_hash)
            != values["label_definition_hash"]
        ):
            raise QuantGatewayArtifactError("评估的公共因子或标签定义与冻结输入不同。")
        policy = require_frozen_policy(values["configuration"])
        try:
            dataset.readiness(ReadinessPolicy(**policy["policy"])).require_ready()
        except ValueError as error:
            raise QuantDatasetNotReadyError("固定 Dataset 未通过原冻结就绪策略。") from error
        try:
            aligned = dataset.table(label=label)
        except ValueError as error:
            raise QuantFactorNoSamplesError(
                "固定范围含不可用特征或未成熟标签，请另冻可用区间。"
            ) from error
        if not 0 < aligned.num_rows <= 62 or aligned.nbytes > 8 * 1024 * 1024:
            raise QuantFactorNoSamplesError("评估没有可用固定样本或样本超出预算。")
        horizon = values["parameters"]["horizon"]

        def calculate() -> dict[str, Any]:
            result = factor.evaluate(
                aligned,
                value_column=factor_name,
                return_columns={horizon: label},
                horizons=(horizon,),
                groups=values["parameters"]["groups"],
                direction=values["parameters"]["direction"],
            )
            summary = result.summary().to_pylist()[0]
            if not summary["ic_section_count"]:
                raise QuantFactorNoSamplesError("固定样本没有可用 IC 截面。")
            payload = {
                "contract": RESULT_CONTRACT,
                "input": expected,
                "library_input_hash": str(result.input_hash),
                "summary": summary,
                "ic_series": [point.to_canonical_value() for point in result.ic_series],
                "group_series": [
                    {
                        "cross_section": point.cross_section,
                        "horizon": point.horizon,
                        "returns_by_group": {str(k): v for k, v in point.returns_by_group.items()},
                        "long_short_return": point.long_short_return,
                    }
                    for point in result.group_series
                ],
                "excluded_sections": dict(result.excluded_sections),
            }
            validate_factor_result(payload, values)
            return payload

        payload = cached_projection(
            "fixed-factor-evaluation:v1",
            (str(selected), expected),
            TypeAdapter(dict[str, Any]),
            calculate,
            ttl=86_400 * 7,
        )
        validate_factor_result(payload, values)
        return payload
