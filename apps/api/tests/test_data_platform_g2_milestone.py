from __future__ import annotations

import ast
import inspect
import os
import socket
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_data_platform_architecture import (
    DATA_LAYER_ROOTS,
    boundary_violations,
    imported_modules,
)
from test_data_platform_automation_evaluator import (
    FIRE_AT,
    _policy,
    _store_policy,
)
from test_data_platform_g1_milestone import (
    _assigned_string,
    _created_tables,
    run_alembic,
)
from test_data_platform_repositories import REPOSITORY_BINDINGS
from test_data_platform_run_creation import (
    NOW,
    _creator,
    _request,
    _seed_control_plane,
)
from test_data_platform_source_selection_models import ASSET_ID
from test_data_platform_task_execution import (
    _claim,
    _coordinator,
)

import app.application.data as data_application
import app.infrastructure.data as data_infrastructure
import app.workers.data as data_workers
from app.application.data import (
    AutomationPolicyEvaluator,
    ClaimTaskRequest,
    FinishTaskAttemptRequest,
    StaticTaskRetryPolicyProvider,
    TaskClaim,
    TaskExecutionCoordinator,
    TaskRetryPolicy,
)
from app.domain.data import (
    AutomationPolicy,
    AutomationTriggerType,
    ExecutionAttemptStatus,
    OutboxEventStatus,
    RunStatus,
    TaskStatus,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

API_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = API_ROOT / "app"
G2_FOUNDATION_REVISION = "20260729_0103"
G2_HEAD_REVISION = "20260729_0108"
CURRENT_HEAD_REVISION = "20260730_0111"
G2_TABLES_BY_REVISION = {
    "20260729_0104": {"catalog_revisions"},
    "20260729_0105": {"source_configuration_audit_events"},
    "20260729_0106": {"data_run_source_bindings", "outbox_events"},
    "20260729_0107": {"automation_firings"},
    "20260729_0108": set(),
}
G2_TABLES = frozenset().union(*G2_TABLES_BY_REVISION.values())
G2_STAGE_SURFACE = {
    "DM-12": {
        "DataPlatformUnitOfWork",
        "DataPlatformUnitOfWorkFactory",
    },
    "DM-13": {
        "AssetDefinitionCompiler",
        "CompiledCatalog",
        "DefinitionRegistry",
    },
    "DM-14": {
        "CatalogDeployer",
        "CatalogHistoryResolver",
    },
    "DM-15": {
        "SourceHealthProjector",
        "SourceHealthService",
        "SourceManager",
    },
    "DM-16": {
        "DataOutboxEventRepository",
        "RunCreator",
        "RunRequest",
    },
    "DM-17": {
        "AutomationFiringRepository",
        "AutomationPolicyEvaluator",
        "AutomationScheduleCalculator",
    },
    "DM-18": {
        "TaskExecutionCoordinator",
        "TaskRetryPolicy",
    },
}
DM18_INDEXES = {
    "ix_data_task_runs_claimable",
    "ix_data_task_runs_retry_due",
    "ix_data_execution_attempts_expired",
}
G2_REPOSITORY_BINDINGS = {
    "catalog_revisions",
    "source_configuration_audits",
    "automation_firings",
    "outbox_events",
}


def _created_indexes(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "op"
        and node.func.attr == "create_index"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }


def _metadata_table(table_name: str) -> sa.Table:
    return next(
        table for table in DataPlatformBase.metadata.tables.values() if table.name == table_name
    )


def _constraint_columns(
    table: sa.Table,
    constraint_type: type[sa.ColumnCollectionConstraint],
) -> dict[str, tuple[str, ...]]:
    return {
        str(constraint.name): tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, constraint_type)
    }


def _metadata_foreign_keys(
    table: sa.Table,
) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    return {
        (
            tuple(constraint.columns.keys()),
            tuple(
                f"{element.column.table.name}.{element.column.name}"
                for element in constraint.elements
            ),
        )
        for constraint in table.foreign_key_constraints
    }


def _actual_foreign_keys(
    inspector: sa.Inspector,
    table_name: str,
    *,
    schema: str | None,
) -> set[tuple[tuple[str, ...], tuple[str, ...]]]:
    return {
        (
            tuple(item["constrained_columns"]),
            tuple(f"{item['referred_table']}.{column}" for column in item["referred_columns"]),
        )
        for item in inspector.get_foreign_keys(table_name, schema=schema)
    }


def _metadata_indexes(table: sa.Table) -> dict[str, tuple[tuple[str, ...], bool]]:
    return {
        str(index.name): (
            tuple(column.name for column in index.columns),
            index.unique,
        )
        for index in table.indexes
    }


def _actual_indexes(
    inspector: sa.Inspector,
    table_name: str,
    *,
    schema: str | None,
) -> dict[str, tuple[tuple[str, ...], bool]]:
    return {
        str(item["name"]): (
            tuple(item["column_names"]),
            bool(item["unique"]),
        )
        for item in inspector.get_indexes(table_name, schema=schema)
        if "duplicates_constraint" not in item
    }


def _assert_g2_schema_matches_metadata(
    engine: sa.Engine,
    *,
    schema: str | None,
) -> None:
    inspector = sa.inspect(engine)
    assert G2_TABLES <= set(inspector.get_table_names(schema=schema))
    mismatches: list[str] = []

    for table_name in sorted(G2_TABLES):
        table = _metadata_table(table_name)
        actual_columns = inspector.get_columns(table_name, schema=schema)
        actual_column_names = tuple(item["name"] for item in actual_columns)
        expected_column_names = tuple(table.columns.keys())
        if actual_column_names != expected_column_names:
            mismatches.append(
                f"{table_name}.columns: {actual_column_names} != {expected_column_names}"
            )
        actual_nullability = {item["name"]: bool(item["nullable"]) for item in actual_columns}
        expected_nullability = {column.name: column.nullable for column in table.columns}
        if actual_nullability != expected_nullability:
            mismatches.append(
                f"{table_name}.nullability: {actual_nullability} != {expected_nullability}"
            )
        actual_primary = inspector.get_pk_constraint(table_name, schema=schema)
        expected_primary = _constraint_columns(table, sa.PrimaryKeyConstraint)
        actual_primary_mapping = {
            str(actual_primary["name"]): tuple(actual_primary["constrained_columns"])
        }
        if actual_primary_mapping != expected_primary:
            mismatches.append(
                f"{table_name}.primary_key: {actual_primary_mapping} != {expected_primary}"
            )
        actual_uniques = {
            str(item["name"]): tuple(item["column_names"])
            for item in inspector.get_unique_constraints(
                table_name,
                schema=schema,
            )
        }
        expected_uniques = _constraint_columns(table, sa.UniqueConstraint)
        if actual_uniques != expected_uniques:
            mismatches.append(
                f"{table_name}.unique_constraints: {actual_uniques} != {expected_uniques}"
            )
        actual_foreign_keys = _actual_foreign_keys(
            inspector,
            table_name,
            schema=schema,
        )
        expected_foreign_keys = _metadata_foreign_keys(table)
        if actual_foreign_keys != expected_foreign_keys:
            mismatches.append(
                f"{table_name}.foreign_keys: {actual_foreign_keys} != {expected_foreign_keys}"
            )
        actual_indexes = _actual_indexes(
            inspector,
            table_name,
            schema=schema,
        )
        expected_indexes = _metadata_indexes(table)
        if actual_indexes != expected_indexes:
            mismatches.append(f"{table_name}.indexes: {actual_indexes} != {expected_indexes}")

    for table_name in ("data_task_runs", "data_execution_attempts"):
        actual_indexes = _actual_indexes(
            inspector,
            table_name,
            schema=schema,
        )
        expected_indexes = _metadata_indexes(_metadata_table(table_name))
        if actual_indexes != expected_indexes:
            mismatches.append(f"{table_name}.indexes: {actual_indexes} != {expected_indexes}")

    if mismatches:
        raise AssertionError("G2 数据库 schema 与 ORM metadata 不一致：\n" + "\n".join(mismatches))


def _unit_of_work_factory(
    engine: sa.Engine,
    *,
    test_mode: bool,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    session_factory = create_data_platform_session_factory(
        engine,
        test_mode=test_mode,
    )

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    return factory


def _publish_outbox(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    event_id: str,
    *,
    claimed_at: datetime,
) -> None:
    with unit_of_work_factory() as unit_of_work:
        event = unit_of_work.outbox_events.get(event_id)
        assert event is not None
        claimed = event.claim(
            claimed_by="worker:outbox-g2",
            claimed_at=claimed_at,
            claim_expires_at=claimed_at + timedelta(seconds=30),
        )
        assert unit_of_work.outbox_events.update_delivery(
            claimed,
            expected_lock_version=event.lock_version,
        )
        unit_of_work.commit()
    with unit_of_work_factory() as unit_of_work:
        event = unit_of_work.outbox_events.get(event_id)
        assert event is not None
        published = event.mark_published(published_at=claimed_at + timedelta(seconds=1))
        assert unit_of_work.outbox_events.update_delivery(
            published,
            expected_lock_version=event.lock_version,
        )
        unit_of_work.commit()


def _zero_delay_retry_provider() -> StaticTaskRetryPolicyProvider:
    return StaticTaskRetryPolicyProvider(
        default=TaskRetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0,
            max_delay_seconds=0,
        )
    )


def _synchronize_evaluators(
    evaluators: Sequence[AutomationPolicyEvaluator],
) -> None:
    barrier = threading.Barrier(len(evaluators))
    for evaluator in evaluators:
        original = evaluator._schedule.plan_due

        def synchronized_plan(
            selected_policy: AutomationPolicy,
            *,
            observed_at: datetime,
            original_plan: Callable[..., object] = original,
        ) -> object:
            planned = original_plan(
                selected_policy,
                observed_at=observed_at,
            )
            barrier.wait(timeout=10)
            return planned

        evaluator._schedule.plan_due = synchronized_plan  # type: ignore[assignment]


def test_g2_stage_surface_repository_coverage_and_code_boundaries(
    tmp_path: Path,
) -> None:
    for stage, names in G2_STAGE_SURFACE.items():
        assert names <= set(data_application.__all__), stage
        assert all(hasattr(data_application, name) for name in names), stage
    assert "DataTaskWorkerRuntime" in data_workers.__all__
    assert hasattr(data_workers, "DataTaskWorkerRuntime")

    assert len(REPOSITORY_BINDINGS) >= 31
    assert G2_REPOSITORY_BINDINGS <= set(REPOSITORY_BINDINGS)
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'g2-surface.db'}")
    mapped_engine = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped_engine)
    factory = _unit_of_work_factory(engine, test_mode=True)
    with factory() as unit_of_work:
        for attribute, (
            protocol_name,
            implementation_name,
        ) in REPOSITORY_BINDINGS.items():
            repository = getattr(unit_of_work, attribute)
            protocol = getattr(data_application, protocol_name)
            implementation = getattr(
                data_infrastructure,
                implementation_name,
            )
            assert isinstance(repository, protocol), attribute
            assert isinstance(repository, implementation), attribute
            for method_name, protocol_method in protocol.__dict__.items():
                if method_name.startswith("_") or not callable(protocol_method):
                    continue
                assert inspect.signature(getattr(implementation, method_name)) == inspect.signature(
                    protocol_method
                )
    engine.dispose()

    boundary_errors: list[str] = []
    for layer, root in DATA_LAYER_ROOTS.items():
        for path in sorted(root.rglob("*.py")):
            boundary_errors.extend(
                boundary_violations(
                    layer,
                    path,
                    path.read_text(encoding="utf-8"),
                )
            )
    assert boundary_errors == []

    premature_edges: list[str] = []
    target_api_composition = {
        APP_ROOT / "api/v1/data_platform.py",
        APP_ROOT / "api/dependencies/data_platform.py",
        APP_ROOT / "workers/data/composition.py",
    }
    for root in (APP_ROOT / "api", APP_ROOT / "workers"):
        for path in sorted(root.rglob("*.py")):
            if path in target_api_composition:
                continue
            modules = imported_modules(
                path,
                path.read_text(encoding="utf-8"),
            )
            if path.is_relative_to(APP_ROOT / "workers/data"):
                forbidden = {
                    module
                    for module in modules
                    if module == "app.infrastructure.data"
                    or module.startswith("app.infrastructure.data.")
                    or module == "sqlalchemy"
                    or module.startswith("sqlalchemy.")
                    or module == "celery"
                    or module.startswith("celery.")
                }
            else:
                forbidden = {
                    module
                    for module in modules
                    if module == "app.application.data"
                    or module.startswith("app.application.data.")
                    or module == "app.infrastructure.data"
                    or module.startswith("app.infrastructure.data.")
                }
            premature_edges.extend(
                f"{path.relative_to(API_ROOT)} -> {module}" for module in sorted(forbidden)
            )
    assert premature_edges == []

    incomplete_markers: list[str] = []
    for root in (
        APP_ROOT / "application/data",
        APP_ROOT / "workers/data",
    ):
        for path in sorted(root.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            for marker in ("TODO", "FIXME", "NotImplementedError"):
                if marker in source:
                    incomplete_markers.append(f"{path.relative_to(API_ROOT)}: {marker}")
    assert incomplete_markers == []


def test_g2_has_exact_migration_ownership_and_control_plane_indexes() -> None:
    previous_revision = G2_FOUNDATION_REVISION
    for revision, expected_tables in G2_TABLES_BY_REVISION.items():
        paths = list((API_ROOT / "alembic/versions").glob(f"{revision}_*.py"))
        assert len(paths) == 1
        path = paths[0]
        assert _assigned_string(path, "revision") == revision
        assert _assigned_string(path, "down_revision") == previous_revision
        assert _created_tables(path) == expected_tables
        previous_revision = revision
    assert previous_revision == G2_HEAD_REVISION

    dm18_path = next((API_ROOT / "alembic/versions").glob("20260729_0108_*.py"))
    assert _created_indexes(dm18_path) == DM18_INDEXES
    assert G2_TABLES <= {table.name for table in DataPlatformBase.metadata.tables.values()}


def test_sqlite_g2_schema_round_trip_matches_metadata(tmp_path: Path) -> None:
    database_path = tmp_path / "g2-milestone.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        _assert_g2_schema_matches_metadata(engine, schema=None)
        with engine.connect() as connection:
            revision = connection.scalar(sa.text("SELECT version_num FROM alembic_version"))
            sqlite_indexes = {
                row[0]
                for row in connection.exec_driver_sql(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                )
            }
        assert revision == CURRENT_HEAD_REVISION
        assert DM18_INDEXES <= sqlite_indexes
    finally:
        engine.dispose()

    downgrade = run_alembic(
        database_url,
        "downgrade",
        G2_FOUNDATION_REVISION,
    )
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        inspector = sa.inspect(engine)
        assert not G2_TABLES & set(inspector.get_table_names())
        remaining_indexes = {
            item["name"]
            for table_name in (
                "data_task_runs",
                "data_execution_attempts",
            )
            for item in inspector.get_indexes(table_name)
        }
        assert not DM18_INDEXES & remaining_indexes
    finally:
        engine.dispose()

    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        _assert_g2_schema_matches_metadata(engine, schema=None)
    finally:
        engine.dispose()


def test_create_run_outbox_publish_and_lost_worker_recovery_are_network_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'g2-control-plane.db'}")
    mapped_engine = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped_engine)
    factory = _unit_of_work_factory(engine, test_mode=True)
    _seed_control_plane(factory)

    def reject_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("G2 控制面不得访问外部网络。")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    created = _creator(factory).create(_request())
    _publish_outbox(
        factory,
        created.outbox_event.id,
        claimed_at=NOW + timedelta(seconds=10),
    )

    coordinator = _coordinator(factory)
    first = _claim(coordinator, worker="worker:g2-lost")
    expired_at = first.attempt.lease_expires_at + timedelta(seconds=1)
    recovery = coordinator.reclaim_expired(observed_at=expired_at)
    assert recovery.retried == 1
    assert coordinator.release_due_retries(observed_at=expired_at) == 1
    second = coordinator.claim_ready_task(
        ClaimTaskRequest(
            queue_name="data.default",
            worker_id="worker:g2-takeover",
            lease_seconds=60,
        ),
        observed_at=expired_at + timedelta(seconds=1),
    )
    assert second is not None
    coordinator.start_attempt(
        second.attempt.id,
        second.lease_token,
        observed_at=expired_at + timedelta(seconds=2),
    )
    coordinator.finish_attempt(
        FinishTaskAttemptRequest(
            attempt_id=second.attempt.id,
            lease_token=second.lease_token,
            outcome=ExecutionAttemptStatus.SUCCEEDED,
            output_refs=("task-output:g2-plan",),
        ),
        observed_at=expired_at + timedelta(seconds=3),
    )

    with factory() as unit_of_work:
        runs = tuple(unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10))
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(created.run.id))
        attempts = tuple(unit_of_work.execution_attempts.list_for_task(created.initial_task.id))
        outbox = unit_of_work.outbox_events.get(created.outbox_event.id)
    engine.dispose()

    assert len(runs) == 1
    assert len(tasks) == 1
    assert tasks[0].status is TaskStatus.SUCCEEDED
    assert [attempt.attempt_number for attempt in attempts] == [1, 2]
    assert [attempt.status for attempt in attempts] == [
        ExecutionAttemptStatus.LEASE_EXPIRED,
        ExecutionAttemptStatus.SUCCEEDED,
    ]
    assert first.run.id == second.run.id == created.run.id
    assert first.task.id == second.task.id == created.initial_task.id
    assert outbox is not None
    assert outbox.status is OutboxEventStatus.PUBLISHED
    assert outbox.attempt_count == 1


def test_postgresql_g2_schema_matches_metadata_and_round_trips() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境执行 G2 schema 总门禁。")

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        _assert_g2_schema_matches_metadata(
            engine,
            schema=DATA_PLATFORM_SCHEMA,
        )
        with engine.connect() as connection:
            index_definitions = {
                row.indexname: row.indexdef
                for row in connection.execute(
                    sa.text(
                        "SELECT indexname, indexdef FROM pg_indexes "
                        "WHERE schemaname = 'data_platform'"
                    )
                )
            }
        for index_name in (
            "uq_catalog_revisions_active",
            "uq_catalog_revisions_registered",
            "uq_data_execution_attempts_active_task",
        ):
            assert "UNIQUE INDEX" in index_definitions[index_name]
            assert " WHERE " in index_definitions[index_name]
    finally:
        engine.dispose()

    downgrade = run_alembic(
        database_url,
        "downgrade",
        G2_FOUNDATION_REVISION,
    )
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        inspector = sa.inspect(engine)
        assert not G2_TABLES & set(inspector.get_table_names(schema=DATA_PLATFORM_SCHEMA))
    finally:
        engine.dispose()

    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
    engine = sa.create_engine(database_url)
    try:
        _assert_g2_schema_matches_metadata(
            engine,
            schema=DATA_PLATFORM_SCHEMA,
        )
    finally:
        engine.dispose()


def test_postgresql_g2_automation_competition_and_worker_fault_recovery() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境执行 G2 并发与故障总门禁。")

    # 并发门禁使用当前 ORM 写入控制面，数据库也必须升级到当前 head；
    # G2 历史迁移链由迁移所有权测试单独冻结。
    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    factory = _unit_of_work_factory(engine, test_mode=False)
    try:
        _seed_control_plane(factory)
        policy = _policy(AutomationTriggerType.ONCE)
        _store_policy(factory, policy)
        evaluators = (
            AutomationPolicyEvaluator(factory, clock=lambda: FIRE_AT),
            AutomationPolicyEvaluator(factory, clock=lambda: FIRE_AT),
        )
        _synchronize_evaluators(evaluators)
        with ThreadPoolExecutor(max_workers=2) as executor:
            evaluation_results = tuple(
                executor.map(
                    lambda evaluator: evaluator.evaluate_revision(
                        policy.policy_key,
                        policy.revision,
                        observed_at=FIRE_AT,
                    ),
                    evaluators,
                )
            )
        run_ids = {result.runs[0].id for result in evaluation_results}
        assert len(run_ids) == 1
        run_id = next(iter(run_ids))

        worker_barrier = threading.Barrier(2)
        coordinators = (
            TaskExecutionCoordinator(
                factory,
                retry_policy_provider=_zero_delay_retry_provider(),
            ),
            TaskExecutionCoordinator(
                factory,
                retry_policy_provider=_zero_delay_retry_provider(),
            ),
        )

        def compete(
            item: tuple[int, TaskExecutionCoordinator],
        ) -> TaskClaim | None:
            number, coordinator = item
            worker_barrier.wait(timeout=10)
            return coordinator.claim_ready_task(
                ClaimTaskRequest(
                    queue_name="data.default",
                    worker_id=f"worker:g2-postgres-{number}",
                    lease_seconds=15,
                ),
                observed_at=FIRE_AT + timedelta(minutes=1),
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            claims = tuple(
                executor.map(
                    compete,
                    enumerate(coordinators, start=1),
                )
            )
        winners = tuple(claim for claim in claims if claim is not None)
        assert len(winners) == 1
        first = winners[0]
        expired_at = first.attempt.lease_expires_at + timedelta(seconds=1)
        recovery = coordinators[0].reclaim_expired(
            observed_at=expired_at,
        )
        assert recovery.retried == 1
        assert (
            coordinators[0].release_due_retries(
                observed_at=expired_at,
            )
            == 1
        )
        takeover = coordinators[0].claim_ready_task(
            ClaimTaskRequest(
                queue_name="data.default",
                worker_id="worker:g2-postgres-takeover",
                lease_seconds=15,
            ),
            observed_at=expired_at + timedelta(seconds=1),
        )
        assert takeover is not None
        coordinators[0].start_attempt(
            takeover.attempt.id,
            takeover.lease_token,
            observed_at=expired_at + timedelta(seconds=2),
        )
        coordinators[0].finish_attempt(
            FinishTaskAttemptRequest(
                attempt_id=takeover.attempt.id,
                lease_token=takeover.lease_token,
                outcome=ExecutionAttemptStatus.SUCCEEDED,
                output_refs=("task-output:g2-postgres",),
            ),
            observed_at=expired_at + timedelta(seconds=3),
        )

        with factory() as unit_of_work:
            runs = tuple(unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10))
            firings = tuple(
                unit_of_work.automation_firings.list_for_policy(
                    policy.id,
                    policy.revision,
                    limit=10,
                )
            )
            tasks = tuple(unit_of_work.data_task_runs.list_for_run(run_id))
            attempts = tuple(unit_of_work.execution_attempts.list_for_task(tasks[0].id))
            outbox = unit_of_work.outbox_events.get_for_aggregate(
                run_id,
                "data_run.queued",
                1,
            )
        assert len(runs) == 1
        assert len(firings) == 1
        assert len(tasks) == 1
        assert len(attempts) == 2
        assert attempts[0].status is ExecutionAttemptStatus.LEASE_EXPIRED
        assert attempts[1].status is ExecutionAttemptStatus.SUCCEEDED
        assert tasks[0].status is TaskStatus.SUCCEEDED
        assert first.run.id == takeover.run.id == run_id
        assert first.task.id == takeover.task.id == tasks[0].id
        assert outbox is not None
        assert outbox.status is OutboxEventStatus.PENDING
        assert any(result.concurrent_reuse for result in evaluation_results)
        assert runs[0].status is RunStatus.SUCCEEDED
    finally:
        engine.dispose()
        cleanup = run_alembic(
            database_url,
            "downgrade",
            "20260801_0115",
        )
        restore = run_alembic(database_url, "upgrade", "head")
        assert cleanup.returncode == 0, cleanup.stdout + cleanup.stderr
        assert restore.returncode == 0, restore.stdout + restore.stderr
