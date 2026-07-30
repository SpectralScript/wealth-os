"""业务工作流登记目标数据平台质量问题的最小边界。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.data import (
    DataAssetModel,
    DataContractModel,
    QualityIssueModel,
)


def find_open_quality_issue(
    db: Session,
    *,
    asset_key: str,
    title: str,
) -> QualityIssueModel | None:
    return db.scalar(
        select(QualityIssueModel)
        .join(DataAssetModel, DataAssetModel.id == QualityIssueModel.data_asset_id)
        .where(
            DataAssetModel.asset_key == asset_key,
            QualityIssueModel.status.in_(("open", "acknowledged")),
            QualityIssueModel.title == title,
        )
    )


def open_quality_issue(
    db: Session,
    *,
    asset_key: str,
    title: str,
    description: str,
    actor: str,
    occurred_at: datetime,
) -> QualityIssueModel:
    existing = find_open_quality_issue(db, asset_key=asset_key, title=title)
    if existing is not None:
        return existing
    asset = db.scalar(select(DataAssetModel).where(DataAssetModel.asset_key == asset_key))
    if asset is None:
        raise ValueError(f"数据资产 {asset_key} 不存在。")
    contract = db.scalar(
        select(DataContractModel)
        .where(
            DataContractModel.data_asset_id == asset.id,
            DataContractModel.status == "active",
        )
        .order_by(DataContractModel.version.desc())
    )
    if contract is None:
        raise ValueError(f"数据资产 {asset_key} 没有 active DataContract。")
    issue = QualityIssueModel(
        data_asset_id=asset.id,
        data_contract_id=contract.id,
        status="open",
        title=title,
        description=description,
        owner=None,
        resolution=None,
        approved_by=None,
        applicable_purposes=[],
        waiver_expires_at=None,
        created_by=actor,
        created_at=occurred_at,
        updated_at=occurred_at,
        acknowledged_at=None,
        resolved_at=None,
        waived_at=None,
    )
    db.add(issue)
    return issue


def resolve_quality_issue(
    issue: QualityIssueModel,
    *,
    actor: str,
    resolution: str,
    resolved_at: datetime,
) -> None:
    issue.owner = issue.owner or actor
    issue.resolution = resolution
    issue.resolved_at = resolved_at
    issue.status = "resolved"
    issue.updated_at = resolved_at
