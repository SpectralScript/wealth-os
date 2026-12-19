"""按固定 Dataset 分页读取因子、复权价格与原始观测状态。"""

import json
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.application.quant_gateway import (
    QuantFactorValuesRequest,
    QuantGatewayArtifactError,
    QuantGatewayInputError,
)
from app.domain.dataset_readiness import freeze_policy
from app.domain.execution_identity import canonical
from app.infrastructure.wealth_quant.data_preparation import preflight
from app.infrastructure.wealth_quant.dataset_execution import dataset_root, project
from app.infrastructure.wealth_quant.factor_page_state import (
    decode_cursor,
    encode_cursor,
    read_coverage,
)

_PRICE = "adjusted_close_price"
_PAGE_ROWS = 62
_PAGE_BYTES = 64 * 1024
_SCAN_BYTES = 8 * 1024 * 1024
_COMPANION_GROUPS = (
    ("adx_14d", "plus_di_14d", "minus_di_14d"),
    ("kdj_k_9_3_3", "kdj_d_9_3_3", "kdj_j_9_3_3"),
    ("macd_dif_12_26", "macd_dea_9", "macd_histogram_12_26_9"),
    ("donchian_upper_20d", "donchian_lower_20d"),
)


def _definition_hash(part: Any) -> str:
    from wealth_quant.features import FeatureDefinition

    definition = part.provenance.get("definition")
    if not isinstance(definition, Mapping):
        raise QuantGatewayArtifactError("固定 Dataset 缺少可核验的因子定义。")
    try:
        return str(FeatureDefinition.from_dict(definition).definition_hash)
    except (TypeError, ValueError) as error:
        raise QuantGatewayArtifactError("固定 Dataset 的因子定义摘要不一致。") from error


def _field_metadata(page: Any, name: str) -> dict[bytes, bytes]:
    return dict(page.table.schema.field(name).metadata or {})


def _rows(page_rows: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    result = []
    for sample in page_rows:
        known = sample["feature_known_at"].get(field)
        status = sample["feature_status"].get(field)
        result.append(
            {
                "sample_date": sample["sample_date"].isoformat(),
                "entity_id": sample["entity_id"],
                "value": sample[field],
                "feature_status": status if status != "missing_feature" else None,
                "feature_known_at": known.isoformat() if known is not None else None,
                "dataset_eligible": sample["eligible"],
                "exclusion_reasons": sample["exclusion_reasons"],
            }
        )
    return result


def _overlay(
    page: Any, name: str, rows: list[dict[str, Any]], unit: str | None
) -> dict[str, Any] | None:
    price = page.components.get(f"features.{_PRICE}")
    if name != "sma_20d" or price is None:
        return None
    field, price_field = _field_metadata(page, name), _field_metadata(page, _PRICE)
    if (
        not unit
        or field.get(b"unit") != price_field.get(b"unit")
        or not field.get(b"price_basis")
        or field.get(b"price_basis") != price_field.get(b"price_basis")
    ):
        raise QuantGatewayArtifactError("固定价格与均线缺少同一可核验的复权基准或价格单位。")
    return {
        "name": _PRICE,
        "definition_hash": _definition_hash(price),
        "unit": unit,
        "feature_versions": [str(value) for value in price.version_ids],
        "rows": _rows(rows, _PRICE),
    }


def _companions(page: Any, name: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    group = next((group for group in _COMPANION_GROUPS if name in group), ())
    return [
        {
            "name": other,
            "definition_hash": _definition_hash(page.components[f"features.{other}"]),
            "unit": (_field_metadata(page, other).get(b"unit") or b"").decode() or None,
            "values": [row[other] for row in rows],
        }
        for other in group
        if other != name and other in page.table.column_names
    ]


def _source_timestamp(dataset: Any, part: Any) -> str | None:
    """只从所选特征的固定血缘提取源回执时间，保留没有回执的情况。"""
    versions = {version.version_id: version for version in dataset.manifest.versions}
    parents = list(part.version_ids)
    touched = set()
    while parents:
        key = parents.pop()
        if key in touched:
            continue
        touched.add(key)
        version = versions[key]
        parents.extend(version.upstream_versions.values())
    time = max(
        (
            snapshot.retrieved_at
            for snapshot in dataset.manifest.sources
            if snapshot.raw_version_id in touched
        ),
        default=None,
    )
    return time.isoformat() if time else None


def _read_page(
    dataset: Any, request: QuantFactorValuesRequest, binding: dict[str, str], rows: int
) -> Any:
    from wealth_quant.datasets import DatasetScanBudgetError

    selection = request.page
    try:
        return dataset.read_page(
            start=selection.start if selection else None,
            end=selection.end if selection else None,
            symbols=selection.symbols or None if selection else None,
            cursor=decode_cursor(selection.cursor, binding) if selection else None,
            maximum_scan_bytes=_SCAN_BYTES,
            maximum_rows=rows,
        )
    except DatasetScanBudgetError as error:
        raise QuantGatewayArtifactError("因子读取超过 8 MiB 的固定输入扫描预算。") from error
    except ValueError as error:
        if selection and str(error).startswith(("续页位置", "分页只能缩小", "分页的")):
            raise QuantGatewayInputError(str(error)) from error
        raise


def read(root: Path, request: QuantFactorValuesRequest, identity: str) -> dict[str, Any]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy

    inspection = request.dataset
    policy = json.loads(inspection.policy_json)
    if freeze_policy(policy["profile"], policy["policy"]) != policy:
        raise QuantGatewayArtifactError("冻结的覆盖策略身份不一致。")
    selected = dataset_root(root, inspection.workspace_key)
    expanded = request.page is not None
    preflight(selected, expanded=expanded)
    with open_workspace(WorkspaceConfig(root=selected)) as workspace:
        dataset = workspace.datasets.load(inspection.dataset_id)
        actual = project(dataset, identity, verify=False, expanded=expanded)
        if expanded:
            # 页只需要与冻结输入对账。完整血缘可用同一固定 Dataset 编号回查。
            actual.pop("source_versions")
            actual.pop("components")
        name = request.factor
        part = dataset.components.get(f"features.{name}")
        if part is None:
            raise QuantGatewayArtifactError("该固定 Dataset 的因子定义与冻结输入不一致。")
        digest = _definition_hash(part)
        if request.transform_json is None and digest != request.definition_hash:
            raise QuantGatewayArtifactError("该固定 Dataset 的因子定义与冻结输入不一致。")
        if request.transform_json is not None:
            transform = part.provenance.get("factor_transform")
            if (
                part.provenance.get("data_layer") != "model_features"
                or not isinstance(transform, Mapping)
                or canonical(dict(transform)) != request.transform_json
            ):
                raise QuantGatewayArtifactError("该固定 Dataset 的变换参数与冻结输入不一致。")

        binding = {
            "dataset": inspection.dataset_id,
            "factor": name,
            "definition": digest,
            "policy": policy["policy_hash"],
        }
        page = _read_page(dataset, request, binding, _PAGE_ROWS)
        if not expanded and page.next_cursor is not None:
            raise QuantGatewayArtifactError("旧配置的因子读取超过 62 行或 8 MiB 的预算。")
        if expanded:
            receipt = read_coverage(selected, inspection.dataset_id, policy["policy_hash"])
        else:
            readiness = dataset.readiness(ReadinessPolicy(**policy["policy"]))
            receipt = {
                "ready": readiness.ready,
                "blockers": list(readiness.blockers),
                "warnings": list(readiness.warnings),
                "coverage": [
                    {**asdict(item), "coverage": item.coverage} for item in readiness.checks
                ],
            }
        stamp = _source_timestamp(dataset, part) if expanded else None
        base = {
            **actual,
            "factor": name,
            "definition_hash": digest,
            "feature_versions": [str(value) for value in part.version_ids],
            "policy": policy,
            "coverage": [item for item in receipt["coverage"] if item["feature"] == name],
            "dataset_ready": receipt["ready"],
            "readiness_blockers": receipt["blockers"],
            "readiness_warnings": receipt["warnings"],
        }
        size = _PAGE_ROWS
        while True:
            result = _project_page(page, name, base, binding if expanded else None, stamp)
            if len(canonical(result).encode()) <= _PAGE_BYTES - (512 if expanded else 0):
                return result
            if not expanded or size == 1 or page.table.num_rows <= 1:
                raise QuantGatewayArtifactError("因子观测或固定覆盖汇总超过 64 KiB 的读取预算。")
            # 缩页仍交给库产生正确续读位置，避免截掉尚未交付的观测。
            size = max(1, min(size, page.table.num_rows) // 2)
            page = _read_page(dataset, request, binding, size)


def _project_page(
    page: Any,
    name: str,
    base: dict[str, Any],
    binding: dict[str, str] | None,
    stamp: str | None,
) -> dict[str, Any]:
    unit = (_field_metadata(page, name).get(b"unit") or b"").decode().strip() or None
    rows = page.table.to_pylist()
    result = {
        **base,
        "unit": unit,
        "rows": _rows(rows, name),
        "overlay": _overlay(page, name, rows, unit),
        "companions": _companions(page, name, rows),
    }
    if binding is not None:
        result["page"] = {
            "start": page.start.isoformat(),
            "end": page.end.isoformat(),
            "symbols": list(page.symbols),
            "next_cursor": encode_cursor(page.next_cursor, binding),
            "observed_through": page.as_of.isoformat(),
            "source_retrieved_at": stamp,
        }
    return result
