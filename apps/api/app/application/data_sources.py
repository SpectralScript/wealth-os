from collections.abc import Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_providers import ensure_provider_record_from_catalog
from app.models import DataProviderRecord, DataSourceSelection
from app.schemas.datahub import (
    DataDatasetCatalogItemRead,
    DataProviderCatalogItemRead,
    DataSourceSelectionBulkRead,
    DataSourceSelectionRead,
)


class UnsupportedDataSourceSelectionError(ValueError):
    """所选数据源均不支持目标数据维度。"""


def save_dimension_source_selections(
    db: Session,
    *,
    dataset_codes: Sequence[str],
    dimension_market: str | None,
    requested_provider_codes: Sequence[str],
    supported_provider_codes: set[str],
    dataset_catalog_by_code: Mapping[str, DataDatasetCatalogItemRead],
    provider_catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> DataSourceSelectionBulkRead:
    saved: list[DataSourceSelection] = []
    for dataset_code in dataset_codes:
        catalog_dataset = dataset_catalog_by_code.get(dataset_code)
        market = catalog_dataset.market if catalog_dataset is not None else dimension_market

        existing_selections = list(
            db.scalars(
                select(DataSourceSelection).where(
                    DataSourceSelection.dataset == dataset_code,
                    DataSourceSelection.market == market,
                )
            )
        )
        for selection in existing_selections:
            if selection.provider_code not in requested_provider_codes:
                selection.is_enabled = False

        priority = 1
        for provider_code in requested_provider_codes:
            if provider_code not in supported_provider_codes:
                continue
            ensure_provider_record_from_catalog(
                db,
                code=provider_code,
                catalog_by_code=provider_catalog_by_code,
            )
            existing_selection = next(
                (item for item in existing_selections if item.provider_code == provider_code),
                None,
            )
            if existing_selection is None:
                selection = DataSourceSelection(
                    dataset=dataset_code,
                    market=market,
                    provider_code=provider_code,
                )
                db.add(selection)
                existing_selections.append(selection)
            else:
                selection = existing_selection
            selection.priority = priority
            selection.is_enabled = True
            selection.purpose = "primary" if priority == 1 else "fallback"
            selection.config = selection.config or {}
            saved.append(selection)
            priority += 1

    if not saved:
        raise UnsupportedDataSourceSelectionError

    db.commit()
    for selection in saved:
        db.refresh(selection)

    provider_by_code = {
        provider.code: provider for provider in db.scalars(select(DataProviderRecord)).all()
    }
    return DataSourceSelectionBulkRead(
        items=[
            build_selection_read(selection, provider_by_code=provider_by_code)
            for selection in saved
        ]
    )


def build_selection_read(
    selection: DataSourceSelection,
    *,
    provider_by_code: Mapping[str, DataProviderRecord],
) -> DataSourceSelectionRead:
    provider = provider_by_code.get(selection.provider_code)
    return DataSourceSelectionRead(
        id=selection.id,
        dataset=selection.dataset,
        market=selection.market,
        provider_code=selection.provider_code,
        provider_name=provider.name if provider else selection.provider_code,
        priority=selection.priority,
        is_enabled=selection.is_enabled,
        purpose=selection.purpose,
        config=selection.config,
        notes=selection.notes,
        updated_at=selection.updated_at,
    )
