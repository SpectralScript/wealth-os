"""公共 Dataset 的有界就绪/来源投影；不重新计算覆盖或改变样本。"""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.application.quant_gateway import (
    QuantDatasetInspectionRequest,
    QuantDatasetNotReadyError,
    QuantGatewayArtifactError,
    QuantGatewayInputError,
)
from app.domain.dataset_readiness import freeze_policy
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import cell, dataset_root


def inspect(
    root: Path,
    request: QuantDatasetInspectionRequest,
    identity: str,
    *,
    require_ready: bool = False,
) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy

    frozen = json.loads(request.policy_json)
    if freeze_policy(frozen["profile"], frozen["policy"]) != frozen:
        raise QuantGatewayInputError("质量策略身份不一致。")
    selected = dataset_root(root, request.workspace_key)
    preflight(selected)
    with open_workspace(WorkspaceConfig(root=selected)) as workspace:
        dataset = workspace.datasets.load(request.dataset_id)
        dataset.verify()
        manifest = dataset.manifest
        if manifest is None:
            raise QuantGatewayArtifactError("固定 Dataset 缺少公共来源清单。")
        if len(manifest.versions) > 64 or len(manifest.sources) > 64:
            raise QuantGatewayInputError("Dataset 来源超过 64 个版本或采集记录。")
        components: list[dict[str, Any]] = []
        labels: list[dict[str, Any]] = []
        for name, component in dataset.components.items():
            table = dataset.read(name)
            if table.num_rows > 62 or table.nbytes > 8 * 1024 * 1024:
                raise QuantGatewayInputError("Dataset 组成项超过 62 行或 8 MiB 的检查预算。")
            components.append(
                {
                    "component": name,
                    "version_ids": [str(v) for v in component.version_ids],
                    "rows": table.num_rows,
                }
            )
            if component.kind == "labels":
                labels.extend(
                    {"label": component.name, **{k: cell(v) for k, v in row.items()}}
                    for row in table.to_pylist()
                )
        public = dataset.readiness(ReadinessPolicy(**frozen["policy"]))
        if require_ready:
            try:
                public.require_ready()
            except ValueError as error:
                raise QuantDatasetNotReadyError(
                    "公共 Dataset 就绪门禁未通过，请先查看逐项阻断并准备新输入。"
                ) from error
        versions = [
            {
                "version_id": str(v.version_id),
                "data_name": v.data_name,
                "kind": str(v.spec.kind),
                "declared_history_mode": str(v.spec.history_mode),
                "recipe_hash": str(v.recipe_hash),
                "upstream_versions": [str(i) for i in v.upstream_versions.values()],
                "source_snapshot_ids": [str(i) for i in v.source_snapshots.values()],
            }
            for v in manifest.versions
        ]
        sources = [
            {
                "snapshot_id": str(s.snapshot_id),
                "source_name": s.source_name,
                "data_name": s.data_name,
                "raw_version_id": str(s.raw_version_id),
                "retrieved_at": s.retrieved_at.isoformat(),
                "row_count": s.row_count,
            }
            for s in manifest.sources
        ]
        if sum(len(v["upstream_versions"]) + len(v["source_snapshot_ids"]) for v in versions) > 128:
            raise QuantGatewayInputError("Dataset 版本与来源边超过 128 条。")
        result = {
            "dataset_id": str(dataset.dataset_id),
            "snapshot_id": str(manifest.snapshot_id),
            "source_identity": identity,
            "policy": frozen,
            "history_mode": dataset.history_mode.value,
            "start": dataset.start.isoformat(),
            "end": dataset.end.isoformat(),
            "symbols": list(dataset.symbols),
            "features": list(dataset.feature_fields),
            "labels": list(dataset.label_names),
            "readiness": {
                "status": "evaluated",
                "ready": public.ready,
                "coverage": None,
                "missing": None,
                "reason": (
                    "就绪结论仅覆盖冻结策略下的所选股票池和特征，"
                    "不合并逐项覆盖率，也不证明标签成熟或市场全量完整。"
                ),
                "checks": [{**asdict(c), "coverage": c.coverage} for c in public.checks],
                "exclusion_counts": dict(public.exclusion_counts),
                "blockers": list(public.blockers),
                "warnings": list(public.warnings),
                "policy_hash": frozen["policy_hash"],
            },
            "components": components,
            "label_samples": labels,
            "versions": versions,
            "sources": sources,
        }
    preflight(selected)
    if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode()) > 128 * 1024:
        raise QuantGatewayArtifactError("Dataset 检查投影超过 128 KiB。")
    return result
