from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa

from app.domain.data import AssetKey, DefinitionStatus
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from scripts.data_cutover import ControlPlaneImporter, LegacyBundleExporter
from tests.test_data_cutover_export import INVENTORY, _legacy_connection


def _uow_factory(
    tmp_path: Path,
) -> tuple[
    sa.Engine,
    object,
]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'target.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    return engine, lambda: SqlAlchemyDataPlatformUnitOfWork(sessions)


def test_control_plane_import_recomputes_formal_catalog_and_is_idempotent(
    tmp_path: Path,
) -> None:
    bundle = LegacyBundleExporter(
        connection=_legacy_connection(),
        inventory_path=INVENTORY,
        output_root=tmp_path / "bundle",
    ).export()
    _, raw_factory = _uow_factory(tmp_path)
    importer = ControlPlaneImporter(
        bundle=bundle,
        unit_of_work_factory=raw_factory,
        clock=lambda: datetime(2026, 7, 30, 12, tzinfo=UTC),
    )

    first = importer.import_all()
    second = importer.import_all()

    assert first.receipt_hash == second.receipt_hash
    assert len(first.source_ids) == 13
    assert len(first.source_stream_ids) == 15
    assert {item.disposition.value for item in first.dispositions} == {"imported"}
    with raw_factory() as uow:
        assets = uow.data_assets.list_all()
        connectors = uow.source_connectors.list_active()
        streams = uow.stream_definitions.list_active()
        assert len(assets) == 13
        assert len(connectors) == 13
        assert len(streams) == 15
        daily = uow.data_contracts.get_active(AssetKey("cn_a_daily_bars"))
        assert daily is not None
        quality = uow.quality_policy_versions.get_active(daily.id)
        source_policy = uow.source_selection_policies.get_active(daily.id)
        assert quality is not None and quality.status is DefinitionStatus.ACTIVE
        assert source_policy is not None
        assert source_policy.status is DefinitionStatus.ACTIVE
