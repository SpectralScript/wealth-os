"""Dashboard 与交易总览消费的目标数据平台只读输入。"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import DataAsset, DataRun, QualityIssue, QualityIssueStatus


@dataclass(frozen=True, slots=True)
class DataDashboardInputs:
    assets: tuple[DataAsset, ...]
    runs: tuple[DataRun, ...]
    open_issues: tuple[QualityIssue, ...]
    configured_asset_ids: frozenset[str]


class DataDashboardReader:
    """经目标 Repository 读取有界 projection，不让业务总览查询数据平台 ORM。"""

    def __init__(self, unit_of_work_factory: DataPlatformUnitOfWorkFactory) -> None:
        self._unit_of_work_factory = unit_of_work_factory

    def read(self) -> DataDashboardInputs:
        with self._unit_of_work_factory() as uow:
            assets = tuple(
                sorted(
                    uow.data_assets.list_all(),
                    key=lambda item: (str(item.asset_key), item.id),
                )
            )
            runs = tuple(
                uow.data_runs.list_page(
                    data_asset_id=None,
                    status=None,
                    trigger_origin=None,
                    before_created_at=None,
                    before_id=None,
                    limit=200,
                )
            )
            issues = tuple(
                sorted(
                    uow.quality_issues.list_by_status(QualityIssueStatus.OPEN),
                    key=lambda item: (item.created_at, item.id),
                    reverse=True,
                )
            )
            configured_asset_ids: set[str] = set()
            for asset in assets:
                contract = uow.data_contracts.get_active(asset.asset_key)
                if (
                    contract is not None
                    and uow.source_selection_policies.get_active(contract.id) is not None
                ):
                    configured_asset_ids.add(asset.id)
        return DataDashboardInputs(
            assets=assets,
            runs=runs,
            open_issues=issues,
            configured_asset_ids=frozenset(configured_asset_ids),
        )
