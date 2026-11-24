"""只调用公共版本搬移和 Dataset 创建/恢复/选择，返回有界宿主投影。"""

import json
import re
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.infrastructure.wealth_quant.data_preparation import preflight, workspace_root
from app.infrastructure.wealth_quant.fixed_data import _scalar


def dataset_root(root: Path, key: str) -> Path:
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{64}", key):
        raise QuantGatewayInputError("固定 Dataset 必须绑定明确的受管目录身份。")
    parent = workspace_root(root, key)
    selected = parent.parent.parent / "datasets" / parent.name
    if any(p.is_symlink() for p in (selected, *selected.parents)):
        raise QuantGatewayArtifactError("Dataset 受管目录不能包含符号链接。")
    return selected


def project(dataset: Any, identity: str, *, include_rows: bool = False) -> dict[str, Any]:
    dataset.verify()
    versions = dataset.manifest.versions
    if len(versions) > 64 or len(dataset.manifest.sources) > 64:
        raise QuantGatewayArtifactError("Dataset 来源超过 64 个版本/记录。")
    result = {
        "dataset_id": str(dataset.dataset_id),
        "snapshot_id": str(dataset.manifest.snapshot_id),
        "source_identity": identity,
        "source_versions": [str(v.version_id) for v in versions],
        "standard_inputs": [
            {"data_name": v.data_name, "version_id": str(v.version_id)}
            for v in versions
            if v.spec.kind.value == "standard"
        ],
        "components": list(dataset.components),
        "features": list(dataset.feature_fields),
        "labels": list(dataset.label_names),
        "symbols": list(dataset.symbols),
        "start": dataset.start.isoformat(),
        "end": dataset.end.isoformat(),
        "history_mode": dataset.history_mode.value,
    }
    if include_rows:
        table = dataset.table(include_excluded=True)
        if table.num_rows > 62 or table.nbytes > 8 * 1024 * 1024 or len(table.schema) > 64:
            raise QuantGatewayInputError("Dataset 预览超过 62 行、64 字段或 8 MiB 的有界范围。")
        result["rows"] = [{k: cell(v) for k, v in row.items()} for row in table.to_pylist()]
    if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode()) > 512 * 1024:
        raise QuantGatewayInputError("Dataset 投影超过 512 KiB 的有界范围。")
    return result


def cell(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        raise QuantGatewayArtifactError("Dataset 预览字段嵌套过深。")
    if isinstance(value, (tuple, list)) and len(value) <= 64:
        return [cell(v, depth + 1) for v in value]
    if isinstance(value, dict) and len(value) <= 64:
        return {k: cell(v, depth + 1) for k, v in value.items()}
    return _scalar(value)


def create(root: Path, values: dict[str, Any], identity: str) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId

    frozen = values["configuration"]
    if frozen["source_identity"] != identity:
        raise QuantGatewayInputError("Dataset 冻结配置与源码身份不同。")
    selected = dataset_root(root, values["workspace_key"])
    if not selected.is_dir():
        raise QuantGatewayInputError("Dataset 受管输出目录尚未分配。")
    preflight(selected)
    bindings = frozen["input_bindings"]
    versions = {v["data_name"]: DataVersionId(v["version_id"]) for v in bindings}
    choice = frozen["selection"]
    with ExitStack() as stack:
        opened = stack.enter_context(
            open_workspace(
                WorkspaceConfig(
                    root=selected,
                    data_versions=versions,
                    data_as_of=datetime.fromisoformat(choice["as_of"])
                    if choice["revision_view"] == "point_in_time"
                    else None,
                    required_history_mode=choice["required_history_mode"],
                    environment={"execution_environment_id": identity},
                )
            )
        )
        sources = {}
        for binding in bindings:
            key = binding["workspace_key"]
            if not key:
                raise QuantGatewayInputError("Dataset 只消费已准备的受管输入组。")
            if key not in sources:
                source = workspace_root(root, key)
                preflight(source)
                sources[key] = stack.enter_context(open_workspace(WorkspaceConfig(root=source)))
            origin = sources[key]
            identifier = DataVersionId(binding["version_id"])
            if origin.data.describe(identifier).version.data_name != binding["data_name"]:
                raise QuantGatewayArtifactError("固定依赖的数据类型与冻结绑定不同。")
            opened.data.import_versions(
                origin.data, (identifier,), maximum_bytes=16 * 1024 * 1024, maximum_versions=64
            )
        assembled = opened.datasets.create(
            frozen["name"],
            symbols=tuple(choice["symbols"]),
            start=frozen["assembly_start"],
            end=frozen["assembly_end"],
            features=tuple(choice["features"]),
            labels=tuple(choice["labels"]),
            universe=choice["universe"],
            data=("daily_prices",),
            as_of=datetime.fromisoformat(frozen["dataset_as_of"]),
        )
        selected_data = assembled.select(
            start=choice["start"], end=choice["end"], symbols=choice["symbols"]
        )
        restored = opened.datasets.load(str(selected_data.dataset_id))
        result = project(restored, identity)
        expected = {v["version_id"] for v in bindings}
        if not expected <= set(result["source_versions"]):
            raise QuantGatewayArtifactError("Dataset 未消费全部精确输入，拒绝登记成功。")
    preflight(selected)
    return {
        "contract": "wealth-os.dataset-result/v1",
        "workspace_key": values["workspace_key"],
        "configuration_id": values["configuration_id"],
        "configuration_hash": values["configuration_hash"],
        **result,
    }


def read(
    root: Path, dataset_id: str, workspace_key: str, identity: str, *, include_rows: bool = True
) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace

    selected = dataset_root(root, workspace_key)
    preflight(selected)
    with open_workspace(WorkspaceConfig(root=selected)) as opened:
        dataset = opened.datasets.load(dataset_id)
        result = project(dataset, identity, include_rows=include_rows)
        if not include_rows:
            if dataset.manifest is None:
                raise QuantGatewayArtifactError("策略输入必须来自固定 Dataset。")
            result.update(
                name=dataset.name,
                as_of=dataset.manifest.as_of.isoformat(),
                replayable=dataset.replayable,
                input_hash=str(dataset.input_hash),
                manifest_environment_id=dataset.manifest.environment.get(
                    "execution_environment_id"
                ),
            )
        return result
