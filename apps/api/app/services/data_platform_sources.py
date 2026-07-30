"""按 active SourceSelectionPolicy 读取业务来源顺序。"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.data import (
    DataAssetModel,
    SourceModel,
    SourceSelectionPolicyEntryModel,
    SourceSelectionPolicyModel,
)


@dataclass(frozen=True)
class SelectedDataSource:
    source_id: str
    source_key: str
    name: str
    priority: int
    role: str
    config: dict[str, object]


def list_selected_sources(
    db: Session,
    *,
    asset_key: str,
) -> list[SelectedDataSource]:
    rows = db.execute(
        select(SourceSelectionPolicyEntryModel, SourceModel)
        .join(
            SourceSelectionPolicyModel,
            SourceSelectionPolicyModel.id
            == SourceSelectionPolicyEntryModel.source_selection_policy_id,
        )
        .join(
            DataAssetModel,
            DataAssetModel.id == SourceSelectionPolicyModel.data_asset_id,
        )
        .join(SourceModel, SourceModel.id == SourceSelectionPolicyEntryModel.source_id)
        .where(
            DataAssetModel.asset_key == asset_key,
            SourceSelectionPolicyModel.status == "active",
            SourceSelectionPolicyEntryModel.enabled.is_(True),
            SourceModel.enabled.is_(True),
        )
        .order_by(
            SourceSelectionPolicyEntryModel.priority.asc(),
            SourceModel.source_key.asc(),
        )
    ).all()
    return [
        SelectedDataSource(
            source_id=source.id,
            source_key=source.source_key,
            name=source.name,
            priority=entry.priority,
            role=entry.role,
            config=dict(source.config),
        )
        for entry, source in rows
    ]
