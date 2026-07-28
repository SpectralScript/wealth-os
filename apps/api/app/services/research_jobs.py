from __future__ import annotations

from dataclasses import dataclass

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.backtesting.python_runner import prepare_python_research_snapshot
from app.core.config import get_settings
from app.jobs.types import JobStatus, JobType
from app.models.job import JobRun
from app.sandbox.executor import SandboxExecutionError, execute_research_sandbox
from app.sandbox.protocol import SandboxResearchInput
from app.schemas.backtest import (
    PythonBacktestCreateRequest,
    PythonBacktestParameterScanRequest,
    PythonStrategyValidationRequest,
    PythonVectorizedParameterScanRequest,
    QlibWorkflowCreateRequest,
)
from app.services.factor_research_labels import attach_factor_forward_returns
from app.services.jobs import claim_job, complete_job, fail_job, update_job_progress
from app.services.research_runs import persist_research_run
from app.services.run_artifacts import persist_research_artifacts


@dataclass(frozen=True)
class ResearchExecutionResult:
    result: dict[str, object]
    request: SandboxResearchInput
    stdout_log: str
    stderr_log: str


def execute_research_job(db: Session, job_id: str) -> JobRun | None:
    job = claim_job(db, job_id)
    if job is None:
        db.commit()
        return None
    db.commit()
    db.refresh(job)
    claimed_attempt = job.attempt

    try:
        update_job_progress(db, job, progress=10, current_step="validate_input")
        db.commit()
        db.refresh(job)
        if job.status == JobStatus.CANCELLED.value:
            return job

        execution = _run_job(db, job)
        db.refresh(job)
        if job.status != JobStatus.RUNNING.value or job.attempt != claimed_attempt:
            return job
        update_job_progress(
            db,
            job,
            progress=90,
            current_step="persist_result",
        )
        enriched_result = attach_factor_forward_returns(
            db,
            request=execution.request,
            result=execution.result,
        )
        research_run = persist_research_run(
            db,
            job=job,
            request=execution.request,
            result=enriched_result,
            settings=get_settings(),
        )
        update_job_progress(
            db,
            job,
            progress=95,
            current_step="persist_artifacts",
        )
        persist_research_artifacts(
            db,
            research_run=research_run,
            job=job,
            request=execution.request,
            result=enriched_result,
            stdout_log=execution.stdout_log,
            stderr_log=execution.stderr_log,
            settings=get_settings(),
        )
        complete_job(
            db,
            job,
            result=enriched_result,
            domain_run_id=research_run.id,
        )
        db.commit()
        db.refresh(job)
        return job
    except (SoftTimeLimitExceeded, SQLAlchemyError):
        db.rollback()
        raise
    except (SyntaxError, ValueError) as exc:
        db.rollback()
        failed_job = db.get(JobRun, job_id)
        if failed_job is None:
            raise
        fail_job(
            db,
            failed_job,
            error_code="invalid_research_input",
            error_message=str(exc) or "研究任务输入无效。",
        )
        db.commit()
        return failed_job
    except SandboxExecutionError as exc:
        db.rollback()
        failed_job = db.get(JobRun, job_id)
        if failed_job is None:
            raise
        fail_job(
            db,
            failed_job,
            error_code=exc.code,
            error_message=str(exc),
            status=(JobStatus.TIMED_OUT if exc.code == "research_timeout" else JobStatus.FAILED),
        )
        db.commit()
        return failed_job
    except Exception as exc:
        db.rollback()
        failed_job = db.get(JobRun, job_id)
        if failed_job is None:
            raise
        fail_job(
            db,
            failed_job,
            error_code="research_execution_failed",
            error_message=str(exc) or "研究任务执行失败。",
        )
        db.commit()
        return failed_job


def _run_job(db: Session, job: JobRun) -> ResearchExecutionResult:
    payload: (
        PythonBacktestCreateRequest
        | PythonBacktestParameterScanRequest
        | PythonVectorizedParameterScanRequest
        | PythonStrategyValidationRequest
        | QlibWorkflowCreateRequest
    )
    if job.job_type == JobType.PYTHON_BACKTEST.value:
        payload = PythonBacktestCreateRequest.model_validate(job.payload)
    elif job.job_type == JobType.PYTHON_PARAMETER_SCAN.value:
        payload = PythonBacktestParameterScanRequest.model_validate(job.payload)
    elif job.job_type == JobType.PYTHON_VECTORIZED_SCAN.value:
        payload = PythonVectorizedParameterScanRequest.model_validate(job.payload)
    elif job.job_type == JobType.PYTHON_STRATEGY_VALIDATION.value:
        payload = PythonStrategyValidationRequest.model_validate(job.payload)
    elif job.job_type == JobType.QLIB_WORKFLOW.value:
        payload = QlibWorkflowCreateRequest.model_validate(job.payload)
    else:
        raise ValueError(f"不支持的研究任务类型：{job.job_type}")

    update_job_progress(db, job, progress=20, current_step="prepare_snapshot")
    db.commit()
    snapshot = prepare_python_research_snapshot(
        db,
        code=(payload.code if hasattr(payload, "code") else ""),
        market=payload.market,
        symbols=payload.symbols,
        start_date=payload.start_date,
        end_date=payload.end_date,
        data_items=payload.data_items,
        dataset_snapshot_id=(
            str(job.payload["dataset_snapshot_id"])
            if job.payload.get("dataset_snapshot_id")
            else None
        ),
        dataset_reference=(
            dict(job.payload["dataset_query_summary"])
            if isinstance(job.payload.get("dataset_query_summary"), dict)
            else None
        ),
        settings=get_settings(),
    )
    request = SandboxResearchInput.from_snapshot(
        job_type=JobType(job.job_type),
        payload=job.payload,
        snapshot=snapshot,
    )
    update_job_progress(db, job, progress=35, current_step="run_sandbox")
    db.commit()
    settings = get_settings()
    sandbox_execution = execute_research_sandbox(
        request,
        execution_id=job.id,
        backend=settings.research_sandbox_backend,
        timeout_seconds=settings.research_sandbox_timeout_seconds,
        cpu_seconds=settings.research_sandbox_cpu_seconds,
        memory_mb=settings.research_sandbox_memory_mb,
        input_limit_bytes=settings.research_sandbox_input_limit_bytes,
        output_limit_bytes=settings.research_sandbox_output_limit_bytes,
        gateway_url=settings.research_sandbox_gateway_url,
        gateway_token=settings.research_sandbox_gateway_token,
    )
    return ResearchExecutionResult(
        result=sandbox_execution.result,
        request=request,
        stdout_log=sandbox_execution.stdout_log,
        stderr_log=sandbox_execution.stderr_log,
    )
