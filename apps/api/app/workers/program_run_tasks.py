"""复用平台 Celery Worker，风险运行只消费宿主 run_id。"""

import socket

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.program_runs.automation import automation_scheduler
from app.infrastructure.program_runs.isolation import DockerSandbox
from app.infrastructure.program_runs.preparation import PlatformExecutor
from app.infrastructure.program_runs.results import ManagedResults
from app.infrastructure.program_runs.worker import execute_run, reap_expired, relay
from app.workers.celery_app import celery_app
from app.workers.dispatcher import CeleryJobDispatcher


@celery_app.task(name="wealth_os.program_run.execute", acks_late=True)  # type: ignore[untyped-decorator]
def execute_program_run_task(run_id: str) -> None:
    settings = get_settings()
    if not settings.program_run_dispatch_enabled:
        return
    execute_run(
        SessionLocal,
        run_id,
        PlatformExecutor(settings.wealth_quant_runtime_root),
        worker=socket.gethostname(),
        results=ManagedResults(settings.program_run_result_root),
    )


@celery_app.task(name="wealth_os.program_run.maintain", acks_late=True)  # type: ignore[untyped-decorator]
def maintain_program_runs_task() -> None:
    if not get_settings().program_run_dispatch_enabled:
        return
    reap_expired(
        SessionLocal,
        cleanup=DockerSandbox().cleanup_run,
        results=ManagedResults(get_settings().program_run_result_root),
    )
    relay(SessionLocal, CeleryJobDispatcher().dispatch_program_run)


@celery_app.task(name="wealth_os.program_run.schedule", acks_late=True)  # type: ignore[untyped-decorator]
def schedule_program_runs_task() -> None:
    if get_settings().program_run_dispatch_enabled:
        automation_scheduler().tick()
