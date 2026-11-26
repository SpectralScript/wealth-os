"""沿用原 ProgramRun 的授权约束和公开结果读取交付固定引用。"""

from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionNotFoundError, query_execution
from app.application.research_projects import ResearchResultUnavailable
from app.core.config import get_settings
from app.domain.research_projects import QUANT_OPERATIONS, ResearchResultIdentity
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
)
from app.infrastructure.program_runs.strategy import require_run_result_access


def inspect_result(
    db: Session,
    owner: str,
    run_id: str,
    verify: bool,
) -> ResearchResultIdentity:
    record = query_execution(SqlExecutionRepository(db), owner=owner, active=True, run_id=run_id)
    run, reference = record.run, record.result_reference
    if (
        run.runner.name not in QUANT_OPERATIONS
        or run.status.value != "SUCCEEDED"
        or run.finished_at is None
        or not reference
    ):
        raise ExecutionNotFoundError("该运行没有可引用的因子、策略或回测原生结果。")
    require_run_result_access(db, record)
    try:
        identity = ResearchResultIdentity.model_validate(
            {
                "operation": run.runner.name,
                "artifact_hash": reference.get("artifact_hash"),
                "known_at": run.finished_at,
            }
        )
        if verify:
            ManagedResults(get_settings().program_run_result_root).read(record, max_bytes=32768)
        return identity
    except (ValueError, OSError, IsolationUnavailable, ResultUnavailable, ResultTooLarge) as error:
        raise ResearchResultUnavailable("无法验真原生结果，请到运行控制台核对。") from error
