"""通过 WealthQuant 公共 API 读取已授权的发布制品。"""

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from app.application.quant_gateway import FactorPublicationKind
from app.core.time import now_china
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.infrastructure.wealth_quant.market_cache import cached_projection, read_cached_projection

_PREVIEW_SCHEMA = TypeAdapter(dict[str, Any])
_READINESS_SCHEMA = TypeAdapter(dict[str, list[str]])
_LOG = logging.getLogger(__name__)


def input_readiness(
    root: Path, sources: tuple[tuple[str, tuple[str, ...]], ...], identity: str | None,
) -> dict[str, list[str]]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataKind, DataVersionId
    from wealth_quant.data.storage import DataStorageError
    from wealth_quant.features import public_factor_catalog
    from wealth_quant.workspace import (
        factor_research_available_series,
        factor_research_input_gaps,
        factor_research_unqualified_assets,
    )

    def evaluate() -> dict[str, list[str]]:
        asset_sets = []
        for key, versions in sources:
            path = workspace_root(root, key)
            if not path.is_dir():
                continue
            with open_workspace(WorkspaceConfig(root=path)) as workspace:
                assets = set()
                readable = []
                for version in versions:
                    try:
                        manifest = workspace.data.repository.get(DataVersionId(version))
                    except (DataStorageError, FileNotFoundError):
                        _LOG.info("因子目录跳过不可读取的授权标准输入。", exc_info=True)
                        continue
                    if manifest.spec.kind is DataKind.STANDARD and any(
                        part.row_count for part in manifest.partitions
                    ):
                        assets.add(manifest.data_name)
                        readable.append(manifest.version_id)
                evidence = tuple(readable)
                assets -= factor_research_unqualified_assets(workspace, evidence)
                asset_sets.append((assets, factor_research_available_series(workspace, evidence)))
        with open_workspace(WorkspaceConfig(root=root)) as workspace:
            out = {}
            for entry in public_factor_catalog():
                if entry.definition is None:
                    continue
                field = entry.definition.definition_id
                choices = (
                    missing
                    for assets, series in asset_sets or [(set(), {})]
                    for kind, missing in factor_research_input_gaps(
                        workspace, field, assets, available_series=series,
                    ).items()
                    if kind != "custom_board"
                )
                selected = min(choices, key=lambda missing: (len(missing), missing), default=())
                out[field] = list(selected)
            return out

    return cached_projection(
        "factor-input-readiness-v4", (str(root), sources, identity), _READINESS_SCHEMA, evaluate,
    )


def read(
    root: Path,
    kind: FactorPublicationKind,
    *,
    workspace_key: str,
    allowed_versions: tuple[str, ...],
    bounds: tuple[date, date] | None,
    authorized_symbols: tuple[str, ...],
    subject: str | None,
    identifier: str | None,
) -> list[dict[str, object]]:
    from wealth_quant import WorkspaceConfig
    from wealth_quant.workspace import read_factor_publications

    config = WorkspaceConfig(root=workspace_root(root, workspace_key))
    return read_factor_publications(
        config.artifact_root, kind, allowed_versions=allowed_versions, bounds=bounds,
        authorized_symbols=authorized_symbols, subject=subject, identifier=identifier,
    )


def preview(
    root: Path,
    name: str,
    *,
    workspace_key: str,
    allowed_versions: tuple[str, ...],
    bounds: tuple[date, date] | None,
    authorized_symbols: tuple[str, ...],
    execution_identity: str | None = None,
    expanded: bool = False,
    closed_through: date | None = None,
    object_type: str | None = None,
    defer_market: bool = False,
    quick_market: bool = False,
    horizon: int | None = None,
) -> dict[str, object]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.workspace import preview_factor_study

    market = closed_through is not None and not authorized_symbols
    expanded = expanded or market
    path = workspace_root(root, workspace_key)
    if not path.is_dir() or not allowed_versions:
        return {
            "state": "no_data",
            "rows": [],
            "message": "当前账号尚未取得因子评估所需的标准数据。",
        }
    versions = tuple(DataVersionId(value) for value in allowed_versions)
    config = WorkspaceConfig(root=path)
    now = now_china()

    def evaluate(*, quick: bool = False) -> dict[str, Any]:
        preview_bounds = bounds
        if quick and closed_through:
            # 缩短首轮历史读取，仍为最长 60 个交易日的收益预留成熟区间。
            end = closed_through + timedelta(days=1)
            if bounds:
                end = min(end, bounds[1])
            start = end - timedelta(days=150)
            preview_bounds = (max(start, bounds[0]) if bounds else start, end)
        with open_workspace(config, allowed_standard_versions=versions) as workspace:
            return preview_factor_study(
                workspace, name, versions, bounds=preview_bounds,
                authorized_symbols=authorized_symbols,
                as_of=now,
                expanded=expanded,
                closed_through=closed_through,
                object_type=object_type,
                prepare_all_horizons=True,
                **({"quick": True} if quick else {}),
            )

    # 对同一份授权输入复用结果。新标准数据进入授权范围时，身份随之改变。
    inputs = (
        str(path), execution_identity, name, sorted(allowed_versions), bounds,
        sorted(authorized_symbols),
        closed_through or now.date(), closed_through, object_type,
    )
    if market:
        operation = "factor-study-market-bundle-v4"

        def pending() -> dict[str, Any]:
            return {
                "state": "pending", "rows": [], "sample_profile": "recent",
                "closed_through": closed_through,
            }

        sample_operation = "factor-study-market-sample-v3"
        if defer_market or quick_market:
            bundle = read_cached_projection(operation, inputs, _PREVIEW_SCHEMA)
            if bundle is not None:
                return _select_horizon(bundle, horizon)
            if quick_market:
                bundle = cached_projection(
                    sample_operation, inputs, _PREVIEW_SCHEMA, lambda: evaluate(quick=True),
                    ttl=86_400, when_busy=pending, renewable=True,
                )
            else:
                bundle = read_cached_projection(sample_operation, inputs, _PREVIEW_SCHEMA)
            if not bundle or bundle["state"] != "available" or not bundle.get("evaluation"):
                return pending()
        else:
            try:
                bundle = cached_projection(
                    operation, inputs, _PREVIEW_SCHEMA, evaluate,
                    ttl=604_800, when_busy=pending, renewable=True,
                )
            except ValueError as error:
                # 公共契约目前只通过 ValueError 区分合并容量上限。其他错误不可降级。
                if str(error) != "标准数据合并结果超过 maximum_bytes。":
                    raise
                bundle = cached_projection(
                    sample_operation, inputs, _PREVIEW_SCHEMA, lambda: evaluate(quick=True),
                    ttl=86_400, when_busy=pending, renewable=True,
                )
        return _select_horizon(bundle, horizon)

    if not expanded:
        complete = read_cached_projection("factor-study-v12-expanded", inputs, _PREVIEW_SCHEMA)
        if complete is not None and complete.get("state") == "available":
            return _select_horizon(complete, horizon)
    operation = "factor-study-v12-expanded" if expanded else "factor-study-v12-recent"
    bundle = cached_projection(operation, inputs, _PREVIEW_SCHEMA, evaluate, ttl=172_800)
    return _select_horizon(bundle, horizon)


def _evaluation_for_horizon(
    main: dict[str, Any], views: dict[int | str, Any], horizon: int,
) -> dict[str, Any]:
    return views.get(str(horizon), views.get(horizon)) or {
        "horizon": horizon,
        "paired_count": 0,
        "mode": main["mode"],
        "coverage": main.get("coverage"),
        "horizon_comparison": main.get("horizon_comparison", []),
        "comparison_sample": main.get("comparison_sample"),
    }


def _select_horizon(bundle: dict[str, Any], horizon: int | None) -> dict[str, object]:
    result = {key: value for key, value in bundle.items() if key != "horizon_evaluations"}
    main = result.get("evaluation")
    if not result.get("scope") or not main:
        return result
    views = bundle.get("horizon_evaluations") or {}
    if horizon is None:
        result["horizon_views"] = [
            _evaluation_for_horizon(main, views, point["horizon"])
            for point in main.get("horizon_comparison", ())
            if point["horizon"] != main["horizon"]
        ]
        return result
    if horizon == main["horizon"]:
        return result
    result["scope"] = {**result["scope"], "horizon": horizon}
    evaluation = _evaluation_for_horizon(main, views, horizon)
    result["evaluation"] = evaluation
    result["evaluation_message"] = (
        "所选区间没有配对的成熟收益。" if not evaluation["paired_count"]
        else "有效配对样本不足以估计 IC。" if evaluation.get("rank_ic") is None
        else None
    )
    return result
