"""数据平台 Worker/Scheduler 的唯一基础设施组合根。"""

from __future__ import annotations

import os
import socket
from collections.abc import Callable
from functools import lru_cache
from typing import cast

from app.application.data import (
    AutomationPolicyEvaluator,
    DataOutboxPublisher,
    DataPlaneTaskExecutor,
    DataPlatformUnitOfWorkFactory,
    DataTaskDispatcher,
    RunPartitionPlanner,
    RunPlanningTaskHandler,
    RunTaskGraphBuilder,
    SourceHealthService,
    StaticTaskQueueRouter,
    TaskExecutionCoordinator,
    TaskOperationContext,
    TaskOperationResult,
    build_task_operation_registry,
)
from app.core.config import get_settings
from app.db.session import engine
from app.domain.data import DataTaskKind
from app.infrastructure.data import (
    ObservedDataTaskDispatcher,
    SqlAlchemyDataPlatformUnitOfWork,
    build_production_data_plane_executor,
    create_data_platform_session_factory,
)
from app.infrastructure.data.builtin_source_catalog import ensure_supported_source_definitions
from app.infrastructure.data.production_runtime import (
    build_local_source_probe_gateway,
    build_production_source_probe_gateway,
    build_s3_data_object_backend,
)


class _DeferredDataPlaneTaskExecutor:
    """仅在领取到数据面任务后装配 production 运行时。"""

    def __init__(self, factory: Callable[[], DataPlaneTaskExecutor]) -> None:
        self._factory = factory
        self._executor: DataPlaneTaskExecutor | None = None

    def execute(
        self,
        task_kind: DataTaskKind,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        if self._executor is None:
            self._executor = self._factory()
        return self._executor.execute(task_kind, context)


@lru_cache
def data_platform_unit_of_work_factory() -> DataPlatformUnitOfWorkFactory:
    session_factory = create_data_platform_session_factory(
        engine,
        test_mode=engine.dialect.name == "sqlite",
    )
    return cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory),
    )


@lru_cache
def automation_evaluator() -> AutomationPolicyEvaluator:
    factory = data_platform_unit_of_work_factory()
    ensure_supported_source_definitions(factory)
    return AutomationPolicyEvaluator(factory)


@lru_cache
def source_health_service() -> SourceHealthService:
    settings = get_settings()
    factory = data_platform_unit_of_work_factory()
    ensure_supported_source_definitions(factory)
    gateway = (
        build_production_source_probe_gateway(
            settings=settings,
            unit_of_work_factory=factory,
            backend=build_s3_data_object_backend(settings),
        )
        if settings.environment == "production" or settings.artifact_storage_backend == "s3"
        else build_local_source_probe_gateway(
            settings=settings,
            unit_of_work_factory=factory,
        )
    )
    return SourceHealthService(factory, gateway)


def task_execution_coordinator() -> TaskExecutionCoordinator:
    return TaskExecutionCoordinator(
        data_platform_unit_of_work_factory(),
        queue_router=StaticTaskQueueRouter(
            default_queue=get_settings().celery_data_queue,
        ),
    )


def outbox_publisher() -> DataOutboxPublisher:
    from app.workers.data.delivery import CeleryDataRunQueuedDelivery
    from app.workers.data_celery_app import data_celery_app

    settings = get_settings()
    return DataOutboxPublisher(
        data_platform_unit_of_work_factory(),
        CeleryDataRunQueuedDelivery(
            data_celery_app,
            queue_name=settings.celery_data_queue,
        ),
        publisher_id="worker:data-outbox",
    )


@lru_cache
def task_dispatcher() -> DataTaskDispatcher:
    settings = get_settings()
    factory = data_platform_unit_of_work_factory()
    coordinator = task_execution_coordinator()
    registry = build_task_operation_registry(
        planning_handler=RunPlanningTaskHandler(
            RunPartitionPlanner(factory),
            RunTaskGraphBuilder(factory),
        ),
        data_plane_executor=_DeferredDataPlaneTaskExecutor(
            lambda: build_production_data_plane_executor(
                settings=settings,
                unit_of_work_factory=factory,
            )
        ),
    )
    return ObservedDataTaskDispatcher(
        coordinator,
        registry,
        unit_of_work_factory=factory,
        queue_name=settings.celery_data_queue,
        worker_id=f"data-worker:{socket.gethostname()}:{os.getpid()}",
        lease_seconds=min(settings.celery_task_time_limit_seconds + 60, 3600),
    )


__all__ = (
    "automation_evaluator",
    "data_platform_unit_of_work_factory",
    "outbox_publisher",
    "source_health_service",
    "task_dispatcher",
    "task_execution_coordinator",
)
