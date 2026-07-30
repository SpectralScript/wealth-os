"""数据 Run 的 durable DAG、outbox 投递和通用 TaskRun dispatcher。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from time import monotonic
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID, uuid5

from app.application.data.commands.planning import (
    PartitionPlanningError,
    RunPartitionPlanner,
)
from app.application.data.commands.task_execution import (
    ClaimTaskRequest,
    FinishTaskAttemptRequest,
    TaskAttemptResult,
    TaskClaim,
    TaskExecutionCoordinator,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    DataOutboxEvent,
    DataTaskKind,
    DataTaskRun,
    ExecutionAttemptStatus,
    OutboxEventStatus,
    RunErrorCode,
    RunPartition,
    RunTarget,
    TaskKey,
    TaskStatus,
)
from app.domain.data.configuration import freeze_non_secret_json


class WorkflowExecutionError(RuntimeError):
    """durable workflow 的稳定应用错误。"""


class RunTaskGraphError(WorkflowExecutionError):
    """Run 冻结上下文无法形成确定性 TaskRun DAG。"""


class TaskOperationNotRegisteredError(WorkflowExecutionError):
    """TaskKind 没有受控执行 handler。"""


class TaskOperationFailure(WorkflowExecutionError):
    """handler 主动返回的安全、结构化执行失败。"""

    def __init__(
        self,
        error_code: RunErrorCode,
        message: str,
    ) -> None:
        if not isinstance(error_code, RunErrorCode):
            raise TypeError("error_code 必须是 RunErrorCode。")
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            raise ValueError("TaskOperationFailure message 必须是非空安全短消息。")
        super().__init__(message.strip())
        self.error_code = error_code


class OutboxDeliveryError(WorkflowExecutionError):
    """outbox 无法可靠交给目标 transport。"""


@dataclass(frozen=True, slots=True)
class RunTaskGraphResult:
    tasks: tuple[DataTaskRun, ...]
    reused: bool


class RunTaskGraphBuilder:
    """按冻结 RunTarget 和 RunPartition 生成确定性、幂等的 TaskRun DAG。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def expand(
        self,
        run_id: str,
        *,
        observed_at: datetime | None = None,
    ) -> RunTaskGraphResult:
        now = _aware(observed_at or self._clock())
        with self._unit_of_work_factory() as unit_of_work:
            run = unit_of_work.data_runs.get(run_id)
            if run is None:
                raise RunTaskGraphError("DataRun 不存在。")
            partitions = tuple(unit_of_work.run_partitions.list_for_run(run.id))
            if not partitions and run.run_target is not RunTarget.PUBLISH_EXISTING:
                raise RunTaskGraphError("DataRun 尚未形成可执行 RunPartition。")
            existing = tuple(unit_of_work.data_task_runs.list_for_run(run.id))
            plan_task = next(
                (
                    task
                    for task in existing
                    if task.task_kind is DataTaskKind.PLAN_PARTITIONS
                ),
                None,
            )
            if plan_task is None:
                raise RunTaskGraphError("DataRun 缺少 plan_partitions TaskRun。")
            expected = self._build_tasks(
                run_id=run.id,
                run_target=run.run_target,
                frozen_input_refs=run.frozen_input_refs,
                partitions=partitions,
                plan_task=plan_task,
                created_at=now,
            )
            non_plan = tuple(
                task
                for task in existing
                if task.task_kind is not DataTaskKind.PLAN_PARTITIONS
            )
            if non_plan:
                self._validate_existing(non_plan, expected)
                return RunTaskGraphResult(tasks=non_plan, reused=True)
            unit_of_work.data_task_runs.add_many(expected)
            unit_of_work.commit()
            return RunTaskGraphResult(tasks=expected, reused=False)

    @staticmethod
    def _build_tasks(
        *,
        run_id: str,
        run_target: RunTarget,
        frozen_input_refs: tuple[str, ...],
        partitions: tuple[RunPartition, ...],
        plan_task: DataTaskRun,
        created_at: datetime,
    ) -> tuple[DataTaskRun, ...]:
        tasks: list[DataTaskRun] = []
        sequence = plan_task.sequence
        plan_key = plan_task.task_key

        def add(
            *,
            key: TaskKey,
            kind: DataTaskKind,
            dependencies: tuple[TaskKey, ...],
            run_partition_id: str | None,
            input_refs: tuple[str, ...] = (),
        ) -> TaskKey:
            nonlocal sequence
            sequence += 1
            tasks.append(
                DataTaskRun(
                    id=str(uuid5(UUID(run_id), key.value)),
                    run_id=run_id,
                    run_partition_id=run_partition_id,
                    task_key=key,
                    task_kind=kind,
                    sequence=sequence,
                    idempotency_key=f"run:{run_id}:task:{key.value}",
                    dependency_keys=dependencies,
                    input_refs=input_refs,
                    output_refs=(),
                    checkpoint=None,
                    status=TaskStatus.PENDING,
                    error_code=None,
                    error_message=None,
                    created_at=created_at,
                    started_at=None,
                    finished_at=None,
                    next_retry_at=None,
                    lock_version=1,
                )
            )
            return key

        canonical_keys: list[TaskKey] = []
        for partition in sorted(
            partitions,
            key=lambda item: item.logical_partition_key,
        ):
            digest = str(partition.partition_key_hash).removeprefix("sha256:")[:16]

            def partition_key(stage: str, *, _digest: str = digest) -> TaskKey:
                return TaskKey(f"p_{_digest}_{stage}")

            if run_target in {RunTarget.END_TO_END, RunTarget.EXTRACT_ONLY}:
                extract = add(
                    key=partition_key("extract_raw"),
                    kind=DataTaskKind.EXTRACT_RAW,
                    dependencies=(plan_key,),
                    run_partition_id=partition.id,
                )
                commit_raw = add(
                    key=partition_key("commit_raw"),
                    kind=DataTaskKind.COMMIT_RAW,
                    dependencies=(extract,),
                    run_partition_id=partition.id,
                )
                if run_target is RunTarget.EXTRACT_ONLY:
                    continue
                first_materialization_dependency = commit_raw
            else:
                first_materialization_dependency = plan_key

            if run_target in {RunTarget.END_TO_END, RunTarget.MATERIALIZE_ONLY}:
                transform = add(
                    key=partition_key("transform"),
                    kind=DataTaskKind.TRANSFORM,
                    dependencies=(first_materialization_dependency,),
                    run_partition_id=partition.id,
                    input_refs=(
                        frozen_input_refs
                        if run_target is RunTarget.MATERIALIZE_ONLY
                        else ()
                    ),
                )
                canonical = add(
                    key=partition_key("commit_canonical"),
                    kind=DataTaskKind.COMMIT_CANONICAL,
                    dependencies=(transform,),
                    run_partition_id=partition.id,
                )
                canonical_keys.append(canonical)

        if run_target in {RunTarget.END_TO_END, RunTarget.MATERIALIZE_ONLY}:
            if not canonical_keys:
                raise RunTaskGraphError("物化运行至少需要一个 canonical 分区任务。")
            finalize = add(
                key=TaskKey("run_asset_checks"),
                kind=DataTaskKind.RUN_ASSET_CHECKS,
                dependencies=tuple(canonical_keys),
                run_partition_id=None,
            )
            if run_target is RunTarget.MATERIALIZE_ONLY:
                return tuple(tasks)
            snapshot = add(
                key=TaskKey("assemble_snapshot"),
                kind=DataTaskKind.ASSEMBLE_SNAPSHOT,
                dependencies=(finalize,),
                run_partition_id=None,
            )
            publish = add(
                key=TaskKey("publish_asset_release"),
                kind=DataTaskKind.PUBLISH_ASSET_RELEASE,
                dependencies=(snapshot,),
                run_partition_id=None,
            )
            add(
                key=TaskKey("advance_watermark"),
                kind=DataTaskKind.ADVANCE_WATERMARK,
                dependencies=(publish,),
                run_partition_id=None,
            )
        elif run_target is RunTarget.CHECK_ONLY:
            add(
                key=TaskKey("run_asset_checks"),
                kind=DataTaskKind.RUN_ASSET_CHECKS,
                dependencies=(plan_key,),
                run_partition_id=None,
                input_refs=frozen_input_refs,
            )
        elif run_target is RunTarget.PUBLISH_EXISTING:
            publish = add(
                key=TaskKey("publish_asset_release"),
                kind=DataTaskKind.PUBLISH_ASSET_RELEASE,
                dependencies=(plan_key,),
                run_partition_id=None,
                input_refs=frozen_input_refs,
            )
            add(
                key=TaskKey("advance_watermark"),
                kind=DataTaskKind.ADVANCE_WATERMARK,
                dependencies=(publish,),
                run_partition_id=None,
            )
        elif run_target is not RunTarget.EXTRACT_ONLY:
            raise RunTaskGraphError(f"不支持的 RunTarget：{run_target.value}。")
        return tuple(tasks)

    @staticmethod
    def _validate_existing(
        actual: tuple[DataTaskRun, ...],
        expected: tuple[DataTaskRun, ...],
    ) -> None:
        actual_shape = {
            (
                item.task_key,
                item.task_kind,
                item.run_partition_id,
                item.dependency_keys,
                item.input_refs,
            )
            for item in actual
        }
        expected_shape = {
            (
                item.task_key,
                item.task_kind,
                item.run_partition_id,
                item.dependency_keys,
                item.input_refs,
            )
            for item in expected
        }
        if actual_shape != expected_shape:
            raise RunTaskGraphError("已持久化 TaskRun DAG 与冻结 RunTarget 不一致。")


@dataclass(frozen=True, slots=True)
class TaskOperationResult:
    output_refs: tuple[str, ...] = ()
    resource_usage: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "output_refs", tuple(self.output_refs))
        object.__setattr__(
            self,
            "resource_usage",
            freeze_non_secret_json(
                self.resource_usage,
                field="task_operation.resource_usage",
            ),
        )


@dataclass(frozen=True, slots=True)
class TaskOperationContext:
    claim: TaskClaim
    heartbeat: Callable[[], TaskAttemptResult]


@runtime_checkable
class TaskOperationHandler(Protocol):
    def execute(self, context: TaskOperationContext) -> TaskOperationResult: ...


class TaskOperationRegistry:
    """显式 TaskKind allowlist，不动态 import handler。"""

    def __init__(self, handlers: Mapping[DataTaskKind, TaskOperationHandler]) -> None:
        values = dict(handlers)
        for kind, handler in values.items():
            if not isinstance(kind, DataTaskKind):
                raise TypeError("TaskOperationRegistry key 必须是 DataTaskKind。")
            if not isinstance(handler, TaskOperationHandler):
                raise TypeError(f"{kind.value} handler 未实现 TaskOperationHandler。")
        self._handlers = MappingProxyType(values)

    def resolve(self, kind: DataTaskKind) -> TaskOperationHandler:
        handler = self._handlers.get(kind)
        if handler is None:
            raise TaskOperationNotRegisteredError(
                f"未注册 TaskKind handler：{kind.value}。"
            )
        return handler

    @property
    def registered_kinds(self) -> frozenset[DataTaskKind]:
        return frozenset(self._handlers)


@runtime_checkable
class DataPlaneTaskExecutor(Protocol):
    """数据面执行端口；实现不得绕过 TaskRun/Attempt 状态协调器。"""

    def execute(
        self,
        task_kind: DataTaskKind,
        context: TaskOperationContext,
    ) -> TaskOperationResult: ...


class DataPlaneTaskHandler:
    """把每一种非规划 TaskKind 显式绑定到统一数据面执行端口。"""

    def __init__(
        self,
        task_kind: DataTaskKind,
        executor: DataPlaneTaskExecutor,
    ) -> None:
        if task_kind is DataTaskKind.PLAN_PARTITIONS:
            raise ValueError("plan_partitions 必须使用 RunPlanningTaskHandler。")
        if not isinstance(executor, DataPlaneTaskExecutor):
            raise TypeError("executor 必须实现 DataPlaneTaskExecutor。")
        self._task_kind = task_kind
        self._executor = executor

    def execute(self, context: TaskOperationContext) -> TaskOperationResult:
        if context.claim.task.task_kind is not self._task_kind:
            raise TaskOperationFailure(
                RunErrorCode.INTERNAL_ERROR,
                "TaskKind 与已绑定 handler 不一致。",
            )
        return self._executor.execute(self._task_kind, context)


def build_task_operation_registry(
    *,
    planning_handler: RunPlanningTaskHandler,
    data_plane_executor: DataPlaneTaskExecutor,
) -> TaskOperationRegistry:
    handlers: dict[DataTaskKind, TaskOperationHandler] = {
        DataTaskKind.PLAN_PARTITIONS: planning_handler,
    }
    handlers.update(
        {
            kind: DataPlaneTaskHandler(kind, data_plane_executor)
            for kind in DataTaskKind
            if kind is not DataTaskKind.PLAN_PARTITIONS
        }
    )
    return TaskOperationRegistry(handlers)


class RunPlanningTaskHandler:
    def __init__(
        self,
        planner: RunPartitionPlanner,
        graph_builder: RunTaskGraphBuilder,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._planner = planner
        self._graph_builder = graph_builder
        self._clock = clock or (lambda: datetime.now(UTC))

    def execute(self, context: TaskOperationContext) -> TaskOperationResult:
        now = _aware(self._clock())
        try:
            planning = self._planner.plan(
                context.claim.run.id,
                observed_at=now,
            )
        except PartitionPlanningError as exc:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                str(exc),
            ) from exc
        if planning.waiting_quota:
            raise TaskOperationFailure(
                RunErrorCode.QUOTA_EXHAUSTED,
                "来源配额暂不可用，任务将按重试政策恢复。",
            )
        graph = self._graph_builder.expand(
            context.claim.run.id,
            observed_at=now,
        )
        return TaskOperationResult(
            output_refs=(
                *(f"run-partition:{item.id}" for item in planning.partitions),
                *(f"task-run:{item.id}" for item in graph.tasks),
            ),
            resource_usage={
                "partition_count": len(planning.partitions),
                "task_count": len(graph.tasks),
                "graph_reused": graph.reused,
            },
        )


@dataclass(frozen=True, slots=True)
class TaskDispatchResult:
    claimed: bool
    result: TaskAttemptResult | None


class DataTaskDispatcher:
    """领取一个 TaskRun，调用受控 handler，并把结果交回唯一状态协调器。"""

    def __init__(
        self,
        coordinator: TaskExecutionCoordinator,
        registry: TaskOperationRegistry,
        *,
        queue_name: str,
        worker_id: str,
        lease_seconds: int = 900,
        clock: Callable[[], datetime] | None = None,
        monotonic_clock: Callable[[], float] = monotonic,
    ) -> None:
        self._coordinator = coordinator
        self._registry = registry
        self._queue_name = queue_name
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._clock = clock or (lambda: datetime.now(UTC))
        self._monotonic = monotonic_clock

    def run_once(self) -> TaskDispatchResult:
        claim = self._coordinator.claim_ready_task(
            ClaimTaskRequest(
                queue_name=self._queue_name,
                worker_id=self._worker_id,
                lease_seconds=self._lease_seconds,
            ),
            observed_at=_aware(self._clock()),
        )
        if claim is None:
            return TaskDispatchResult(claimed=False, result=None)
        started_at = _aware(self._clock())
        self._coordinator.start_attempt(
            claim.attempt.id,
            claim.lease_token,
            observed_at=started_at,
        )
        started = self._monotonic()

        def heartbeat() -> TaskAttemptResult:
            return self._coordinator.heartbeat_attempt(
                claim.attempt.id,
                claim.lease_token,
                lease_seconds=self._lease_seconds,
                observed_at=_aware(self._clock()),
            )

        try:
            handler = self._registry.resolve(claim.task.task_kind)
            operation = handler.execute(
                TaskOperationContext(
                    claim=claim,
                    heartbeat=heartbeat,
                )
            )
        except TaskOperationFailure as exc:
            result = self._coordinator.finish_attempt(
                FinishTaskAttemptRequest(
                    attempt_id=claim.attempt.id,
                    lease_token=claim.lease_token,
                    outcome=ExecutionAttemptStatus.FAILED,
                    error_code=exc.error_code,
                    error_message=str(exc),
                    resource_usage={
                        "duration_ms": _duration_ms(self._monotonic() - started),
                    },
                ),
                observed_at=_aware(self._clock()),
            )
            return TaskDispatchResult(claimed=True, result=result)
        except Exception:
            result = self._coordinator.finish_attempt(
                FinishTaskAttemptRequest(
                    attempt_id=claim.attempt.id,
                    lease_token=claim.lease_token,
                    outcome=ExecutionAttemptStatus.FAILED,
                    error_code=RunErrorCode.INTERNAL_ERROR,
                    error_message="Task handler 发生未分类内部错误。",
                    resource_usage={
                        "duration_ms": _duration_ms(self._monotonic() - started),
                    },
                ),
                observed_at=_aware(self._clock()),
            )
            return TaskDispatchResult(claimed=True, result=result)
        usage = dict(operation.resource_usage)
        usage.setdefault("duration_ms", _duration_ms(self._monotonic() - started))
        result = self._coordinator.finish_attempt(
            FinishTaskAttemptRequest(
                attempt_id=claim.attempt.id,
                lease_token=claim.lease_token,
                outcome=ExecutionAttemptStatus.SUCCEEDED,
                output_refs=operation.output_refs,
                resource_usage=usage,
            ),
            observed_at=_aware(self._clock()),
        )
        return TaskDispatchResult(claimed=True, result=result)

    def drain(self, *, limit: int = 100) -> int:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        executed = 0
        for _ in range(limit):
            result = self.run_once()
            if not result.claimed:
                break
            executed += 1
        return executed


@runtime_checkable
class OutboxDeliveryPort(Protocol):
    def deliver(self, event: DataOutboxEvent) -> None: ...


@dataclass(frozen=True, slots=True)
class OutboxPublishResult:
    inspected: int
    published: int
    retried: int
    dead_lettered: int
    concurrent_skips: int


class DataOutboxPublisher:
    """先 CAS 领取，再投递，最后标记 published；失败只重试 delivery 状态。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        delivery: OutboxDeliveryPort,
        *,
        publisher_id: str,
        claim_seconds: int = 60,
        max_attempts: int = 10,
        retry_delay: timedelta = timedelta(seconds=30),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(delivery, OutboxDeliveryPort):
            raise TypeError("delivery 必须实现 OutboxDeliveryPort。")
        self._unit_of_work_factory = unit_of_work_factory
        self._delivery = delivery
        self._publisher_id = publisher_id
        self._claim_seconds = claim_seconds
        self._max_attempts = max_attempts
        self._retry_delay = retry_delay
        self._clock = clock or (lambda: datetime.now(UTC))

    def publish_available(self, *, limit: int = 100) -> OutboxPublishResult:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        now = _aware(self._clock())
        concurrent_skips = self._reclaim_expired(now=now, limit=limit)
        with self._unit_of_work_factory() as unit_of_work:
            event_ids = tuple(
                event.id
                for event in unit_of_work.outbox_events.list_available(
                    available_at=now,
                    limit=limit,
                )
            )
        published = retried = dead_lettered = 0
        for event_id in event_ids:
            claimed = self._claim(event_id, claimed_at=now)
            if claimed is None:
                concurrent_skips += 1
                continue
            try:
                self._delivery.deliver(claimed)
            except Exception:
                if claimed.attempt_count >= self._max_attempts:
                    if self._finish_delivery(
                        claimed.id,
                        dead_letter=True,
                        observed_at=_aware(self._clock()),
                    ):
                        dead_lettered += 1
                    else:
                        concurrent_skips += 1
                elif self._finish_delivery(
                    claimed.id,
                    dead_letter=False,
                    observed_at=_aware(self._clock()),
                ):
                    retried += 1
                else:
                    concurrent_skips += 1
                continue
            if self._mark_published(
                claimed.id,
                observed_at=_aware(self._clock()),
            ):
                published += 1
            else:
                concurrent_skips += 1
        return OutboxPublishResult(
            inspected=len(event_ids),
            published=published,
            retried=retried,
            dead_lettered=dead_lettered,
            concurrent_skips=concurrent_skips,
        )

    def _claim(
        self,
        event_id: str,
        *,
        claimed_at: datetime,
    ) -> DataOutboxEvent | None:
        with self._unit_of_work_factory() as unit_of_work:
            event = unit_of_work.outbox_events.get(event_id)
            if (
                event is None
                or event.status is not OutboxEventStatus.PENDING
                or event.available_at > claimed_at
            ):
                return None
            claimed = event.claim(
                claimed_by=self._publisher_id,
                claimed_at=claimed_at,
                claim_expires_at=claimed_at + timedelta(seconds=self._claim_seconds),
            )
            if not unit_of_work.outbox_events.update_delivery(
                claimed,
                expected_lock_version=event.lock_version,
            ):
                return None
            unit_of_work.commit()
            return claimed

    def _mark_published(
        self,
        event_id: str,
        *,
        observed_at: datetime,
    ) -> bool:
        with self._unit_of_work_factory() as unit_of_work:
            event = unit_of_work.outbox_events.get(event_id)
            if (
                event is None
                or event.status is not OutboxEventStatus.PUBLISHING
                or event.claimed_by != self._publisher_id
            ):
                return False
            published = event.mark_published(published_at=observed_at)
            changed = unit_of_work.outbox_events.update_delivery(
                published,
                expected_lock_version=event.lock_version,
            )
            if changed:
                unit_of_work.commit()
            return changed

    def _finish_delivery(
        self,
        event_id: str,
        *,
        dead_letter: bool,
        observed_at: datetime,
    ) -> bool:
        with self._unit_of_work_factory() as unit_of_work:
            event = unit_of_work.outbox_events.get(event_id)
            if (
                event is None
                or event.status is not OutboxEventStatus.PUBLISHING
                or event.claimed_by != self._publisher_id
            ):
                return False
            updated = (
                event.mark_dead_letter(error_code="delivery_failed")
                if dead_letter
                else event.release_for_retry(
                    available_at=observed_at + self._retry_delay,
                    error_code="delivery_failed",
                )
            )
            changed = unit_of_work.outbox_events.update_delivery(
                updated,
                expected_lock_version=event.lock_version,
            )
            if changed:
                unit_of_work.commit()
            return changed

    def _reclaim_expired(self, *, now: datetime, limit: int) -> int:
        with self._unit_of_work_factory() as unit_of_work:
            event_ids = tuple(
                event.id
                for event in unit_of_work.outbox_events.list_expired_claims(
                    expired_at=now,
                    limit=limit,
                )
            )
        concurrent_skips = 0
        for event_id in event_ids:
            with self._unit_of_work_factory() as unit_of_work:
                event = unit_of_work.outbox_events.get(event_id)
                if (
                    event is None
                    or event.status is not OutboxEventStatus.PUBLISHING
                    or event.claim_expires_at is None
                    or event.claim_expires_at > now
                ):
                    concurrent_skips += 1
                    continue
                updated = event.release_for_retry(
                    available_at=now,
                    error_code="claim_expired",
                )
                if not unit_of_work.outbox_events.update_delivery(
                    updated,
                    expected_lock_version=event.lock_version,
                ):
                    concurrent_skips += 1
                    continue
                unit_of_work.commit()
        return concurrent_skips


def _aware(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise WorkflowExecutionError("运行时钟必须带明确时区。")
    return value


def _duration_ms(value: float) -> int:
    return max(0, round(value * 1000))


__all__ = (
    "DataPlaneTaskExecutor",
    "DataPlaneTaskHandler",
    "DataOutboxPublisher",
    "DataTaskDispatcher",
    "OutboxDeliveryError",
    "OutboxDeliveryPort",
    "OutboxPublishResult",
    "RunPlanningTaskHandler",
    "RunTaskGraphBuilder",
    "RunTaskGraphError",
    "RunTaskGraphResult",
    "TaskDispatchResult",
    "TaskOperationContext",
    "TaskOperationFailure",
    "TaskOperationHandler",
    "TaskOperationNotRegisteredError",
    "TaskOperationRegistry",
    "TaskOperationResult",
    "WorkflowExecutionError",
    "build_task_operation_registry",
)
