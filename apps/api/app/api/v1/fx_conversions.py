from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.broker_fx import (
    FxConversionConfirmationRequest,
    FxConversionSubmissionCreate,
    FxConversionSubmissionRead,
)
from app.schemas.fx_conversion import (
    FxConversionApprovalRequest,
    FxConversionCancellationRequest,
    FxConversionExecutionRead,
    FxConversionExecutionRequest,
    FxConversionExecutionResult,
    FxConversionPlanCreate,
    FxConversionPlanRead,
)
from app.services.broker_fx_conversions import (
    BrokerFxConversionConflictError,
    BrokerFxConversionError,
    create_broker_fx_submission,
    request_broker_fx_confirmation,
)
from app.services.fx_conversions import (
    FxConversionConflictError,
    FxConversionError,
    approve_fx_conversion_plan,
    cancel_fx_conversion_plan,
    create_fx_conversion_plan,
    execute_fx_conversion_plan,
    list_fx_conversion_plans,
)
from app.services.fx_rates import FxRateError

router = APIRouter(
    prefix="/portfolios/{portfolio_id}/fx-conversions",
    tags=["fx-conversions"],
)

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "",
    response_model=FxConversionPlanRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建显式换汇计划",
    description=(
        "冻结正式 FX 版本、保守点差和费用估算。模拟账户走原子结算；"
        "同一券商外部账户下的币种子账户进入独立提交与 settled cash 对账流程。"
    ),
)
def post_fx_conversion_plan(
    portfolio_id: str,
    payload: FxConversionPlanCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionPlanRead:
    _require_trader(current_user)
    try:
        creation = create_fx_conversion_plan(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            source_account_id=payload.source_account_id,
            destination_account_id=payload.destination_account_id,
            sell_amount=payload.sell_amount,
            pricing_date=payload.pricing_date,
            reason=payload.reason,
            idempotency_key=payload.idempotency_key,
        )
    except FxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (FxConversionError, FxRateError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionPlanRead.model_validate(creation.plan)


@router.get(
    "",
    response_model=list[FxConversionPlanRead],
    summary="列出换汇计划",
    description="按时间倒序返回换汇计划及其一次性结算结果。",
)
def get_fx_conversion_plans(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
) -> list[FxConversionPlanRead]:
    plans = list_fx_conversion_plans(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )
    return [FxConversionPlanRead.model_validate(plan) for plan in plans]


@router.post(
    "/{plan_id}/approve",
    response_model=FxConversionPlanRead,
    summary="审批换汇计划",
    description="校验乐观锁版本、报价有效期与可用现金；审批本身不预占资金。",
)
def post_fx_conversion_approval(
    portfolio_id: str,
    plan_id: str,
    payload: FxConversionApprovalRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionPlanRead:
    _require_trader(current_user)
    try:
        plan = approve_fx_conversion_plan(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            plan_id=plan_id,
            expected_version=payload.expected_version,
            approval_reason=payload.reason,
        )
    except FxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (FxConversionError, FxRateError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionPlanRead.model_validate(plan)


@router.post(
    "/{plan_id}/execute",
    response_model=FxConversionExecutionResult,
    summary="执行并结算模拟换汇",
    description=(
        "锁定两个账户，校验汇率证据和现金后，"
        "在同一事务中写入双边现金流水；重复幂等请求只返回原结果。"
    ),
)
def post_fx_conversion_execution(
    portfolio_id: str,
    plan_id: str,
    payload: FxConversionExecutionRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionExecutionResult:
    _require_trader(current_user)
    try:
        execution = execute_fx_conversion_plan(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            plan_id=plan_id,
            expected_version=payload.expected_version,
            idempotency_key=payload.idempotency_key,
        )
    except FxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (FxConversionError, FxRateError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionExecutionResult(
        plan=FxConversionPlanRead.model_validate(execution.plan),
        execution=FxConversionExecutionRead.model_validate(execution),
    )


@router.post(
    "/{plan_id}/broker-submissions",
    response_model=FxConversionSubmissionRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="提交真实券商换汇",
    description=(
        "冻结来源币种预计资金并创建 Broker Worker 任务。"
        "API 不持有 connector token，也不会把券商接受订单视为现金已结算。"
    ),
)
def post_broker_fx_submission(
    portfolio_id: str,
    plan_id: str,
    payload: FxConversionSubmissionCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionSubmissionRead:
    _require_trader(current_user)
    try:
        submission = create_broker_fx_submission(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            plan_id=plan_id,
            expected_version=payload.expected_version,
            idempotency_key=payload.idempotency_key,
        )
    except BrokerFxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except BrokerFxConversionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionSubmissionRead.model_validate(submission)


@router.post(
    "/broker-submissions/{submission_id}/confirm",
    response_model=FxConversionSubmissionRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="确认券商换汇警告",
    description=(
        "只接受当前券商 reply ID 的显式人工确认；新警告必须再次确认，系统不会自动压制。"
    ),
)
def post_broker_fx_confirmation(
    portfolio_id: str,
    submission_id: str,
    payload: FxConversionConfirmationRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionSubmissionRead:
    _require_trader(current_user)
    try:
        submission = request_broker_fx_confirmation(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            submission_id=submission_id,
            expected_version=payload.expected_version,
            confirmation_id=payload.confirmation_id,
        )
    except BrokerFxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except BrokerFxConversionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionSubmissionRead.model_validate(submission)


@router.post(
    "/{plan_id}/cancel",
    response_model=FxConversionPlanRead,
    summary="取消换汇计划",
    description="取消草稿或已审批计划；已经结算的换汇不可撤销。",
)
def post_fx_conversion_cancellation(
    portfolio_id: str,
    plan_id: str,
    payload: FxConversionCancellationRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionPlanRead:
    _require_trader(current_user)
    try:
        plan = cancel_fx_conversion_plan(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            plan_id=plan_id,
            expected_version=payload.expected_version,
            reason=payload.reason,
        )
    except FxConversionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except FxConversionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return FxConversionPlanRead.model_validate(plan)


def _require_trader(user: User) -> None:
    if {role.code for role in user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有创建、审批或执行换汇计划的权限。",
        )
