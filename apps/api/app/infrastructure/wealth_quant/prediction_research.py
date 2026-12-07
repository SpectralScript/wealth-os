"""通过 Wealth Quant 公共 API 投影任务定义与研究复核结果。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path
from sqlite3 import Error as SqliteError
from typing import Any

from app.application.quant_gateway import (
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayInputError,
)
from app.domain.model_baseline import BaselineReceipt, ModelBaselineInput
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.infrastructure.wealth_quant.model_baseline import restore_native


def catalog() -> list[dict[str, Any]]:
    try:
        from wealth_quant.modeling import prediction_research_catalog
    except ImportError as error:
        raise QuantGatewayDependencyError("模型任务目录暂不可用，请核对量化依赖。") from error

    return [
        {
            "code": family.code,
            "name": family.name,
            "tasks": [{**asdict(task), "labels": task.labels} for task in family.tasks],
        }
        for family in prediction_research_catalog()
    ]


def _project_m02_close(
    root: Path, result: dict[str, Any], *, through: date, plan: Mapping[str, Any],
) -> None:
    from wealth_quant.modeling.market_direction_forward import latest_market_direction_close

    forecast = result["forecast"]
    release = forecast["default_release"]
    if release["study_id"] != plan["study"]:
        return
    selections = {point["horizon"]: point["model"] for point in forecast["overview"]}
    close = latest_market_direction_close(
        root, study=plan["study"], through=through, selections=selections,
        reference=forecast["baseline"],
        symbols=[index["symbol"] for index in forecast["indices"]],
    )
    if close is None or close["session"] <= forecast["sample_date"]:
        return
    probabilities, horizon = close["probabilities"], forecast["horizon"]
    selected, reference = forecast["candidate"], forecast["baseline"]
    benchmark = forecast["benchmark"]
    for item in forecast["overview"]:
        item["probability_up"] = probabilities[(item["horizon"], benchmark, item["model"])]
    for index in forecast["indices"]:
        index["probability_up"] = probabilities[(horizon, index["symbol"], selected)]
        index["baseline_probability_up"] = probabilities[(horizon, index["symbol"], reference)]
    forecast["sample_date"] = close["session"]
    result["source_versions"] = sorted(set(result["source_versions"]) | set(close["sources"]))


def publications(
    root: Path, *, workspace_key: str, allowed_versions: tuple[str, ...], through: date,
    authorization: str, task: str | None = None, horizon: int | None = None,
    variant: str | None = None, publication_id: str | None = None,
    include_result: bool = False, limit: int = 100,
) -> list[dict[str, Any]]:
    from wealth_quant import WorkspaceConfig
    from wealth_quant.errors import WealthQuantError
    from wealth_quant.modeling.market_direction_condition import CONDITION_MODELS
    from wealth_quant.modeling.market_direction_forward import market_direction_forward_progress
    from wealth_quant.modeling.market_direction_stock_transfer import TRANSFER_LEDGER_MODELS
    from wealth_quant.workspace.market_direction_forward import (
        market_direction_factor_models,
        read_market_direction_condition_plan,
        read_market_direction_factor_plan,
        read_market_direction_forward_plan,
        read_market_direction_transfer_plan,
    )
    from wealth_quant.workspace.model_publications import read_model_publications

    try:
        artifact_root = WorkspaceConfig(root=workspace_root(root, workspace_key)).artifact_root
        rows = read_model_publications(
            artifact_root,
            allowed_versions=allowed_versions, through=through, authorization=authorization,
            task=task, horizon=horizon, variant=variant, publication_id=publication_id,
            include_result=include_result, limit=limit,
        )
        if task == "M02" and include_result:
            plan = read_market_direction_forward_plan(artifact_root, authorization=authorization)
            for row in rows:
                forecast = row.get("result", {}).get("forecast") or {}
                if plan and publication_id is None and row["variant"] == "default":
                    _project_m02_close(artifact_root, row["result"], through=through, plan=plan)
                validation = forecast.get("direction_validation")
                if plan and validation and validation.get("study_id") == plan["study"]:
                    validation["forward"] = market_direction_forward_progress(
                        artifact_root, study=plan["study"], through=through,
                    )
                condition = forecast.get("direction_condition")
                if plan and condition and condition["base_study_id"] == plan["study"]:
                    parallel = read_market_direction_condition_plan(
                        artifact_root, authorization=authorization, base_study=plan["study"],
                    )
                    if parallel and condition["study_id"] == parallel["study"]:
                        first = market_direction_forward_progress(
                            artifact_root, study=plan["study"], through=through,
                        )
                        progress = market_direction_forward_progress(
                            artifact_root, study=parallel["study"], through=through,
                            models=CONDITION_MODELS,
                        )
                        progress["periods"].insert(0, first["periods"][0])
                        condition["forward"] = progress
                transfer = forecast.get("direction_stock_transfer")
                if plan and transfer and transfer["base_study_id"] == plan["study"]:
                    study = read_market_direction_transfer_plan(
                        artifact_root, authorization=authorization, base_study=plan["study"],
                    )
                    if study and transfer["study_id"] == study["study"]:
                        transfer["forward"] = market_direction_forward_progress(
                            artifact_root, study=study["study"], through=through,
                            models=TRANSFER_LEDGER_MODELS, reference="published",
                        )
                factors = forecast.get("direction_factor_groups")
                if plan and factors and factors["base_study_id"] == plan["study"]:
                    experiment = read_market_direction_factor_plan(
                        artifact_root, authorization=authorization, base_study=plan["study"],
                    )
                    if experiment and factors["study_id"] == experiment["study"]:
                        factors["forward"] = market_direction_forward_progress(
                            artifact_root, study=experiment["study"], through=through,
                            models=market_direction_factor_models(experiment),
                            reference="reference",
                        )
        return rows
    except (OSError, SqliteError, WealthQuantError, ValueError, LookupError) as error:
        raise QuantGatewayArtifactError("模型报告无法读取或未通过完整性校验。") from error


def review(
    runs: Sequence[tuple[ModelBaselineInput, Mapping[str, Any]]],
    *,
    sample_date: date,
    round_trip_cost_bps: float,
    max_positions: int,
) -> dict[str, Any]:
    from wealth_quant.modeling import prediction_task, review_return_predictions

    task = prediction_task("security.stock.return")
    plans = [frozen.experiment.plan for frozen, _ in runs]
    if not plans or any(plan.prediction_task_id != task.task_id for plan in plans):
        raise QuantGatewayInputError("当前融合入口需要来自个股收益预测任务的基线运行。")
    fingerprints = {
        (
            frozen.experiment.plan.label,
            frozen.experiment.receipt.label_definition_hash,
            frozen.experiment.receipt.split_plan_hash,
        )
        for frozen, _ in runs
    }
    if len(fingerprints) != 1:
        raise QuantGatewayInputError("请使用相同收益标签及验证样本切分的基线运行。")
    try:
        horizon = dict(zip(task.labels, task.horizons, strict=True))[plans[0].label]
        predictions = []
        for _, result in runs:
            receipt = BaselineReceipt.model_validate(result["receipt"])
            _, table = restore_native(receipt, result["model"], result["predictions"])
            predictions.append(table)
        return asdict(review_return_predictions(
            predictions, sample_date=sample_date, horizon=horizon,
            round_trip_cost_bps=round_trip_cost_bps, max_positions=max_positions,
        ))
    except (KeyError, TypeError, ValueError) as error:
        raise QuantGatewayInputError(str(error)) from error
