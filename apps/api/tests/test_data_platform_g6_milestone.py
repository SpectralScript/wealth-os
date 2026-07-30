from __future__ import annotations

import ast
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa

from app.application.data import (
    AssetDefinitionCompiler,
    CatalogDeployer,
    DefinitionRegistry,
)
from app.application.data.asset_definitions import (
    G6_EXTENDED_ASSET_SPECS,
    build_cn_a_daily_bars_definition,
    build_cn_a_daily_bars_quality_policy,
    build_cn_a_instruments_definition,
    build_cn_a_instruments_quality_policy,
    build_cn_a_trade_calendar_definition,
    build_cn_a_trade_calendar_quality_policy,
    build_extended_asset_definition,
    build_extended_quality_policy,
    register_cn_a_daily_bars_definition,
    register_cn_a_instruments_definition,
    register_cn_a_trade_calendar_definition,
    register_extended_asset_definitions,
)
from app.domain.data import DefinitionStatus
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

NOW = datetime(2026, 7, 30, 9, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[3]
TARGET_ROOTS = (
    REPO_ROOT / "apps/api/app/application/data/asset_definitions",
    REPO_ROOT / "apps/api/app/infrastructure/data/connectors",
)
FORBIDDEN_LEGACY_PREFIXES = (
    "app.datahub",
    "app.models.datahub",
    "app.models.market_data",
    "app.application.data_background",
    "app.application.data_imports",
    "app.application.data_jobs",
    "app.application.data_providers",
    "app.application.data_records",
)


def _uow_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'g6-catalog.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    return lambda: SqlAlchemyDataPlatformUnitOfWork(sessions)


def _registry() -> DefinitionRegistry:
    registry = DefinitionRegistry()
    register_cn_a_instruments_definition(registry)
    register_cn_a_trade_calendar_definition(registry)
    register_cn_a_daily_bars_definition(registry)
    register_extended_asset_definitions(registry)
    return registry


def _definitions() -> tuple[object, ...]:
    return (
        build_cn_a_instruments_definition(),
        build_cn_a_trade_calendar_definition(),
        build_cn_a_daily_bars_definition(),
        *(build_extended_asset_definition(spec.key) for spec in G6_EXTENDED_ASSET_SPECS),
    )


def _quality_policies() -> tuple[object, ...]:
    return (
        build_cn_a_instruments_quality_policy(),
        build_cn_a_trade_calendar_quality_policy(),
        build_cn_a_daily_bars_quality_policy(),
        *(build_extended_quality_policy(spec.key) for spec in G6_EXTENDED_ASSET_SPECS),
    )


def test_complete_g6_catalog_can_be_deployed_and_activated(
    tmp_path: Path,
) -> None:
    factory = _uow_factory(tmp_path)
    catalog = AssetDefinitionCompiler().compile(_registry())
    instants = iter(NOW + timedelta(seconds=index) for index in range(1, 20))
    deployer = CatalogDeployer(
        factory,
        clock=lambda: next(instants),
        id_factory=lambda: str(uuid5(NAMESPACE_URL, "wealth-quant:g6:catalog-revision")),
    )

    deployed = deployer.deploy(catalog, created_by="user:data-operator")
    activated = deployer.activate(
        catalog.catalog_hash,
        activated_by="user:data-operator",
    )

    assert deployed.created is True
    assert activated.changed is True
    assert len(catalog.assets) == 13
    with factory() as unit_of_work:
        for definition in _definitions():
            contract = unit_of_work.data_contracts.get_active(definition.asset.asset_key)
            assert contract is not None
            assert contract.status is DefinitionStatus.ACTIVE
            materializations = unit_of_work.materialization_definitions.list_active_for_contract(
                contract.id
            )
            assert materializations
            for check in definition.checks:
                active_check = unit_of_work.asset_check_definitions.get_active(check.code)
                assert active_check is not None
                assert active_check.status is DefinitionStatus.ACTIVE


def test_every_g6_asset_quality_policy_can_be_activated(
    tmp_path: Path,
) -> None:
    factory = _uow_factory(tmp_path)
    catalog = AssetDefinitionCompiler().compile(_registry())
    deployer = CatalogDeployer(
        factory,
        clock=lambda: NOW,
        id_factory=lambda: str(uuid5(NAMESPACE_URL, "wealth-quant:g6:quality-catalog")),
    )
    deployer.deploy(catalog, created_by="user:data-operator")
    deployer.activate(catalog.catalog_hash, activated_by="user:data-operator")

    with factory() as unit_of_work:
        for policy in _quality_policies():
            unit_of_work.quality_policy_versions.add_revision(policy)
        unit_of_work.commit()
    with factory() as unit_of_work:
        for policy in _quality_policies():
            assert unit_of_work.quality_policy_versions.transition_status(
                policy.data_contract_id,
                policy.version,
                expected=DefinitionStatus.DRAFT,
                target=DefinitionStatus.VALIDATING,
            )
            assert unit_of_work.quality_policy_versions.transition_status(
                policy.data_contract_id,
                policy.version,
                expected=DefinitionStatus.VALIDATING,
                target=DefinitionStatus.ACTIVE,
            )
        unit_of_work.commit()

    with factory() as unit_of_work:
        for definition in _definitions():
            policy = unit_of_work.quality_policy_versions.get_active(definition.contract.id)
            assert policy is not None
            assert policy.status is DefinitionStatus.ACTIVE
            assert policy.id == definition.contract.default_quality_policy_version_id


def test_g6_assets_do_not_import_legacy_data_runtime() -> None:
    violations: list[str] = []
    for root in TARGET_ROOTS:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(), filename=str(path))
            for node in ast.walk(tree):
                modules: tuple[str, ...] = ()
                if isinstance(node, ast.Import):
                    modules = tuple(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    modules = (node.module,)
                for module in modules:
                    if module.startswith(FORBIDDEN_LEGACY_PREFIXES):
                        violations.append(f"{path.relative_to(REPO_ROOT)} -> {module}")
    assert violations == []
