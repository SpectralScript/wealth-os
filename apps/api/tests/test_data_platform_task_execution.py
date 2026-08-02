from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
import sqlalchemy as sa
from test_data_platform_run_creation import (
    NOW,
    _creator,
    _request,
    _seed_control_plane,
)
from test_data_platform_source_selection_models import ASSET_ID

from app.application.data import (
    ClaimTaskRequest,
    FinishTaskAttemptRequest,
    StaticTaskRetryPolicyProvider,
    TaskClaim,
    TaskExecutionCoordinator,
    TaskExecutionStateError,
    TaskLeaseExpiredError,
    TaskLeaseOwnershipError,
    TaskRetryPolicy,
)
from app.domain.data import (
    ExecutionAttemptStatus,
    RunErrorCode,
    RunStatus,
    TaskStatus,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.workers.data import DataTaskWorkerRuntime

API_ROOT = Path(__file__).resolve().parents[1]
CLAIM_AT = NOW + timedelta(minutes=1)
LEASE_TOKEN_ONE = "dm18-lease-token-one-000000000001"
LEASE_TOKEN_TWO = "dm18-lease-token-two-000000000002"


@pytest.fixture
def unit_of_work_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'task-execution.db'}",
        connect_args={"timeout": 10},
    )
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    mapped_engine = engine.execution_options(
        schema_translate_map={DATA_PLATFORM_SCHEMA: None}
    )
    DataPlatformBase.metadata.create_all(mapped_engine)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    _seed_control_plane(factory)
    _creator(factory).create(_request())
    return factory


def _attempt_ids() -> Iterator[str]:
    for number in range(1, 10):
        yield str(uuid5(NAMESPACE_URL, f"dm18:attempt:{number}"))


def _tokens() -> Iterator[str]:
    yield LEASE_TOKEN_ONE
    yield LEASE_TOKEN_TWO
    for number in range(3, 10):
        yield f"dm18-lease-token-{number:02d}-000000000000"


def _coordinator(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    *,
    retry_policy: TaskRetryPolicy | None = None,
) -> TaskExecutionCoordinator:
    attempt_ids = _attempt_ids()
    tokens = _tokens()
    return TaskExecutionCoordinator(
        unit_of_work_factory,
        retry_policy_provider=StaticTaskRetryPolicyProvider(
            default=retry_policy
            or TaskRetryPolicy(
                max_attempts=3,
                initial_delay_seconds=0,
                max_delay_seconds=0,
            )
        ),
        clock=lambda: CLAIM_AT,
        id_factory=lambda: next(attempt_ids),
        lease_token_factory=lambda: next(tokens),
    )


def _claim(
    coordinator: TaskExecutionCoordinator,
    *,
    worker: str = "worker:data-01",
) -> TaskClaim:
    claim = coordinator.claim_ready_task(
        ClaimTaskRequest(
            queue_name="data.default",
            worker_id=worker,
            lease_seconds=60,
        ),
        observed_at=CLAIM_AT,
    )
    assert claim is not None
    return claim


def test_worker_claim_start_heartbeat_and_success_are_token_guarded(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    coordinator = _coordinator(unit_of_work_factory)
    claim = _claim(coordinator)

    assert claim.task.status is TaskStatus.RUNNING
    assert claim.attempt.status is ExecutionAttemptStatus.CLAIMED
    assert claim.run.status is RunStatus.PLANNING
    assert claim.lease_token == LEASE_TOKEN_ONE
    assert LEASE_TOKEN_ONE not in repr(claim)
    assert LEASE_TOKEN_ONE not in str(claim.attempt.lease_token_hash)
    with pytest.raises(TaskLeaseOwnershipError, match="token 无效"):
        coordinator.start_attempt(
            claim.attempt.id,
            "wrong-lease-token-000000000000",
            observed_at=CLAIM_AT + timedelta(seconds=1),
        )

    started = coordinator.start_attempt(
        claim.attempt.id,
        claim.lease_token,
        observed_at=CLAIM_AT + timedelta(seconds=1),
    )
    heartbeat = coordinator.heartbeat_attempt(
        claim.attempt.id,
        claim.lease_token,
        lease_seconds=60,
        observed_at=CLAIM_AT + timedelta(seconds=20),
    )
    finished = coordinator.finish_attempt(
        FinishTaskAttemptRequest(
            attempt_id=claim.attempt.id,
            lease_token=claim.lease_token,
            outcome=ExecutionAttemptStatus.SUCCEEDED,
            output_refs=("task-output:plan-partitions",),
            resource_usage={"duration_ms": 30_000},
        ),
        observed_at=CLAIM_AT + timedelta(seconds=30),
    )
    repeated = coordinator.finish_attempt(
        FinishTaskAttemptRequest(
            attempt_id=claim.attempt.id,
            lease_token=claim.lease_token,
            outcome=ExecutionAttemptStatus.SUCCEEDED,
            output_refs=("task-output:plan-partitions",),
        ),
        observed_at=CLAIM_AT + timedelta(seconds=31),
    )

    assert started.attempt.status is ExecutionAttemptStatus.RUNNING
    assert heartbeat.attempt.heartbeat_at == CLAIM_AT + timedelta(seconds=20)
    assert heartbeat.attempt.lease_expires_at == CLAIM_AT + timedelta(seconds=80)
    assert finished.attempt.status is ExecutionAttemptStatus.SUCCEEDED
    assert finished.task.status is TaskStatus.SUCCEEDED
    assert finished.task.output_refs == ("task-output:plan-partitions",)
    assert not repeated.changed
    with unit_of_work_factory() as unit_of_work:
        attempts = unit_of_work.execution_attempts.list_for_task(claim.task.id)
    assert len(attempts) == 1


def test_retry_reuses_same_task_and_run_and_appends_attempt(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    coordinator = _coordinator(unit_of_work_factory)
    first = _claim(coordinator)
    coordinator.start_attempt(
        first.attempt.id,
        first.lease_token,
        observed_at=CLAIM_AT + timedelta(seconds=1),
    )
    failed = coordinator.finish_attempt(
        FinishTaskAttemptRequest(
            attempt_id=first.attempt.id,
            lease_token=first.lease_token,
            outcome=ExecutionAttemptStatus.FAILED,
            error_code=RunErrorCode.SOURCE_UNAVAILABLE,
            error_message="来源暂时不可用。",
        ),
        observed_at=CLAIM_AT + timedelta(seconds=2),
    )

    assert failed.task.status is TaskStatus.WAITING_RETRY
    assert coordinator.release_due_retries(
        observed_at=CLAIM_AT + timedelta(seconds=2)
    ) == 1
    second = coordinator.claim_ready_task(
        ClaimTaskRequest(
            queue_name="data.default",
            worker_id="worker:data-02",
            lease_seconds=60,
        ),
        observed_at=CLAIM_AT + timedelta(seconds=3),
    )
    assert second is not None
    assert second.task.id == first.task.id
    assert second.run.id == first.run.id
    assert second.attempt.attempt_number == 2
    assert second.attempt.id != first.attempt.id
    with unit_of_work_factory() as unit_of_work:
        attempts = unit_of_work.execution_attempts.list_for_task(first.task.id)
        runs = unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10)
    assert [attempt.attempt_number for attempt in attempts] == [1, 2]
    assert attempts[0].status is ExecutionAttemptStatus.FAILED
    assert len(runs) == 1


def test_lost_worker_is_expired_then_safely_reclaimed(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    coordinator = _coordinator(unit_of_work_factory)
    first = coordinator.claim_ready_task(
        ClaimTaskRequest(
            queue_name="data.default",
            worker_id="worker:lost",
            lease_seconds=15,
        ),
        observed_at=CLAIM_AT,
    )
    assert first is not None
    expired_at = CLAIM_AT + timedelta(seconds=16)

    recovery = coordinator.reclaim_expired(observed_at=expired_at)

    assert recovery.inspected == 1
    assert recovery.retried == 1
    assert recovery.failed == 0
    with pytest.raises(TaskLeaseExpiredError, match="lease 已到期"):
        coordinator.heartbeat_attempt(
            first.attempt.id,
            first.lease_token,
            observed_at=expired_at,
        )
    assert coordinator.release_due_retries(observed_at=expired_at) == 1
    second = coordinator.claim_ready_task(
        ClaimTaskRequest(
            queue_name="data.default",
            worker_id="worker:takeover",
            lease_seconds=15,
        ),
        observed_at=expired_at + timedelta(seconds=1),
    )
    assert second is not None
    assert second.task.id == first.task.id
    assert second.run.id == first.run.id
    assert second.attempt.attempt_number == 2
    with unit_of_work_factory() as unit_of_work:
        old_attempt = unit_of_work.execution_attempts.get(first.attempt.id)
    assert old_attempt is not None
    assert old_attempt.status is ExecutionAttemptStatus.LEASE_EXPIRED
    assert old_attempt.error_code is RunErrorCode.WORKER_LEASE_EXPIRED


def test_retry_exhaustion_fails_task_and_run_without_new_run(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    coordinator = _coordinator(
        unit_of_work_factory,
        retry_policy=TaskRetryPolicy(
            max_attempts=1,
            initial_delay_seconds=0,
            max_delay_seconds=0,
        ),
    )
    claim = _claim(coordinator)
    coordinator.start_attempt(
        claim.attempt.id,
        claim.lease_token,
        observed_at=CLAIM_AT + timedelta(seconds=1),
    )

    result = coordinator.finish_attempt(
        FinishTaskAttemptRequest(
            attempt_id=claim.attempt.id,
            lease_token=claim.lease_token,
            outcome=ExecutionAttemptStatus.TIMED_OUT,
        ),
        observed_at=CLAIM_AT + timedelta(seconds=2),
    )

    assert result.attempt.error_code is RunErrorCode.EXECUTION_TIMED_OUT
    assert result.task.status is TaskStatus.FAILED
    assert result.run.status is RunStatus.FAILED
    with unit_of_work_factory() as unit_of_work:
        runs = unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10)
    assert len(runs) == 1


def test_cancel_run_atomically_cancels_active_task_and_attempt(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    coordinator = _coordinator(unit_of_work_factory)
    claim = _claim(coordinator)
    coordinator.start_attempt(
        claim.attempt.id,
        claim.lease_token,
        observed_at=CLAIM_AT + timedelta(seconds=1),
    )

    cancelled = coordinator.cancel_run(
        claim.run.id,
        requested_by="user:data-operator",
        reason="用户终止本次数据运行。",
        observed_at=CLAIM_AT + timedelta(seconds=2),
    )
    repeated = coordinator.cancel_run(
        claim.run.id,
        requested_by="user:data-operator",
        reason="用户终止本次数据运行。",
        observed_at=CLAIM_AT + timedelta(seconds=3),
    )

    assert cancelled.run.status is RunStatus.CANCELLED
    assert cancelled.tasks[0].status is TaskStatus.CANCELLED
    assert cancelled.attempts[0].status is ExecutionAttemptStatus.CANCELLED
    assert not repeated.changed
    with pytest.raises(TaskExecutionStateError, match="不同终态"):
        coordinator.finish_attempt(
            FinishTaskAttemptRequest(
                attempt_id=claim.attempt.id,
                lease_token=claim.lease_token,
                outcome=ExecutionAttemptStatus.SUCCEEDED,
            ),
            observed_at=CLAIM_AT + timedelta(seconds=4),
        )


def test_only_one_worker_claims_the_ready_task(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    barrier = threading.Barrier(2)
    coordinators = (
        _coordinator(unit_of_work_factory),
        _coordinator(unit_of_work_factory),
    )

    def compete(
        item: tuple[int, TaskExecutionCoordinator],
    ) -> TaskClaim | None:
        number, coordinator = item
        barrier.wait(timeout=10)
        return coordinator.claim_ready_task(
            ClaimTaskRequest(
                queue_name="data.default",
                worker_id=f"worker:competitor-{number}",
                lease_seconds=60,
            ),
            observed_at=CLAIM_AT,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        claims = tuple(executor.map(compete, enumerate(coordinators, start=1)))

    winners = tuple(claim for claim in claims if claim is not None)
    assert len(winners) == 1
    with unit_of_work_factory() as unit_of_work:
        attempts = unit_of_work.execution_attempts.list_for_task(winners[0].task.id)
    assert len(attempts) == 1


def test_worker_runtime_has_no_orm_boundary_and_only_delegates_commands() -> None:
    source = (
        API_ROOT / "app/workers/data/runtime.py"
    ).read_text(encoding="utf-8")

    assert "app.infrastructure" not in source
    assert "sqlalchemy" not in source
    assert "_active_session" not in source
    assert "TaskExecutionCoordinator" in source
    assert {
        "claim",
        "start",
        "heartbeat",
        "finish",
    } <= set(DataTaskWorkerRuntime.__dict__)


def test_migration_adds_claim_retry_expiry_indexes_and_lease_guard(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "task-execution-migration.sqlite"
    environment = os.environ.copy()
    environment["APP_ENV"] = "test"
    environment["DATABASE_URL"] = f"sqlite:///{database_path}"
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    migrated_engine = sa.create_engine(f"sqlite+pysqlite:///{database_path}")
    session_factory = create_data_platform_session_factory(
        migrated_engine,
        test_mode=True,
    )

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    _seed_control_plane(factory)
    _creator(factory).create(_request())
    claim = _claim(_coordinator(factory))
    migrated_engine.dispose()

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            )
        }
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        with pytest.raises(
            sqlite3.IntegrityError,
            match="lease_expires_at 必须严格前进",
        ):
            connection.execute(
                """
                UPDATE data_execution_attempts
                SET heartbeat_at = ?, lease_expires_at = lease_expires_at
                WHERE id = ?
                """,
                (
                    (CLAIM_AT + timedelta(seconds=1)).isoformat(),
                    claim.attempt.id,
                ),
            )

    assert revision == ("20260801_0115",)
    assert {
        "ix_data_task_runs_claimable",
        "ix_data_task_runs_retry_due",
        "ix_data_execution_attempts_expired",
    } <= indexes
    assert "trg_data_execution_attempts_lease_extension" in triggers


def test_postgresql_workers_compete_and_lost_lease_is_recoverable() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith(
        "postgresql"
    ):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证 Worker 真实竞争与接管。")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        check=False,
        text=True,
    )
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    session_factory = create_data_platform_session_factory(engine)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    try:
        _seed_control_plane(factory)
        _creator(factory).create(_request())
        barrier = threading.Barrier(2)
        coordinators = (
            TaskExecutionCoordinator(factory),
            TaskExecutionCoordinator(factory),
        )

        def compete(
            item: tuple[int, TaskExecutionCoordinator],
        ) -> TaskClaim | None:
            number, coordinator = item
            barrier.wait(timeout=10)
            return coordinator.claim_ready_task(
                ClaimTaskRequest(
                    queue_name="data.default",
                    worker_id=f"worker:postgres-{number}",
                    lease_seconds=15,
                ),
                observed_at=CLAIM_AT,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            claims = tuple(
                executor.map(compete, enumerate(coordinators, start=1))
            )
        winners = tuple(claim for claim in claims if claim is not None)
        assert len(winners) == 1
        recovery = coordinators[0].reclaim_expired(
            observed_at=CLAIM_AT + timedelta(seconds=16)
        )
        assert recovery.retried == 1
        with factory() as unit_of_work:
            attempts = unit_of_work.execution_attempts.list_for_task(
                winners[0].task.id
            )
        assert len(attempts) == 1
        assert attempts[0].status is ExecutionAttemptStatus.LEASE_EXPIRED
    finally:
        engine.dispose()
