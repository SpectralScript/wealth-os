from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from uuid import NAMESPACE_URL, uuid5

import pytest
import sqlalchemy as sa
from test_data_platform_definition_compiler import _asset_definition, _register

from app.application.data import (
    AssetDefinitionCompiler,
    CatalogActivationError,
    CatalogChangeKind,
    CatalogDeployBlockerCode,
    CatalogDeployConflictError,
    CatalogDeployer,
    CatalogHistoryResolutionError,
    CatalogHistoryResolver,
    CompiledCatalog,
    DefinitionRegistry,
)
from app.domain.data import (
    AssetDefinition,
    CatalogRevisionStatus,
    ContentHash,
    DataRun,
    DataScope,
    DefinitionStatus,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    RunStatus,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    CatalogRevisionModel,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

NOW = datetime(2026, 7, 29, 18, tzinfo=UTC)
SOURCE_POLICY_ID = "d1000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "d2000000-0000-0000-0000-000000000001"
RUN_ID = "d3000000-0000-0000-0000-000000000001"
SOURCE_ID = "d4000000-0000-0000-0000-000000000001"
REQUEST_HASH = ContentHash(f"sha256:{'d' * 64}")
API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def unit_of_work_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'catalog-deploy.db'}")
    mapped_engine = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped_engine)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)
    return lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory)


def _compiled_catalog(*definitions: AssetDefinition) -> CompiledCatalog:
    registry = DefinitionRegistry()
    for definition in definitions:
        _register(registry, definition)
    return AssetDefinitionCompiler().compile(registry)


def _deployer(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> CatalogDeployer:
    revision_ids = iter(
        str(uuid5(NAMESPACE_URL, f"catalog-revision:{index}")) for index in range(1, 10)
    )
    instants = iter(NOW + timedelta(seconds=index) for index in range(1, 20))
    return CatalogDeployer(
        unit_of_work_factory,
        clock=lambda: next(instants),
        id_factory=lambda: next(revision_ids),
    )


def _historical_run(
    frozen: FrozenMaterializationDefinition,
    *,
    data_asset_id: str,
    data_contract_id: str,
) -> DataRun:
    return DataRun(
        id=RUN_ID,
        data_asset_id=data_asset_id,
        data_contract_id=data_contract_id,
        source_selection_policy_id=SOURCE_POLICY_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        automation_policy_id=None,
        automation_policy_revision=None,
        firing_key=None,
        trigger_origin=TriggerOrigin.MANUAL,
        selection_mode=SelectionMode.INCREMENTAL,
        run_target=RunTarget.END_TO_END,
        scope=DataScope(
            time_range=TimeRange(NOW, NOW + timedelta(days=1)),
            partitions=(),
        ),
        frozen_materializations=(frozen,),
        frozen_source_bindings=(
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=frozen.id,
                source_id=SOURCE_ID,
                source_lock_version=1,
                source_stream_id=None,
                source_stream_lock_version=None,
            ),
        ),
        frozen_input_refs=(),
        idempotency_namespace="catalog-history:test_asset",
        idempotency_key="manual:catalog-history-v1",
        request_hash=REQUEST_HASH,
        parent_run_id=None,
        status=RunStatus.QUEUED,
        degraded=False,
        degradation_reasons=(),
        trigger_context={"source": "catalog_deploy_test"},
        summary={},
        error_code=None,
        error_message=None,
        requested_by="user:data-operator",
        created_at=NOW,
        started_at=None,
        finished_at=None,
        lock_version=1,
    )


def _run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_catalog_dry_run_has_no_writes_and_reports_added_assets(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    definition = _asset_definition("deploy_entities", include_check=True)
    catalog = _compiled_catalog(definition)
    deployer = _deployer(unit_of_work_factory)

    result = deployer.deploy(
        catalog,
        created_by="user:data-operator",
        dry_run=True,
    )

    assert result.dry_run is True
    assert result.created is False
    assert result.revision is None
    assert result.plan.ready is True
    assert result.plan.next_revision == 1
    assert result.plan.diff.changes[0].kind is CatalogChangeKind.ADDED
    with unit_of_work_factory() as unit_of_work:
        assert unit_of_work.catalog_revisions.list_revisions() == ()
        assert unit_of_work.data_assets.get_by_key(definition.asset.asset_key) is None


def test_same_compiled_catalog_deploy_is_idempotent_and_only_accepts_typed_artifact(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    catalog = _compiled_catalog(_asset_definition("deploy_entities", include_check=True))
    deployer = _deployer(unit_of_work_factory)

    first = deployer.deploy(catalog, created_by="user:data-operator")
    second = deployer.deploy(catalog, created_by="user:data-operator")

    assert first.created is True
    assert first.revision is not None
    assert first.revision.catalog_hash == catalog.catalog_hash
    assert first.revision.revision == 1
    assert second.created is False
    assert second.plan.idempotent is True
    assert second.revision == first.revision
    with unit_of_work_factory() as unit_of_work:
        assert len(unit_of_work.catalog_revisions.list_revisions()) == 1

    with pytest.raises(TypeError, match="CompiledCatalog"):
        deployer.deploy(
            cast(CompiledCatalog, {"catalog_hash": catalog.catalog_hash}),
            created_by="user:data-operator",
        )


def test_activation_promotes_draft_definitions_and_is_idempotent(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    definition = _asset_definition("deploy_entities", include_check=True)
    catalog = _compiled_catalog(definition)
    deployer = _deployer(unit_of_work_factory)
    deployer.deploy(catalog, created_by="user:data-operator")

    first = deployer.activate(
        catalog.catalog_hash,
        activated_by="user:data-operator",
    )
    second = deployer.activate(
        catalog.catalog_hash,
        activated_by="user:data-operator",
    )

    assert first.changed is True
    assert first.revision.status.value == "active"
    assert first.revision.activated_by == "user:data-operator"
    assert second.changed is False
    with unit_of_work_factory() as unit_of_work:
        contract = unit_of_work.data_contracts.get_revision(
            definition.asset.asset_key,
            definition.contract.version,
        )
        materialization = unit_of_work.materialization_definitions.get_revision(
            definition.materializations[0].code,
            definition.materializations[0].version,
        )
        check = unit_of_work.asset_check_definitions.get_revision(
            definition.checks[0].code,
            definition.checks[0].version,
        )
        assert contract is not None and contract.status is DefinitionStatus.ACTIVE
        assert materialization is not None and materialization.status is DefinitionStatus.ACTIVE
        assert check is not None and check.status is DefinitionStatus.ACTIVE


def test_invalid_activation_actor_rolls_back_all_definition_transitions(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    definition = _asset_definition("activation_actor_rollback", include_check=True)
    catalog = _compiled_catalog(definition)
    deployer = _deployer(unit_of_work_factory)
    deployer.deploy(catalog, created_by="user:data-operator")

    with pytest.raises(ValueError, match="稳定主体引用"):
        deployer.activate(
            catalog.catalog_hash,
            activated_by="not a stable actor",
        )

    with unit_of_work_factory() as unit_of_work:
        revision = unit_of_work.catalog_revisions.get_by_hash(catalog.catalog_hash)
        contract = unit_of_work.data_contracts.get_revision(
            definition.asset.asset_key,
            definition.contract.version,
        )
        materialization = unit_of_work.materialization_definitions.get_revision(
            definition.materializations[0].code,
            definition.materializations[0].version,
        )
        check = unit_of_work.asset_check_definitions.get_revision(
            definition.checks[0].code,
            definition.checks[0].version,
        )
        assert revision is not None
        assert revision.status is CatalogRevisionStatus.REGISTERED
        assert contract is not None and contract.status is DefinitionStatus.DRAFT
        assert materialization is not None and materialization.status is DefinitionStatus.DRAFT
        assert check is not None and check.status is DefinitionStatus.DRAFT


def test_catalog_revision_compare_and_swap_rejects_stale_transition(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    catalog = _compiled_catalog(_asset_definition("catalog_revision_cas"))
    deployer = _deployer(unit_of_work_factory)
    deployed = deployer.deploy(catalog, created_by="user:data-operator")
    assert deployed.revision is not None

    with unit_of_work_factory() as unit_of_work:
        assert unit_of_work.catalog_revisions.transition_status(
            deployed.revision.id,
            expected=CatalogRevisionStatus.REGISTERED,
            target=CatalogRevisionStatus.ACTIVE,
            actor="user:first-activator",
            occurred_at=NOW + timedelta(seconds=30),
        )
        unit_of_work.commit()

    with unit_of_work_factory() as unit_of_work:
        assert not unit_of_work.catalog_revisions.transition_status(
            deployed.revision.id,
            expected=CatalogRevisionStatus.REGISTERED,
            target=CatalogRevisionStatus.ACTIVE,
            actor="user:stale-activator",
            occurred_at=NOW + timedelta(seconds=31),
        )


def test_new_active_versions_create_catalog_revision_and_old_run_resolves_hash(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    first_definition = _asset_definition("deploy_entities", include_check=True)
    first_catalog = _compiled_catalog(first_definition)
    deployer = _deployer(unit_of_work_factory)
    first_deploy = deployer.deploy(
        first_catalog,
        created_by="user:data-operator",
    )
    deployer.activate(
        first_catalog.catalog_hash,
        activated_by="user:data-operator",
    )
    old_materialization = first_definition.materializations[0]
    assert old_materialization.definition_hash is not None
    historical_run = _historical_run(
        FrozenMaterializationDefinition(
            id=old_materialization.id,
            code=old_materialization.code,
            version=old_materialization.version,
            definition_hash=old_materialization.definition_hash,
        ),
        data_asset_id=first_definition.asset.id,
        data_contract_id=first_definition.contract.id,
    )

    second_definition = _asset_definition(
        "deploy_entities",
        include_check=True,
        contract_version=2,
        materialization_version=2,
        check_version=2,
    )
    second_catalog = _compiled_catalog(second_definition)
    second_deploy = deployer.deploy(
        second_catalog,
        created_by="user:data-operator",
    )
    activated = deployer.activate(
        second_catalog.catalog_hash,
        activated_by="user:data-operator",
    )

    assert first_deploy.revision is not None
    assert second_deploy.revision is not None
    assert second_deploy.revision.revision == 2
    assert second_deploy.plan.diff.changes[0].kind is CatalogChangeKind.CHANGED
    assert activated.previous_revision is not None
    assert activated.previous_revision.status.value == "superseded"
    assert activated.previous_revision.superseded_by == "user:data-operator"

    resolver = CatalogHistoryResolver(unit_of_work_factory)
    resolved = resolver.resolve_run_materializations(historical_run)
    assert len(resolved) == 1
    assert resolved[0].id == old_materialization.id
    assert resolved[0].definition_hash == old_materialization.definition_hash
    assert resolved[0].status is DefinitionStatus.DEPRECATED
    assert resolver.resolve_catalog(first_catalog.catalog_hash).revision == 1
    tampered_run = replace(
        historical_run,
        frozen_materializations=(
            replace(
                historical_run.frozen_materializations[0],
                definition_hash=ContentHash(f"sha256:{'0' * 64}"),
            ),
        ),
    )
    with pytest.raises(CatalogHistoryResolutionError, match="冻结 hash"):
        resolver.resolve_run_materializations(tampered_run)

    with unit_of_work_factory() as unit_of_work:
        active_contract = unit_of_work.data_contracts.get_active(second_definition.asset.asset_key)
        assert active_contract is not None
        assert active_contract.version.value == 2
        revisions = unit_of_work.catalog_revisions.list_revisions()
        assert [item.status.value for item in revisions] == [
            "superseded",
            "active",
        ]


def test_published_definition_change_requires_new_component_version(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    first_definition = _asset_definition("deploy_entities", include_check=True)
    first_catalog = _compiled_catalog(first_definition)
    deployer = _deployer(unit_of_work_factory)
    deployer.deploy(first_catalog, created_by="user:data-operator")
    deployer.activate(
        first_catalog.catalog_hash,
        activated_by="user:data-operator",
    )

    changed_same_version = _asset_definition(
        "deploy_entities",
        include_check=True,
        name="允许更新的资产展示名",
    )
    changed_materialization = changed_same_version.materializations[0]
    assert changed_materialization.definition_hash is not None
    changed_materialization = replace(
        changed_materialization,
        transform_version=2,
        definition_hash=None,
    )
    changed_same_version = replace(
        changed_same_version,
        materializations=(changed_materialization,),
        definition_hash=None,
    )
    changed_catalog = _compiled_catalog(changed_same_version)

    preview = deployer.deploy(
        changed_catalog,
        created_by="user:data-operator",
        dry_run=True,
    )
    assert preview.plan.ready is False
    assert {blocker.code for blocker in preview.plan.blockers} == {
        CatalogDeployBlockerCode.PUBLISHED_VERSION_CONFLICT
    }
    with pytest.raises(CatalogDeployConflictError, match="必须提升 version"):
        deployer.deploy(changed_catalog, created_by="user:data-operator")


def test_asset_removal_requires_explicit_activation_permission(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    first = _asset_definition("deploy_entities")
    second = _asset_definition("deploy_prices")
    full_catalog = _compiled_catalog(first, second)
    deployer = _deployer(unit_of_work_factory)
    deployer.deploy(full_catalog, created_by="user:data-operator")
    deployer.activate(
        full_catalog.catalog_hash,
        activated_by="user:data-operator",
    )

    reduced_catalog = _compiled_catalog(first)
    deployer.deploy(reduced_catalog, created_by="user:data-operator")

    with pytest.raises(CatalogActivationError, match="allow_removals"):
        deployer.activate(
            reduced_catalog.catalog_hash,
            activated_by="user:data-operator",
        )
    assert deployer.activate(
        reduced_catalog.catalog_hash,
        activated_by="user:data-operator",
        allow_removals=True,
    ).changed


def test_new_catalog_cannot_bypass_existing_registered_revision(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    first_catalog = _compiled_catalog(_asset_definition("pending_entities"))
    second_catalog = _compiled_catalog(_asset_definition("pending_prices"))
    deployer = _deployer(unit_of_work_factory)
    deployer.deploy(first_catalog, created_by="user:data-operator")

    preview = deployer.deploy(
        second_catalog,
        created_by="user:data-operator",
        dry_run=True,
    )

    assert preview.plan.ready is False
    assert preview.plan.blockers[0].code is CatalogDeployBlockerCode.PENDING_REVISION
    with pytest.raises(CatalogDeployConflictError, match="待激活"):
        deployer.deploy(second_catalog, created_by="user:data-operator")


def test_catalog_revision_migration_round_trip_and_database_guards(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "catalog-revision-migration.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = _run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        columns = {row[1] for row in connection.execute("PRAGMA table_info(catalog_revisions)")}
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'trigger' AND tbl_name = 'catalog_revisions'"
            )
        }
        connection.execute(
            """
            INSERT INTO catalog_revisions (
                id, revision, catalog_hash, schema_version, artifact, assets,
                status, previous_revision_id, created_by, created_at,
                activated_by, activated_at, superseded_by, superseded_at
            ) VALUES (?, 1, ?, 1, ?, ?, 'registered', NULL, ?, ?, NULL, NULL, NULL, NULL)
            """,
            (
                "e1000000-0000-0000-0000-000000000001",
                f"sha256:{'e' * 64}",
                '{"schema_version":1,"assets":[{"asset_key":"guard_probe"}]}',
                (
                    '[{"asset_key":"guard_probe",'
                    '"data_asset_id":"e2000000-0000-0000-0000-000000000001",'
                    '"data_contract_id":"e3000000-0000-0000-0000-000000000001",'
                    '"contract_version":1,'
                    f'"definition_hash":"sha256:{"f" * 64}",'
                    '"materialization_ids":[],'
                    '"check_definition_ids":[]}]'
                ),
                "system:migration-test",
                NOW.isoformat(),
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可改写"):
            connection.execute(
                "UPDATE catalog_revisions SET catalog_hash = ? WHERE revision = 1",
                (f"sha256:{'a' * 64}",),
            )
        connection.execute(
            "UPDATE catalog_revisions SET status = 'active', activated_by = ?, "
            "activated_at = ? WHERE revision = 1",
            ("user:migration-test", (NOW + timedelta(seconds=1)).isoformat()),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不能删除"):
            connection.execute("DELETE FROM catalog_revisions WHERE revision = 1")

    assert revision == ("20260730_0111",)
    assert columns == {
        "id",
        "revision",
        "catalog_hash",
        "schema_version",
        "artifact",
        "assets",
        "status",
        "previous_revision_id",
        "created_by",
        "created_at",
        "activated_by",
        "activated_at",
        "superseded_by",
        "superseded_at",
    }
    assert triggers == {
        "trg_catalog_revisions_no_delete",
        "trg_catalog_revisions_protect_update",
    }

    downgrade = _run_alembic(database_url, "downgrade", "20260729_0103")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    with sqlite3.connect(database_path) as connection:
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'catalog_revisions'"
            ).fetchone()
            is None
        )
    reupgrade = _run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def test_catalog_revision_model_matches_control_plane_contract() -> None:
    table = CatalogRevisionModel.__table__

    assert table.schema == DATA_PLATFORM_SCHEMA
    assert set(table.columns.keys()) == {
        "id",
        "revision",
        "catalog_hash",
        "schema_version",
        "artifact",
        "assets",
        "status",
        "previous_revision_id",
        "created_by",
        "created_at",
        "activated_by",
        "activated_at",
        "superseded_by",
        "superseded_at",
    }
    assert tuple(table.primary_key.columns.keys()) == ("id",)
    assert {
        tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    } == {("revision",), ("catalog_hash",)}
    assert {index.name for index in table.indexes} == {
        "uq_catalog_revisions_active",
        "uq_catalog_revisions_registered",
    }
    assert all(index.unique for index in table.indexes)


def test_postgresql_catalog_revision_guards_reject_actual_mutation() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证 CatalogRevision 数据库门禁。")

    upgrade = _run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    revision_id = "e1000000-0000-0000-0000-000000000002"
    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                inspector = sa.inspect(connection)
                assert {
                    column["name"]
                    for column in inspector.get_columns(
                        "catalog_revisions",
                        schema=DATA_PLATFORM_SCHEMA,
                    )
                } == set(CatalogRevisionModel.__table__.columns.keys())
                connection.execute(
                    CatalogRevisionModel.__table__.insert().values(
                        id=revision_id,
                        revision=2_000_000_001,
                        catalog_hash=f"sha256:{'e' * 64}",
                        schema_version=1,
                        artifact={
                            "schema_version": 1,
                            "assets": [{"asset_key": "postgres_guard_probe"}],
                        },
                        assets=[
                            {
                                "asset_key": "postgres_guard_probe",
                                "data_asset_id": "e2000000-0000-0000-0000-000000000002",
                                "data_contract_id": "e3000000-0000-0000-0000-000000000002",
                                "contract_version": 1,
                                "definition_hash": f"sha256:{'f' * 64}",
                                "materialization_ids": [],
                                "check_definition_ids": [],
                            }
                        ],
                        status="registered",
                        previous_revision_id=None,
                        created_by="system:postgres-test",
                        created_at=NOW,
                        activated_by=None,
                        activated_at=None,
                        superseded_by=None,
                        superseded_at=None,
                    )
                )
                connection.execute(
                    sa.text(
                        "UPDATE data_platform.catalog_revisions "
                        "SET status = 'active', activated_by = :actor, "
                        "activated_at = :occurred_at WHERE id = :revision_id"
                    ),
                    {
                        "actor": "user:postgres-activator",
                        "occurred_at": NOW + timedelta(seconds=1),
                        "revision_id": revision_id,
                    },
                )
                with pytest.raises(sa.exc.DBAPIError, match="不可改写"):
                    with connection.begin_nested():
                        connection.execute(
                            sa.text(
                                "UPDATE data_platform.catalog_revisions "
                                "SET catalog_hash = :catalog_hash WHERE id = :revision_id"
                            ),
                            {
                                "catalog_hash": f"sha256:{'a' * 64}",
                                "revision_id": revision_id,
                            },
                        )
                with pytest.raises(sa.exc.DBAPIError, match="不能删除"):
                    with connection.begin_nested():
                        connection.execute(
                            sa.text(
                                "DELETE FROM data_platform.catalog_revisions "
                                "WHERE id = :revision_id"
                            ),
                            {"revision_id": revision_id},
                        )
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
