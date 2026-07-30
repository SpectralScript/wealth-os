from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from test_data_platform_run_creation import (
    NOW,
    _creator,
    _request,
    _seed_control_plane,
)

from app.application.data import (
    DataOutboxPublisher,
    DataTaskDispatcher,
    RunPartitionPlanner,
    RunPlanningTaskHandler,
    RunTaskGraphBuilder,
    StaticTaskQueueRouter,
    StaticTaskRetryPolicyProvider,
    TaskExecutionCoordinator,
    TaskOperationContext,
    TaskOperationFailure,
    TaskOperationRegistry,
    TaskOperationResult,
    TaskRetryPolicy,
)
from app.domain.data import (
    DataOutboxEvent,
    DataTaskKind,
    OutboxEventStatus,
    RunErrorCode,
    RunPartitionStatus,
    RunStatus,
    RunTarget,
    TaskStatus,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)


def _unit_of_work_factory(
    database_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(
        f"sqlite+pysqlite:///{database_path}",
        connect_args={"timeout": 10},
    )
    mapped = engine.execution_options(
        schema_translate_map={DATA_PLATFORM_SCHEMA: None}
    )
    DataPlatformBase.metadata.create_all(mapped)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    _seed_control_plane(factory)
    return factory


class _SuccessfulOperationHandler:
    def execute(self, context: TaskOperationContext) -> TaskOperationResult:
        return TaskOperationResult(
            output_refs=(f"task-output:{context.claim.task.task_key.value}",),
            resource_usage={"rows": 1},
        )


class _FailOnceOperationHandler:
    def __init__(self) -> None:
        self.failed_task_ids: set[str] = set()

    def execute(self, context: TaskOperationContext) -> TaskOperationResult:
        task_id = context.claim.task.id
        if task_id not in self.failed_task_ids:
            self.failed_task_ids.add(task_id)
            raise TaskOperationFailure(
                RunErrorCode.SOURCE_UNAVAILABLE,
                "DM-64 注入一次性 durable task 故障。",
            )
        return TaskOperationResult(
            output_refs=(f"recovered-output:{context.claim.task.task_key.value}",),
            resource_usage={"rows": 1, "recovered": True},
        )


class _RecordingDelivery:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.events: list[DataOutboxEvent] = []

    def deliver(self, event: DataOutboxEvent) -> None:
        self.events.append(event)
        if self.fail:
            raise RuntimeError("模拟 transport 故障")


def _coordinator(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    *,
    max_attempts: int = 1,
) -> TaskExecutionCoordinator:
    return TaskExecutionCoordinator(
        unit_of_work_factory,
        retry_policy_provider=StaticTaskRetryPolicyProvider(
            default=TaskRetryPolicy(
                max_attempts=max_attempts,
                initial_delay_seconds=0,
                max_delay_seconds=0,
            )
        ),
        queue_router=StaticTaskQueueRouter(default_queue="data"),
        clock=lambda: NOW + timedelta(minutes=1),
        id_factory=lambda: str(uuid4()),
        lease_token_factory=lambda: f"dm61-{uuid4()}-{uuid4()}",
    )


def test_dispatcher_executes_durable_dag_and_closes_run(
    tmp_path: Path,
) -> None:
    factory = _unit_of_work_factory(tmp_path / "dm61-workflow.db")
    created = _creator(factory).create(_request())
    graph_builder = RunTaskGraphBuilder(factory, clock=lambda: NOW + timedelta(minutes=1))
    handler = _SuccessfulOperationHandler()
    handlers = {kind: handler for kind in DataTaskKind}
    handlers[DataTaskKind.PLAN_PARTITIONS] = RunPlanningTaskHandler(
        RunPartitionPlanner(factory, clock=lambda: NOW + timedelta(minutes=1)),
        graph_builder,
        clock=lambda: NOW + timedelta(minutes=1),
    )
    dispatcher = DataTaskDispatcher(
        _coordinator(factory),
        TaskOperationRegistry(handlers),
        queue_name="data",
        worker_id="worker:dm61-e2e",
        clock=lambda: NOW + timedelta(minutes=1),
    )

    executed = dispatcher.drain(limit=100)

    with factory() as unit_of_work:
        run = unit_of_work.data_runs.get(created.run.id)
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(created.run.id))
        partitions = tuple(unit_of_work.run_partitions.list_for_run(created.run.id))
        attempts = tuple(
            attempt
            for task in tasks
            for attempt in unit_of_work.execution_attempts.list_for_task(task.id)
        )
    assert run is not None
    assert run.status is RunStatus.SUCCEEDED
    assert executed == len(tasks)
    assert len(tasks) > 1
    assert all(task.status is TaskStatus.SUCCEEDED for task in tasks)
    assert all(
        partition.status is RunPartitionStatus.SUCCEEDED
        for partition in partitions
    )
    assert len(attempts) == len(tasks)
    assert all(attempt.attempt_number == 1 for attempt in attempts)
    assert graph_builder.expand(created.run.id).reused is True


def test_outbox_publisher_marks_success_and_retries_transport_failure(
    tmp_path: Path,
) -> None:
    success_factory = _unit_of_work_factory(tmp_path / "dm61-outbox-success.db")
    success_run = _creator(success_factory).create(_request())
    delivery = _RecordingDelivery()
    publisher = DataOutboxPublisher(
        success_factory,
        delivery,
        publisher_id="publisher:dm61",
        clock=lambda: NOW,
    )

    published = publisher.publish_available()

    assert published.published == 1
    assert tuple(event.id for event in delivery.events) == (
        success_run.outbox_event.id,
    )
    with success_factory() as unit_of_work:
        event = unit_of_work.outbox_events.get(success_run.outbox_event.id)
    assert event is not None
    assert event.status is OutboxEventStatus.PUBLISHED
    assert event.attempt_count == 1

    retry_factory = _unit_of_work_factory(tmp_path / "dm61-outbox-retry.db")
    retry_run = _creator(retry_factory).create(
        _request(idempotency_key="console:dm61:retry")
    )
    failed = DataOutboxPublisher(
        retry_factory,
        _RecordingDelivery(fail=True),
        publisher_id="publisher:dm61",
        retry_delay=timedelta(seconds=30),
        clock=lambda: NOW,
    ).publish_available()

    assert failed.retried == 1
    with retry_factory() as unit_of_work:
        retried_event = unit_of_work.outbox_events.get(retry_run.outbox_event.id)
    assert retried_event is not None
    assert retried_event.status is OutboxEventStatus.PENDING
    assert retried_event.available_at == NOW + timedelta(seconds=30)
    assert retried_event.attempt_count == 1
    assert retried_event.last_error_code == "delivery_failed"


@pytest.mark.parametrize(
    ("target", "expected_kinds"),
    (
        (
            RunTarget.END_TO_END,
            {
                DataTaskKind.EXTRACT_RAW,
                DataTaskKind.COMMIT_RAW,
                DataTaskKind.TRANSFORM,
                DataTaskKind.COMMIT_CANONICAL,
                DataTaskKind.RUN_ASSET_CHECKS,
                DataTaskKind.ASSEMBLE_SNAPSHOT,
                DataTaskKind.PUBLISH_ASSET_RELEASE,
                DataTaskKind.ADVANCE_WATERMARK,
            },
        ),
        (
            RunTarget.EXTRACT_ONLY,
            {DataTaskKind.EXTRACT_RAW, DataTaskKind.COMMIT_RAW},
        ),
        (
            RunTarget.MATERIALIZE_ONLY,
            {
                DataTaskKind.TRANSFORM,
                DataTaskKind.COMMIT_CANONICAL,
                DataTaskKind.RUN_ASSET_CHECKS,
            },
        ),
        (RunTarget.CHECK_ONLY, {DataTaskKind.RUN_ASSET_CHECKS}),
        (
            RunTarget.PUBLISH_EXISTING,
            {
                DataTaskKind.PUBLISH_ASSET_RELEASE,
                DataTaskKind.ADVANCE_WATERMARK,
            },
        ),
    ),
)
def test_every_run_target_expands_to_an_idempotent_dag(
    tmp_path: Path,
    target: RunTarget,
    expected_kinds: set[DataTaskKind],
) -> None:
    factory = _unit_of_work_factory(tmp_path / f"dm61-{target.value}.db")
    created = _creator(factory).create(
        _request(
            run_target=target,
            idempotency_key=f"console:dm61:{target.value}",
            frozen_input_refs=(
                ("snapshot:fixture",)
                if target
                in {
                    RunTarget.MATERIALIZE_ONLY,
                    RunTarget.CHECK_ONLY,
                    RunTarget.PUBLISH_EXISTING,
                }
                else ()
            ),
        )
    )
    RunPartitionPlanner(factory, clock=lambda: NOW).plan(
        created.run.id,
        observed_at=NOW,
    )
    graph_builder = RunTaskGraphBuilder(factory, clock=lambda: NOW)

    first = graph_builder.expand(created.run.id, observed_at=NOW)
    second = graph_builder.expand(created.run.id, observed_at=NOW)

    assert {task.task_kind for task in first.tasks} == expected_kinds
    assert first.reused is False
    assert second.reused is True
    assert tuple(task.id for task in second.tasks) == tuple(
        task.id for task in first.tasks
    )


@pytest.mark.parametrize("target", tuple(RunTarget))
def test_every_run_target_dispatches_to_success(
    tmp_path: Path,
    target: RunTarget,
) -> None:
    factory = _unit_of_work_factory(tmp_path / f"dm64-success-{target.value}.db")
    created = _creator(factory).create(
        _request(
            run_target=target,
            idempotency_key=f"console:dm64:success:{target.value}",
            frozen_input_refs=(
                ("snapshot:fixture",)
                if target
                in {
                    RunTarget.MATERIALIZE_ONLY,
                    RunTarget.CHECK_ONLY,
                    RunTarget.PUBLISH_EXISTING,
                }
                else ()
            ),
        )
    )
    graph_builder = RunTaskGraphBuilder(factory, clock=lambda: NOW)
    handler = _SuccessfulOperationHandler()
    handlers = {kind: handler for kind in DataTaskKind}
    handlers[DataTaskKind.PLAN_PARTITIONS] = RunPlanningTaskHandler(
        RunPartitionPlanner(factory, clock=lambda: NOW),
        graph_builder,
        clock=lambda: NOW,
    )
    dispatcher = DataTaskDispatcher(
        _coordinator(factory),
        TaskOperationRegistry(handlers),
        queue_name="data",
        worker_id=f"worker:dm64:success:{target.value}",
        clock=lambda: NOW,
    )

    executed = dispatcher.drain(limit=100)

    with factory() as unit_of_work:
        run = unit_of_work.data_runs.get(created.run.id)
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(created.run.id))
    assert run is not None
    assert run.status is RunStatus.SUCCEEDED
    assert executed == len(tasks)
    assert all(task.status is TaskStatus.SUCCEEDED for task in tasks)


@pytest.mark.parametrize("target", tuple(RunTarget))
def test_every_run_target_recovers_each_durable_task_in_place(
    tmp_path: Path,
    target: RunTarget,
) -> None:
    factory = _unit_of_work_factory(tmp_path / f"dm64-recovery-{target.value}.db")
    created = _creator(factory).create(
        _request(
            run_target=target,
            idempotency_key=f"console:dm64:recovery:{target.value}",
            frozen_input_refs=(
                ("snapshot:fixture",)
                if target
                in {
                    RunTarget.MATERIALIZE_ONLY,
                    RunTarget.CHECK_ONLY,
                    RunTarget.PUBLISH_EXISTING,
                }
                else ()
            ),
        )
    )
    graph_builder = RunTaskGraphBuilder(factory, clock=lambda: NOW)
    fail_once = _FailOnceOperationHandler()
    handlers = {
        kind: fail_once
        for kind in DataTaskKind
        if kind is not DataTaskKind.PLAN_PARTITIONS
    }
    handlers[DataTaskKind.PLAN_PARTITIONS] = RunPlanningTaskHandler(
        RunPartitionPlanner(factory, clock=lambda: NOW),
        graph_builder,
        clock=lambda: NOW,
    )
    coordinator = _coordinator(factory, max_attempts=2)
    dispatcher = DataTaskDispatcher(
        coordinator,
        TaskOperationRegistry(handlers),
        queue_name="data",
        worker_id=f"worker:dm64:recovery:{target.value}",
        clock=lambda: NOW,
    )

    for _ in range(100):
        dispatcher.drain(limit=100)
        coordinator.release_due_retries(observed_at=NOW, limit=100)
        with factory() as unit_of_work:
            run = unit_of_work.data_runs.get(created.run.id)
        assert run is not None
        if run.status is RunStatus.SUCCEEDED:
            break
    else:
        pytest.fail(f"{target.value} 未能在故障恢复预算内完成。")

    with factory() as unit_of_work:
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(created.run.id))
        attempts_by_task = {
            task.id: tuple(unit_of_work.execution_attempts.list_for_task(task.id))
            for task in tasks
        }
    assert all(task.status is TaskStatus.SUCCEEDED for task in tasks)
    assert len(attempts_by_task[created.initial_task.id]) == 1
    for task in tasks:
        if task.id == created.initial_task.id:
            continue
        assert tuple(
            attempt.attempt_number for attempt in attempts_by_task[task.id]
        ) == (1, 2)
    assert len(fail_once.failed_task_ids) == len(tasks) - 1
