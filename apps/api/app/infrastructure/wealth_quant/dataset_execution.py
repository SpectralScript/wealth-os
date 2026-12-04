"""只调用公共版本搬移和 Dataset 创建/恢复/选择，返回有界宿主投影。"""

import json
import re
from collections.abc import Mapping
from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.application.quant_gateway import (
    QuantGatewayArtifactError,
    QuantGatewayInputError,
    QuantInputDefinition,
    QuantSourceField,
)
from app.domain.input_configuration import expected_dataset_features
from app.infrastructure.wealth_quant.data_preparation import preflight, workspace_root
from app.infrastructure.wealth_quant.factor_page_state import publish_coverage
from app.infrastructure.wealth_quant.fixed_data import _scalar


def dataset_root(root: Path, key: str) -> Path:
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{64}", key):
        raise QuantGatewayInputError("固定 Dataset 必须绑定明确的受管目录身份。")
    parent = workspace_root(root, key)
    selected = parent.parent.parent / "datasets" / parent.name
    if any(p.is_symlink() for p in (selected, *selected.parents)):
        raise QuantGatewayArtifactError("Dataset 受管目录不能包含符号链接。")
    return selected


def project(
    dataset: Any,
    identity: str,
    *,
    include_rows: bool = False,
    verify: bool = True,
    expanded: bool = False,
) -> dict[str, Any]:
    """投影固定身份。分页入口已校验触及的分区，可省略全量检查。"""
    if verify:
        dataset.verify()
    versions = dataset.manifest.versions
    lineage_limit = 512 if expanded else 64
    if len(versions) > lineage_limit or len(dataset.manifest.sources) > lineage_limit:
        raise QuantGatewayArtifactError(f"Dataset 来源超过 {lineage_limit} 个版本或回执。")
    result = {
        "dataset_id": str(dataset.dataset_id),
        "snapshot_id": str(dataset.manifest.snapshot_id),
        "source_identity": dataset.manifest.environment.get("execution_environment_id", identity),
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
        table = (
            dataset.read_page(maximum_scan_bytes=8 * 1024 * 1024, maximum_rows=62).table
            if expanded
            else dataset.table(include_excluded=True)
        )
        if expanded:
            table = table.drop(
                [
                    name
                    for name in ("feature_status", "feature_known_at")
                    if name in table.schema.names
                ]
            )
        if table.num_rows > 62 or table.nbytes > 8 * 1024 * 1024 or len(table.schema) > 64:
            raise QuantGatewayInputError("Dataset 预览超过 62 行、64 字段或 8 MiB 的有界范围。")
        result["rows"] = [{k: cell(v) for k, v in row.items()} for row in table.to_pylist()]
    if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode()) > 512 * 1024:
        raise QuantGatewayInputError("Dataset 投影超过 512 KiB 的有界范围。")
    return result


def describe_prepared(dataset: Any) -> tuple[QuantInputDefinition, ...]:
    """投影已发布组成项的定义或单位，不读取观测正文。"""
    from wealth_quant.features import FeatureDefinition

    versions = {v.version_id: v for v in dataset.manifest.versions}
    standard = tuple(
        sorted({v.data_name for v in versions.values() if v.spec.kind.value == "standard"})
    )
    result = []
    for item in dataset.components.values():
        if item.kind not in {"features", "labels", "universes"}:
            continue
        payload = item.provenance.get("definition")
        if not isinstance(payload, Mapping):
            raise QuantGatewayArtifactError(f"固定组成项 {item.key} 缺少定义，请恢复原 Dataset。")
        if item.kind == "features":
            FeatureDefinition.from_dict(payload)
        schema = versions[item.version_ids[0]].spec.schema
        result.append(
            QuantInputDefinition(
                kind=item.kind,
                name=item.name,
                definition_hash=payload["definition_hash"],
                description=payload["description"],
                input_assets=standard,
                declaration_reason=None,
                evaluation_reason="该组成项使用固定截面，自动滚动评价另行验收。"
                if item.kind == "features"
                else None,
                fields=tuple(
                    QuantSourceField(
                        field.name,
                        str(field.type),
                        field.nullable,
                        (field.metadata or {}).get(b"unit", b"").decode() or None,
                    )
                    for field in schema
                ),
            )
        )
    return tuple(result)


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
    from wealth_quant.datasets import DatasetSelection, FactorTransform, FactorTransformSpec

    frozen = values["configuration"]
    if frozen["source_identity"] != identity:
        raise QuantGatewayInputError("Dataset 冻结配置与源码身份不同。")
    selected = dataset_root(root, values["workspace_key"])
    if not selected.is_dir():
        raise QuantGatewayInputError("Dataset 受管输出目录尚未分配。")
    expanded = frozen["selection"].get("observation_profile") is not None
    preflight(selected, expanded=expanded)
    bindings = frozen["input_bindings"]
    versions = {v["data_name"]: DataVersionId(v["version_id"]) for v in bindings}
    choice = frozen["selection"]
    anchored_fields = {
        "adjusted_close_price",
        "sma_20d",
        "rsi_20d",
        "earnings_yield_percentile_252d",
        "close_limit_up_streak",
    } & set(choice["features"])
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
        if expanded and not frozen.get("fixed_dataset_id"):
            anchored_fields |= {
                name
                for name in choice["features"]
                if opened.features.definition(name).adjustment.mode.value
                in {"backward_adjusted", "forward_adjusted", "total_return"}
                or any(
                    "daily_prices" in binding.sources
                    for binding in opened.features.dependencies(name)
                )
            }
        for item in () if frozen.get("fixed_dataset_id") else frozen["definitions"]:
            definition = getattr(opened, item["kind"]).definition(item["name"])
            if str(definition.definition_hash) != item["definition_hash"]:
                raise QuantGatewayInputError("公共定义已变化，请按当前定义另冻新配置。")
        sources = {}
        history_start = None
        for binding in bindings:
            key = binding["workspace_key"]
            if not key:
                raise QuantGatewayInputError("Dataset 只消费已准备的受管输入组。")
            if key not in sources:
                source = workspace_root(root, key)
                preflight(source, expanded=expanded)
                sources[key] = stack.enter_context(open_workspace(WorkspaceConfig(root=source)))
            origin = sources[key]
            if (
                binding["data_name"] == "daily_prices"
                and anchored_fields
                and not frozen.get("fixed_dataset_id")
            ):
                # 使用精确行情计划的预热日期，让价格和量额窗口都受同一授权范围约束。
                history_start = origin.raw.read_plan(binding["plan_id"]).request.start
                if history_start is None:
                    raise QuantGatewayInputError("固定行情计划缺少可核验的预热日期。")
            identifier = DataVersionId(binding["version_id"])
            if origin.data.describe(identifier).version.data_name != binding["data_name"]:
                raise QuantGatewayArtifactError("固定依赖的数据类型与冻结绑定不同。")
            opened.data.import_versions(
                origin.data, (identifier,), maximum_bytes=16 * 1024 * 1024, maximum_versions=64
            )
        prepared_id = frozen.get("fixed_dataset_id")
        if prepared_id:
            primary = next(item for item in bindings if item["data_name"] == "daily_prices")
            published = sources[primary["workspace_key"]].datasets
            original = published.load(prepared_id)
            declared = {
                (item.kind, item.name): item.definition_hash for item in describe_prepared(original)
            }
            if any(
                declared.get((item["kind"], item["name"])) != item["definition_hash"]
                for item in frozen["definitions"]
            ):
                raise QuantGatewayInputError("已发布 Dataset 的定义与冻结输入不同。")
            assembled = opened.datasets.import_dataset(
                published, prepared_id, maximum_bytes=64 * 1024 * 1024, maximum_versions=512
            )
        else:
            assembled = opened.datasets.create(
                frozen["name"],
                symbols=tuple(choice["symbols"]),
                start=frozen["assembly_start"],
                end=frozen["assembly_end"],
                features=tuple(
                    DatasetSelection(name, {"history_start": history_start})
                    if name in anchored_fields
                    else name
                    for name in choice["features"]
                ),
                labels=tuple(choice["labels"]),
                universe=choice["universe"],
                data=("daily_prices",),
                as_of=datetime.fromisoformat(frozen["dataset_as_of"]),
            )
        if choices := choice.get("factor_transforms"):
            transform_input = assembled.select(
                start=max(assembled.start, date.fromisoformat(frozen["assembly_start"])),
                end=choice["end"],
                symbols=choice["symbols"],
                features=choice["features"],
                labels=choice["labels"],
            )
            assembled = opened.datasets.derive_factor_transforms(
                transform_input.dataset_id,
                name=transform_input.name,
                transforms=tuple(
                    FactorTransformSpec(
                        item["name"],
                        item["factor"],
                        FactorTransform(item["method"]),
                        item.get("lookback"),
                        tuple(item.get("exposures", ())),
                        item.get("taxonomy_version"),
                    )
                    for item in choices
                ),
                industry_version=versions.get("industry_memberships"),
                maximum_scan_bytes=16 * 1024 * 1024,
                maximum_rows=10_000,
            )
        selected_data = assembled.select(
            start=choice["start"],
            end=choice["end"],
            symbols=choice["symbols"],
            features=expected_dataset_features(choice),
            labels=choice["labels"],
        )
        restored = opened.datasets.load(str(selected_data.dataset_id))
        result = project(restored, identity, expanded=expanded)
        expected = {v["version_id"] for v in bindings}
        if not expected <= set(result["source_versions"]):
            raise QuantGatewayArtifactError("Dataset 未消费全部精确输入，拒绝登记成功。")
        if expanded:
            publish_coverage(selected, restored, frozen["readiness_policy"])
    preflight(selected, expanded=expanded)
    return {
        "contract": "wealth-os.dataset-result/v1",
        "workspace_key": values["workspace_key"],
        "configuration_id": values["configuration_id"],
        "configuration_hash": values["configuration_hash"],
        **result,
    }


def read(
    root: Path,
    dataset_id: str,
    workspace_key: str,
    identity: str,
    *,
    include_rows: bool = True,
    expanded: bool = False,
) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace

    selected = dataset_root(root, workspace_key)
    preflight(selected, expanded=expanded)
    with open_workspace(WorkspaceConfig(root=selected)) as opened:
        dataset = opened.datasets.load(dataset_id)
        result = project(
            dataset,
            identity,
            include_rows=include_rows,
            verify=not (expanded and include_rows),
            expanded=expanded,
        )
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
                research_components=[
                    {
                        "kind": item.kind,
                        "name": item.name,
                        "version_ids": [str(version) for version in item.version_ids],
                        "definition_hash": definition.get("definition_hash")
                        if isinstance(definition := item.provenance.get("definition"), Mapping)
                        else None,
                        "content_hash": str(item.content_hash),
                    }
                    for item in dataset.components.values()
                    if item.kind in {"features", "labels", "universes"}
                ],
            )
        return result
