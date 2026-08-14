from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import sqlalchemy as sa
from test_data_platform_materialization_facts import raw_object
from test_data_platform_run_creation import (
    PRIMARY_SOURCE_ID,
    _creator,
    _request,
    _seed_control_plane,
)
from test_data_platform_snapshot_releases import (
    RELEASE_1_ID,
    asset_release,
    data_run,
    dataset_snapshot,
)

from app.application.data import (
    CommitCheckpointRequest,
    DailyRangePartitionPlanner,
    PartitionPlanningBudgetError,
    PartitionPlanningConcurrencyError,
    PartitionPlanningError,
    PublishedWatermarkAdvancer,
    RunPartitionPlanner,
    SafeCheckpointCommitter,
    SafeCheckpointError,
    WatermarkAdvanceError,
)
from app.domain.data import (
    ContentHash,
    DataExecutionAttempt,
    DataScope,
    DataTaskKind,
    DataTaskRun,
    ExecutionAttemptStatus,
    PartitionKey,
    RunPartition,
    RunPartitionStatus,
    RunStatus,
    SelectionMode,
    TaskKey,
    TaskStatus,
    TimeRange,
    TriggerOrigin,
    WatermarkPosition,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

NOW = datetime(2026, 7, 29, 20, tzinfo=UTC)
API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def unit_of_work_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'dm19-control.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    _seed_control_plane(factory)
    return factory


def test_daily_planner_supports_all_selection_modes_and_bounded_backfill() -> None:
    planner = DailyRangePartitionPlanner()
    scope = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=2)),
        partitions=(PartitionKey({"market": "CN"}),),
        entity_ids=("000001.SZ",),
    )

    for mode in (SelectionMode.RANGE, SelectionMode.REPLAY):
        planned = planner.plan(
            scope=scope,
            selection_mode=mode,
            incremental_after=None,
        )
        assert len(planned) == 3
        assert planned[0].scope.time_range.start == datetime(2026, 7, 29, tzinfo=UTC)
        assert dict(planned[0].partition_key.dimensions)["market"] == "CN"

    incremental = planner.plan(
        scope=scope,
        selection_mode=SelectionMode.INCREMENTAL,
        incremental_after=NOW + timedelta(hours=12),
    )
    assert incremental[0].scope.time_range.start == datetime(2026, 7, 30, tzinfo=UTC)

    explicit = planner.plan(
        scope=scope,
        selection_mode=SelectionMode.PARTITIONS,
        incremental_after=None,
    )
    assert tuple(item.partition_key for item in explicit) == scope.partitions

    too_wide = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=2)),
        partitions=tuple(PartitionKey({"market": f"M{index:03d}"}) for index in range(501)),
    )
    with pytest.raises(PartitionPlanningBudgetError, match="最多 1000"):
        planner.plan(
            scope=too_wide,
            selection_mode=SelectionMode.RANGE,
            incremental_after=None,
        )


def test_daily_planner_rejects_more_than_three_logical_dimensions() -> None:
    planner = DailyRangePartitionPlanner()
    scope = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "board": "main", "currency": "CNY"}),),
    )

    with pytest.raises(PartitionPlanningError, match="不能超过 3 维"):
        planner.plan(
            scope=scope,
            selection_mode=SelectionMode.RANGE,
            incremental_after=None,
        )


def test_daily_planner_rejects_explicit_four_dimension_partition() -> None:
    planner = DailyRangePartitionPlanner()
    scope = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(
            PartitionKey(
                {
                    "market": "CN",
                    "board": "main",
                    "currency": "CNY",
                    "source": "tushare",
                }
            ),
        ),
    )

    with pytest.raises(PartitionPlanningError, match="不能超过 3 维"):
        planner.plan(
            scope=scope,
            selection_mode=SelectionMode.PARTITIONS,
            incremental_after=None,
        )


def test_daily_planner_supports_contract_specific_partition_field() -> None:
    planner = DailyRangePartitionPlanner(partition_field="trade_date")
    planned = planner.plan(
        scope=DataScope(
            time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        ),
        selection_mode=SelectionMode.RANGE,
        incremental_after=None,
    )

    assert tuple(dict(item.partition_key.dimensions) for item in planned) == (
        {"trade_date": "2026-07-29"},
        {"trade_date": "2026-07-30"},
    )

    shanghai = DailyRangePartitionPlanner(
        partition_field="trade_date",
        timezone="Asia/Shanghai",
    ).plan(
        scope=DataScope(
            time_range=TimeRange(
                datetime(2026, 7, 28, 16, tzinfo=UTC),
                datetime(2026, 7, 29, 16, tzinfo=UTC),
            ),
        ),
        selection_mode=SelectionMode.RANGE,
        incremental_after=None,
    )
    assert tuple(dict(item.partition_key.dimensions) for item in shanghai) == (
        {"trade_date": "2026-07-29"},
    )


def test_partition_planning_reserves_quota_once_and_retry_reuses_committed_plan(
    unit_of_work_factory: Callable,
) -> None:
    created = _creator(unit_of_work_factory).create(_request(source_id=PRIMARY_SOURCE_ID))
    planner = RunPartitionPlanner(unit_of_work_factory, clock=lambda: NOW)

    first = planner.plan(created.run.id, observed_at=NOW)
    second = planner.plan(created.run.id, observed_at=NOW)

    assert first.run.status is RunStatus.RUNNING
    assert first.waiting_quota is False
    assert len(first.partitions) == 2
    assert len(first.quota_events) == 1
    assert second.reused is True
    assert second.partitions == first.partitions
    with unit_of_work_factory() as unit_of_work:
        assert len(unit_of_work.source_quota_ledger.list_for_run(created.run.id)) == 1
        account = unit_of_work.source_quota_accounts.get_for_stream(
            first.partitions[0].source_id,
            first.partitions[0].source_stream_id,
        )
        assert account is not None
        assert account.day_requests_reserved == 2


def test_hard_provider_quota_moves_manual_run_to_waiting_and_cannot_be_bypassed(
    unit_of_work_factory: Callable,
) -> None:
    with unit_of_work_factory() as unit_of_work:
        source = unit_of_work.sources.get(PRIMARY_SOURCE_ID)
        assert source is not None
        limited = replace(
            source,
            quota_policy={"max_requests_per_day": 1},
            lock_version=source.lock_version + 1,
        )
        assert unit_of_work.sources.update(
            limited,
            expected_lock_version=source.lock_version,
        )
        unit_of_work.commit()

    created = _creator(unit_of_work_factory).create(
        _request(
            source_id=PRIMARY_SOURCE_ID,
            idempotency_key="manual:quota-cannot-bypass",
            execution_budget={"max_requests": 10_000},
        )
    )
    planner = RunPartitionPlanner(unit_of_work_factory, clock=lambda: NOW)
    first = planner.plan(created.run.id, observed_at=NOW)
    second = planner.plan(created.run.id, observed_at=NOW)

    assert created.run.trigger_origin is TriggerOrigin.MANUAL
    assert first.run.status is RunStatus.WAITING_QUOTA
    assert first.waiting_quota is True
    assert first.quota_events[0].reason_code == "day_requests_exhausted"
    assert second.waiting_quota is True
    with unit_of_work_factory() as unit_of_work:
        assert len(unit_of_work.source_quota_ledger.list_for_run(created.run.id)) == 1


def test_frozen_source_version_drift_rejects_planning(
    unit_of_work_factory: Callable,
) -> None:
    created = _creator(unit_of_work_factory).create(_request(source_id=PRIMARY_SOURCE_ID))
    with unit_of_work_factory() as unit_of_work:
        source = unit_of_work.sources.get(PRIMARY_SOURCE_ID)
        assert source is not None
        changed = replace(
            source,
            name="版本已漂移的来源",
            lock_version=source.lock_version + 1,
        )
        assert unit_of_work.sources.update(
            changed,
            expected_lock_version=source.lock_version,
        )
        unit_of_work.commit()

    with pytest.raises(PartitionPlanningConcurrencyError, match="漂移"):
        RunPartitionPlanner(unit_of_work_factory, clock=lambda: NOW).plan(
            created.run.id,
            observed_at=NOW,
        )


class _ScalarRepository:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    def get(self, value_id: str) -> object | None:
        return self.values.get(value_id)


class _MutableRepository(_ScalarRepository):
    def update(self, value: object, *, expected_lock_version: int) -> bool:
        current = self.values[value.id]
        if current.lock_version != expected_lock_version:
            return False
        self.values[value.id] = value
        return True

    update_state = update


class _WatermarkRepository:
    def __init__(self) -> None:
        self.values: list[object] = []

    def get(self, *_identity: object) -> object | None:
        return self.values[0] if self.values else None

    def add(self, value: object) -> None:
        self.values.append(value)

    def update(self, value: object, *, expected_lock_version: int) -> bool:
        current = self.values[0]
        if current.lock_version != expected_lock_version:
            return False
        self.values[0] = value
        return True


class _FakeUnitOfWork(SimpleNamespace):
    def __enter__(self) -> _FakeUnitOfWork:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def _checkpoint_context() -> tuple[_FakeUnitOfWork, str, str, str, str]:
    run_id = str(uuid4())
    partition_id = str(uuid4())
    task_id = str(uuid4())
    attempt_id = str(uuid4())
    lease_token = "lease-token-for-dm19"
    scope = DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"date": "2026-07-29"}),),
    )
    partition = RunPartition(
        id=partition_id,
        run_id=run_id,
        data_contract_id=str(uuid4()),
        source_selection_policy_id=str(uuid4()),
        logical_partition_key="date=2026-07-29",
        partition_key=scope.partitions[0],
        scope=scope,
        status=RunPartitionStatus.RUNNING,
        selected_policy_entry_priority=1,
        selected_materialization_definition_id=str(uuid4()),
        source_id=str(uuid4()),
        source_stream_id=str(uuid4()),
        checkpoint=None,
        attempt_count=1,
        raw_count=0,
        row_count=0,
        byte_count=0,
        error_code=None,
        error_message=None,
        created_at=NOW,
        started_at=NOW,
        finished_at=None,
        lock_version=1,
    )
    task = DataTaskRun(
        id=task_id,
        run_id=run_id,
        run_partition_id=partition_id,
        task_key=TaskKey("extract_raw_page"),
        task_kind=DataTaskKind.EXTRACT_RAW,
        sequence=1,
        idempotency_key=f"run:{run_id}:extract_raw:date:2026-07-29",
        dependency_keys=(),
        input_refs=(),
        output_refs=(),
        checkpoint=None,
        status=TaskStatus.RUNNING,
        error_code=None,
        error_message=None,
        created_at=NOW,
        started_at=NOW,
        finished_at=None,
        next_retry_at=None,
        lock_version=1,
    )
    attempt = DataExecutionAttempt(
        id=attempt_id,
        task_run_id=task_id,
        attempt_number=1,
        status=ExecutionAttemptStatus.RUNNING,
        queue_name="data.extract",
        worker_id="worker:dm19",
        lease_token_hash=ContentHash("sha256:" + hashlib.sha256(lease_token.encode()).hexdigest()),
        lease_acquired_at=NOW,
        lease_expires_at=NOW + timedelta(minutes=5),
        heartbeat_at=NOW,
        started_at=NOW,
        finished_at=None,
        exit_code=None,
        exit_reason=None,
        error_code=None,
        error_message=None,
        resource_usage={},
        created_at=NOW,
        lock_version=1,
    )
    raw = raw_object()
    unit_of_work = _FakeUnitOfWork(
        data_task_runs=_MutableRepository({task.id: task}),
        run_partitions=_MutableRepository({partition.id: partition}),
        execution_attempts=_ScalarRepository({attempt.id: attempt}),
        raw_objects=_ScalarRepository({raw.id: raw}),
        extraction_events=_ScalarRepository({}),
    )
    return unit_of_work, task_id, partition_id, attempt_id, lease_token


def test_safe_checkpoint_requires_live_lease_and_durable_evidence_and_is_idempotent() -> None:
    unit_of_work, task_id, partition_id, attempt_id, lease_token = _checkpoint_context()
    committer = SafeCheckpointCommitter(lambda: unit_of_work, clock=lambda: NOW)
    request = CommitCheckpointRequest(
        task_run_id=task_id,
        run_partition_id=partition_id,
        attempt_id=attempt_id,
        lease_token=lease_token,
        cursor={"page": 1},
        committed_evidence_refs=(f"raw_object:{raw_object().id}",),
    )

    first = committer.commit(request, observed_at=NOW + timedelta(seconds=1))
    second = committer.commit(request, observed_at=NOW + timedelta(seconds=2))

    assert first.checkpoint.version == 1
    assert second.reused is True
    assert second.checkpoint == first.checkpoint
    with pytest.raises(SafeCheckpointError, match="lease token"):
        committer.commit(
            replace(request, lease_token="wrong-lease-token"),
            observed_at=NOW + timedelta(seconds=3),
        )
    with pytest.raises(SafeCheckpointError, match="证据不存在"):
        committer.commit(
            replace(
                request,
                cursor={"page": 2},
                committed_evidence_refs=(f"raw_object:{uuid4()}",),
            ),
            observed_at=NOW + timedelta(seconds=3),
        )


def test_watermark_advances_only_from_persisted_release_and_reuses_same_release() -> None:
    run = data_run()
    snapshot = dataset_snapshot(
        watermark_after={
            "version": 1,
            "positions": (
                {
                    "partition_key": {"stream": "daily"},
                    "effective_through": "2026-07-30T00:00:00Z",
                    "known_through": "2026-07-30T01:00:00Z",
                },
            ),
        }
    )
    release = asset_release()
    releases = _ScalarRepository({})
    watermarks = _WatermarkRepository()
    unit_of_work = _FakeUnitOfWork(
        data_runs=_ScalarRepository({run.id: run}),
        asset_releases=releases,
        dataset_snapshots=_ScalarRepository({snapshot.id: snapshot}),
        data_watermarks=watermarks,
    )
    advancer = PublishedWatermarkAdvancer(
        lambda: unit_of_work,
        clock=lambda: release.published_at + timedelta(seconds=1),
    )

    with pytest.raises(WatermarkAdvanceError, match="不存在"):
        advancer.advance(run_id=run.id, release_id=RELEASE_1_ID)
    releases.values[release.id] = release
    first = advancer.advance(run_id=run.id, release_id=release.id)
    second = advancer.advance(run_id=run.id, release_id=release.id)

    assert first.advanced_count == 1
    assert first.watermarks[0].release_id == release.id
    assert second.reused_count == 1
    current = first.watermarks[0]
    with pytest.raises(ValueError, match="不得倒退"):
        current.advance(
            WatermarkPosition(
                partition_key=current.partition_key,
                effective_through=current.effective_through - timedelta(days=1),
                known_through=current.known_through,
            ),
            snapshot_id=current.snapshot_id,
            release_id=current.release_id,
            updated_by_run_id=current.updated_by_run_id,
            updated_at=current.updated_at + timedelta(seconds=1),
        )


def test_replay_never_advances_watermark() -> None:
    run = replace(
        data_run(),
        selection_mode=SelectionMode.REPLAY,
        frozen_input_refs=("dataset_snapshot:historic",),
    )
    snapshot = dataset_snapshot(
        watermark_after={
            "version": 1,
            "positions": (
                {
                    "partition_key": {"stream": "daily"},
                    "effective_through": "2026-07-30T00:00:00Z",
                    "known_through": "2026-07-30T01:00:00Z",
                },
            ),
        }
    )
    release = asset_release()
    watermarks = _WatermarkRepository()
    unit_of_work = _FakeUnitOfWork(
        data_runs=_ScalarRepository({run.id: run}),
        asset_releases=_ScalarRepository({release.id: release}),
        dataset_snapshots=_ScalarRepository({snapshot.id: snapshot}),
        data_watermarks=watermarks,
    )

    result = PublishedWatermarkAdvancer(lambda: unit_of_work).advance(
        run_id=run.id,
        release_id=release.id,
        observed_at=release.published_at + timedelta(seconds=1),
    )
    assert result.advanced_count == 0
    assert watermarks.values == []


def test_dm19_migration_round_trip_and_database_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "dm19.sqlite"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path}"
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"

    def alembic(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=API_ROOT,
            env=environment,
            capture_output=True,
            check=False,
            text=True,
        )

    upgrade = alembic("upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        triggers = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }
    assert revision == ("20260730_0111",)
    assert {
        "data_watermarks",
        "source_quota_accounts",
        "source_quota_ledger_entries",
    } <= tables
    assert {
        "trg_data_watermarks_protect_update",
        "trg_source_quota_accounts_protect_update",
        "trg_source_quota_ledger_entries_no_update",
        "trg_source_quota_ledger_entries_no_delete",
    } <= triggers
    engine = sa.create_engine(f"sqlite:///{database_path}")
    inspector = sa.inspect(engine)
    try:
        for table_name in (
            "data_watermarks",
            "source_quota_accounts",
            "source_quota_ledger_entries",
        ):
            metadata_table = next(
                table
                for table in DataPlatformBase.metadata.tables.values()
                if table.name == table_name
            )
            actual_columns = inspector.get_columns(table_name)
            assert tuple(item["name"] for item in actual_columns) == tuple(
                metadata_table.columns.keys()
            )
            assert {item["name"]: bool(item["nullable"]) for item in actual_columns} == {
                column.name: column.nullable for column in metadata_table.columns
            }
            assert {
                str(item["name"]): tuple(item["column_names"])
                for item in inspector.get_unique_constraints(table_name)
            } == {
                str(constraint.name): tuple(column.name for column in constraint.columns)
                for constraint in metadata_table.constraints
                if isinstance(constraint, sa.UniqueConstraint)
            }
            assert {
                str(item["name"]): (
                    tuple(item["constrained_columns"]),
                    str(item["referred_table"]),
                    tuple(item["referred_columns"]),
                )
                for item in inspector.get_foreign_keys(table_name)
            } == {
                str(constraint.name): (
                    tuple(element.parent.name for element in constraint.elements),
                    constraint.elements[0].column.table.name,
                    tuple(element.column.name for element in constraint.elements),
                )
                for constraint in metadata_table.foreign_key_constraints
            }
            assert {
                str(item["name"]): (
                    tuple(item["column_names"]),
                    bool(item["unique"]),
                )
                for item in inspector.get_indexes(table_name)
                if "duplicates_constraint" not in item
            } == {
                str(index.name): (
                    tuple(column.name for column in index.columns),
                    index.unique,
                )
                for index in metadata_table.indexes
            }
    finally:
        engine.dispose()

    downgrade = alembic("downgrade", "20260729_0108")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    with sqlite3.connect(database_path) as connection:
        tables_after = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert (
        not {
            "data_watermarks",
            "source_quota_accounts",
            "source_quota_ledger_entries",
        }
        & tables_after
    )
    reupgrade = alembic("upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr
