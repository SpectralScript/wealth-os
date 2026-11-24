"""读取固定 Dataset 的因子行、原始状态与公共覆盖结论。"""

import json
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.application.quant_gateway import QuantFactorValuesRequest, QuantGatewayArtifactError
from app.domain.dataset_readiness import freeze_policy
from app.domain.risk_execution import canonical
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root, project


def read(root: Path, request: QuantFactorValuesRequest, identity: str) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy
    from wealth_quant.features import FeatureDefinition

    inspection = request.dataset
    policy = json.loads(inspection.policy_json)
    if freeze_policy(policy["profile"], policy["policy"]) != policy:
        raise QuantGatewayArtifactError("冻结的覆盖策略身份不一致。")
    selected = dataset_root(root, inspection.workspace_key)
    preflight(selected)
    with open_workspace(WorkspaceConfig(root=selected)) as workspace:
        dataset = workspace.datasets.load(inspection.dataset_id)
        actual = project(dataset, identity)
        name = request.factor
        part = dataset.components[f"features.{name}"]
        definition = part.provenance.get("definition")
        if not isinstance(definition, Mapping) or (
            str(FeatureDefinition.from_dict(definition).definition_hash) != request.definition_hash
        ):
            raise QuantGatewayArtifactError("该固定 Dataset 的因子定义与冻结输入不一致。")
        feature = dataset.read(part.key)
        aligned = dataset.table(include_excluded=True)
        if any(
            table.num_rows > 62 or table.nbytes > 8 * 1024 * 1024 for table in (feature, aligned)
        ):
            raise QuantGatewayArtifactError("因子读取超过 62 行或 8 MiB 的固定输入预算。")
        metadata = feature.schema.field(name).metadata or {}
        unit = (metadata.get(b"unit") or b"").decode().strip() or None
        by_key = {(row["sample_date"], row["entity_id"]): row for row in feature.to_pylist()}
        rows = []
        for sample in aligned.to_pylist():
            observation = by_key.get((sample["sample_date"], sample["entity_id"]))
            rows.append(
                {
                    "sample_date": sample["sample_date"].isoformat(),
                    "entity_id": sample["entity_id"],
                    "value": sample[name],
                    "feature_status": observation["feature_status"] if observation else None,
                    "feature_known_at": observation["known_at"].isoformat()
                    if observation
                    else None,
                    "dataset_eligible": sample["eligible"],
                    "exclusion_reasons": sample["exclusion_reasons"],
                }
            )
        rows.sort(key=lambda row: (row["sample_date"], row["entity_id"]))
        coverage = dataset.readiness(ReadinessPolicy(**policy["policy"]))
        result = {
            **actual,
            "factor": name,
            "definition_hash": request.definition_hash,
            "feature_versions": [str(value) for value in part.version_ids],
            "unit": unit,
            "policy": policy,
            "coverage": [
                {**asdict(item), "coverage": item.coverage}
                for item in coverage.checks
                if item.feature == name
            ],
            "dataset_ready": coverage.ready,
            "readiness_blockers": list(coverage.blockers),
            "readiness_warnings": list(coverage.warnings),
            "rows": rows,
        }
    if len(canonical(result).encode()) > 64 * 1024:
        raise QuantGatewayArtifactError("因子观测与覆盖投影超过 64 KiB 的读取预算。")
    return result
