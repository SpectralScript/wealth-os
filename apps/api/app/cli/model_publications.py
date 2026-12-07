"""把 Codex 已完成的模型研究导入已授权的 WealthOS 展示范围。"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select

from app.api.schemas.prediction_research import (
    IndustryForecastRead,
    IndustryRankingRead,
    MarketDirectionResearchRead,
    MarketForecastRead,
    MarketRiskPredictionRead,
    StockRankingRead,
    StockReturnRead,
    StockRiskRead,
)
from app.application.input_configuration import InputConfigurations
from app.application.source_control_contracts import CatalogPrincipal
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.models import User

_SCHEMAS: dict[str, type[BaseModel]] = {
    "M01": MarketForecastRead,
    "M02": MarketDirectionResearchRead,
    "M03": MarketRiskPredictionRead,
    "G01": IndustryForecastRead,
    "G02": IndustryRankingRead,
    "S01": StockRankingRead,
    "S02": StockRankingRead,
    "S03": StockReturnRead,
    "R01": StockRiskRead,
}


def publish(
    owner_email: str, entries: list[dict[str, Any]], *, archived: bool = False
) -> list[str]:
    """只登记通过展示契约校验的既有研究结果。"""
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.workspace.model_publications import publish_model_research

    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == owner_email, User.is_active.is_(True)))
        if owner is None:
            raise ValueError("找不到活动的模型研究账号。")
        principal = CatalogPrincipal(
            subject=f"user:{owner.id}", roles=frozenset(role.code for role in owner.roles),
        )
        feed = InputConfigurations._authorized_close_feed(db, principal)
    if not feed or not feed.workspace_key or not feed.market_wide or not feed.ready_through:
        raise ValueError("该账号尚未获准读取全市场研究报告。")
    root = workspace_root(Path(get_settings().wealth_quant_runtime_root), feed.workspace_key)
    allowed = set(map(DataVersionId, feed.versions))
    if archived:
        with open_workspace(WorkspaceConfig(root=root)) as workspace:
            repository = workspace.data.repository
            current = {item.data_name: item for item in map(repository.get, allowed)}
            for entry in entries:
                for version in map(DataVersionId, entry["result"]["source_versions"]):
                    if version in allowed:
                        continue
                    older = repository.get(version)
                    active = current.get(older.data_name)
                    if active is None or active.spec_hash != older.spec_hash or not (
                        {part.blob_id for part in older.partitions}
                        & {part.blob_id for part in active.partitions}
                        or (set(older.upstream_versions.values())
                            & set(active.upstream_versions.values()))
                    ):
                        raise ValueError(
                            f"归档报告的 {older.data_name} 缺少与现有授权一致的输入证据。"
                        )
                    allowed.add(version)
    records = []
    with open_workspace(
        WorkspaceConfig(root=root),
        allowed_standard_versions=tuple(allowed),
    ) as workspace:
        for entry in entries:
            task = entry["task"]
            schema = _SCHEMAS.get(task)
            if schema is None:
                raise ValueError(f"尚未登记模型报告展示契约：{task}。")
            result = schema.model_validate(entry["result"]).model_dump(
                mode="json", exclude={"publication", "versions"},
            )
            section = result.get("report") if task == "G02" else result.get("forecast")
            if result["state"] != "available" or not section:
                raise ValueError(f"{task} 缺少已完成的预测研究结果。")
            sample = date.fromisoformat(section["sample_date"])
            if sample > feed.ready_through:
                raise ValueError(f"{task} 报告超出已授权的收盘样本日。")
            variant = ""
            if task in {"R01", "M03"}:
                variant = str(float(section["loss_threshold"]))
            elif task == "G02":
                variant = str(float(section["round_trip_cost_bps"] or 0))
            elif task in {"S02", "S03"}:
                variant = result["industry_history"]
                if variant not in {"observed", "restated"}:
                    raise ValueError(f"{task} 缺少行业归属时点口径。")
            hashes = list(entry.get("model_versions", ()))
            if section.get("model_hash"):
                hashes.append(section["model_hash"])
            records.append(publish_model_research(
                workspace, task=task, horizon=section["horizon"], sample_date=sample,
                variant=variant, result=result, model_versions=hashes,
                authorization=f"{feed.source_id}:{feed.source_revision}",
                archived=archived,
            ))
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--input", type=argparse.FileType("r"), default=sys.stdin)
    parser.add_argument(
        "--archived", action="store_true", help="复核同一工作区的历史标准输入后补发"
    )
    args = parser.parse_args()
    entries = json.load(args.input)
    if not isinstance(entries, list) or not entries:
        parser.error("报告输入须为非空列表。")
    for identifier in publish(args.owner_email, entries, archived=args.archived):
        print(identifier)


if __name__ == "__main__":
    main()
