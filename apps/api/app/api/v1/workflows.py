from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import User, WorkflowRun
from app.schemas.workflow import (
    WorkflowApprovalDecisionCreate,
    WorkflowApprovalRead,
    WorkflowCatalogItemRead,
    WorkflowId,
    WorkflowRunCreate,
    WorkflowRunListItemRead,
    WorkflowRunRead,
    WorkflowRunStatus,
    WorkflowRunStatusUpdate,
    WorkflowRunSummaryRead,
    WorkflowTaskRead,
    WorkflowTaskUpdate,
)
from app.services.workflows import (
    create_workflow_run,
    decide_workflow_approval,
    get_workflow_catalog,
    get_workflow_run,
    list_workflow_runs,
    summarize_workflow_runs,
    update_workflow_run_status,
    update_workflow_task,
)

router = APIRouter(prefix="/workflows", tags=["workflows"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
StatusFilter = Annotated[WorkflowRunStatus | None, Query(alias="status")]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get(
    "/catalog",
    response_model=list[WorkflowCatalogItemRead],
    summary="获取 WealthAtlas 工作流目录",
    description="返回 WA-WF-01 至 WA-WF-11 的当前运行模板、正式步骤和计划执行方式。",
)
def get_catalog(_: CurrentUser) -> list[WorkflowCatalogItemRead]:
    return get_workflow_catalog()


@router.get(
    "/summary",
    response_model=WorkflowRunSummaryRead,
    summary="获取工作流运行摘要",
)
def get_run_summary(current_user: CurrentUser, db: DbSession) -> WorkflowRunSummaryRead:
    return summarize_workflow_runs(db, user_id=current_user.id)


@router.get(
    "/runs",
    response_model=list[WorkflowRunListItemRead],
    summary="列出 WorkflowRun",
)
def get_runs(
    current_user: CurrentUser,
    db: DbSession,
    run_status: StatusFilter = None,
    workflow_id: WorkflowId | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[WorkflowRunListItemRead]:
    return [
        WorkflowRunListItemRead.model_validate(run)
        for run in list_workflow_runs(
            db,
            user_id=current_user.id,
            status=run_status,
            workflow_id=workflow_id,
            limit=limit,
            offset=offset,
        )
    ]


@router.post(
    "/runs",
    response_model=WorkflowRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建 WorkflowRun",
    description="校验启动条件后，按当前 WealthAtlas 正式步骤建立可审计运行实例。",
)
def post_run(
    payload: WorkflowRunCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> WorkflowRunRead:
    run = create_workflow_run(db, user_id=current_user.id, payload=payload)
    db.commit()
    loaded = get_workflow_run(db, user_id=current_user.id, run_id=run.id)
    assert loaded is not None
    return WorkflowRunRead.model_validate(loaded)


@router.get(
    "/runs/{run_id}",
    response_model=WorkflowRunRead,
    summary="读取 WorkflowRun 详情",
)
def get_run(run_id: str, current_user: CurrentUser, db: DbSession) -> WorkflowRunRead:
    run = _require_run(db, user_id=current_user.id, run_id=run_id)
    return WorkflowRunRead.model_validate(run)


@router.patch(
    "/runs/{run_id}/status",
    response_model=WorkflowRunRead,
    summary="更新 WorkflowRun 状态",
    description="按受控状态机推进、暂停、阻断或关闭运行；完成前强制校验写入与回读证据。",
)
def patch_run_status(
    run_id: str,
    payload: WorkflowRunStatusUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> WorkflowRunRead:
    run = _require_run(db, user_id=current_user.id, run_id=run_id)
    try:
        update_workflow_run_status(db, run=run, user_id=current_user.id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    loaded = _require_run(db, user_id=current_user.id, run_id=run_id)
    return WorkflowRunRead.model_validate(loaded)


@router.patch(
    "/runs/{run_id}/tasks/{task_id}",
    response_model=WorkflowTaskRead,
    summary="更新 WorkflowRun 任务",
)
def patch_task(
    run_id: str,
    task_id: str,
    payload: WorkflowTaskUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> WorkflowTaskRead:
    run = _require_run(db, user_id=current_user.id, run_id=run_id)
    try:
        task = update_workflow_task(
            db,
            run=run,
            task_id=task_id,
            user_id=current_user.id,
            payload=payload,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    db.refresh(task)
    return WorkflowTaskRead.model_validate(task)


@router.post(
    "/runs/{run_id}/approvals/{approval_id}/decision",
    response_model=WorkflowApprovalRead,
    summary="记录人工确认结果",
    description="记录 Human 对明确问题、对象、版本和条件的批准、拒绝或退回修改。",
)
def post_approval_decision(
    run_id: str,
    approval_id: str,
    payload: WorkflowApprovalDecisionCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> WorkflowApprovalRead:
    run = _require_run(db, user_id=current_user.id, run_id=run_id)
    try:
        approval = decide_workflow_approval(
            db,
            run=run,
            approval_id=approval_id,
            user_id=current_user.id,
            payload=payload,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    db.refresh(approval)
    return WorkflowApprovalRead.model_validate(approval)


def _require_run(db: Session, *, user_id: str, run_id: str) -> WorkflowRun:
    run = get_workflow_run(db, user_id=user_id, run_id=run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到 WorkflowRun。")
    return run
