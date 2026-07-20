from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import Signal, Strategy, StrategyRun, StrategyVersion, User
from app.schemas.strategy import (
    PythonStrategyCreateRequest,
    SignalRead,
    StrategyHealthCheckRead,
    StrategyRead,
    StrategyRunRead,
    StrategyVersionLifecycleUpdate,
    StrategyVersionRead,
)
from app.services.strategy_lifecycle import (
    StrategyLifecycleConflictError,
    StrategyLifecycleError,
    evaluate_strategy_version_health,
    get_owned_strategy_version,
    list_strategy_version_health_checks,
    transition_strategy_version,
)
from app.services.strategy_signals import (
    StrategyVersionConflictError,
    list_signals,
    list_strategies,
    list_strategy_runs,
    list_strategy_versions,
    save_python_strategy_version,
)

router = APIRouter(tags=["strategies"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get(
    "/strategies",
    response_model=list[StrategyRead],
    summary="列出策略",
    description="返回认证用户可查看的策略，以及当前启用版本的参数快照。",
)
def get_strategies(current_user: CurrentUser, db: DbSession) -> list[StrategyRead]:
    return [
        strategy_to_read(strategy, owner_user_id=current_user.id)
        for strategy in list_strategies(db, owner_user_id=current_user.id)
    ]


@router.post(
    "/strategies/python",
    response_model=StrategyRead,
    status_code=201,
    summary="保存 Python 策略版本",
    description="保存或更新可在研发工作台运行的 Python 策略源码、参数和依赖数据项。",
)
def create_python_strategy(
    payload: PythonStrategyCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> StrategyRead:
    try:
        strategy = save_python_strategy_version(
            db,
            owner_user_id=current_user.id,
            code=payload.code,
            name=payload.name,
            description=payload.description,
            version=payload.version,
            source_code=payload.source_code,
            parameters=payload.parameters,
            data_items=payload.data_items,
        )
    except StrategyVersionConflictError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None
    db.commit()
    return strategy_to_read(strategy, owner_user_id=current_user.id)


@router.get(
    "/strategies/{strategy_id}/versions",
    response_model=list[StrategyVersionRead],
    summary="列出策略版本",
    description="返回指定策略的版本和参数快照。",
)
def get_strategy_versions(
    strategy_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[StrategyVersionRead]:
    return [
        strategy_version_to_read(version, owner_user_id=current_user.id)
        for version in list_strategy_versions(
            db,
            strategy_id=strategy_id,
            owner_user_id=current_user.id,
        )
    ]


@router.post(
    "/strategies/{strategy_id}/versions/{strategy_version_id}/health-check",
    response_model=StrategyVersionRead,
    summary="检查策略版本健康状态",
    description="重新核验生命周期、晋级证据、验证时效和数据依赖。",
)
def check_strategy_version_health(
    strategy_id: str,
    strategy_version_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> StrategyVersionRead:
    try:
        version = get_owned_strategy_version(
            db,
            owner_user_id=current_user.id,
            strategy_id=strategy_id,
            strategy_version_id=strategy_version_id,
        )
        evaluate_strategy_version_health(
            db,
            owner_user_id=current_user.id,
            strategy_version=version,
            trigger="manual",
        )
    except StrategyLifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from None
    db.commit()
    return strategy_version_to_read(version, owner_user_id=current_user.id)


@router.get(
    "/strategies/{strategy_id}/versions/{strategy_version_id}/health-checks",
    response_model=list[StrategyHealthCheckRead],
    summary="列出策略版本健康检查历史",
    description="返回当前用户策略版本的不可变健康检查、触发来源与自动处置记录。",
)
def get_strategy_version_health_checks(
    strategy_id: str,
    strategy_version_id: str,
    current_user: CurrentUser,
    db: DbSession,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[StrategyHealthCheckRead]:
    try:
        get_owned_strategy_version(
            db,
            owner_user_id=current_user.id,
            strategy_id=strategy_id,
            strategy_version_id=strategy_version_id,
        )
    except StrategyLifecycleError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    return [
        StrategyHealthCheckRead.model_validate(check)
        for check in list_strategy_version_health_checks(
            db,
            owner_user_id=current_user.id,
            strategy_version_id=strategy_version_id,
            limit=limit,
            offset=offset,
        )
    ]


@router.post(
    "/strategies/{strategy_id}/versions/{strategy_version_id}/lifecycle",
    response_model=StrategyVersionRead,
    summary="更新策略版本生命周期",
    description="按乐观锁暂停、恢复或永久退役当前用户的策略版本。",
)
def update_strategy_version_lifecycle(
    strategy_id: str,
    strategy_version_id: str,
    payload: StrategyVersionLifecycleUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> StrategyVersionRead:
    try:
        version = get_owned_strategy_version(
            db,
            owner_user_id=current_user.id,
            strategy_id=strategy_id,
            strategy_version_id=strategy_version_id,
        )
        transition_strategy_version(
            db,
            owner_user_id=current_user.id,
            strategy_version=version,
            target_status=payload.target_status,
            reason=payload.reason,
            expected_version=payload.expected_version,
        )
    except StrategyLifecycleConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except StrategyLifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from None
    db.commit()
    return strategy_version_to_read(version, owner_user_id=current_user.id)


@router.get(
    "/signals",
    response_model=list[SignalRead],
    summary="列出策略信号",
    description="返回认证用户可查看的策略信号，支持按信号、证券、状态、方向和策略筛选。",
)
def get_signals(
    current_user: CurrentUser,
    db: DbSession,
    signal_id: Annotated[str | None, Query(alias="id")] = None,
    market: str | None = None,
    symbol: str | None = None,
    status: str | None = None,
    direction: str | None = None,
    strategy_code: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[SignalRead]:
    _ = current_user
    signals = list_signals(
        db,
        filters={
            "id": signal_id,
            "market": market,
            "symbol": symbol,
            "status": status,
            "direction": direction,
            "strategy_code": strategy_code,
            "limit": limit,
            "offset": offset,
        },
    )
    return [signal_to_read(signal) for signal in signals]


@router.get(
    "/strategy-runs",
    response_model=list[StrategyRunRead],
    summary="列出策略运行",
    description="返回策略运行状态、运行范围和结果消息。",
)
def get_strategy_runs(
    current_user: CurrentUser,
    db: DbSession,
    status: str | None = None,
    strategy_code: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[StrategyRunRead]:
    _ = current_user
    runs = list_strategy_runs(
        db,
        filters={
            "status": status,
            "strategy_code": strategy_code,
            "limit": limit,
            "offset": offset,
        },
    )
    return [strategy_run_to_read(run) for run in runs]


def strategy_to_read(strategy: Strategy, *, owner_user_id: str) -> StrategyRead:
    current_version = max(
        strategy.versions,
        key=lambda version: version.created_at,
        default=None,
    )
    return StrategyRead(
        id=strategy.id,
        code=strategy.code,
        name=strategy.name,
        description=strategy.description,
        is_active=strategy.is_active,
        created_at=strategy.created_at,
        current_version=(
            strategy_version_to_read(current_version, owner_user_id=owner_user_id)
            if current_version is not None
            else None
        ),
    )


def strategy_version_to_read(
    version: StrategyVersion,
    *,
    owner_user_id: str,
) -> StrategyVersionRead:
    owned_promotions = [
        promotion for promotion in version.promotions if promotion.owner_user_id == owner_user_id
    ]
    latest = max(
        owned_promotions,
        key=lambda promotion: promotion.created_at,
        default=None,
    )
    active = next(
        (promotion for promotion in owned_promotions if promotion.status == "promoted"),
        None,
    )
    visible = active or latest
    return StrategyVersionRead(
        id=version.id,
        strategy_id=version.strategy_id,
        version=version.version,
        parameters=version.parameters,
        description=version.description,
        language=version.language,
        source_code=version.source_code,
        runtime=version.runtime,
        data_items=version.data_items,
        is_active=version.is_active,
        lifecycle_status=cast(
            Literal["active", "paused", "retired"],
            version.lifecycle_status,
        ),
        lifecycle_version=version.lifecycle_version,
        lifecycle_reason=version.lifecycle_reason,
        lifecycle_updated_at=version.lifecycle_updated_at,
        health_status=cast(
            Literal["unknown", "healthy", "attention", "blocked"],
            version.health_status,
        ),
        health_policy_version=version.health_policy_version,
        health_findings=version.health_findings,
        health_checked_at=version.health_checked_at,
        promotion_status=(
            "promoted"
            if active is not None
            else "revoked"
            if latest is not None
            else "not_promoted"
        ),
        promotion_id=visible.id if visible is not None else None,
        exploration_research_run_id=(
            visible.exploration_research_run_id if visible is not None else None
        ),
        validation_research_run_id=(
            visible.validation_research_run_id if visible is not None else None
        ),
        promotion_policy_version=(visible.policy_version if visible is not None else None),
        promoted_at=visible.promoted_at if visible is not None else None,
        created_at=version.created_at,
    )


def signal_to_read(signal: Signal) -> SignalRead:
    return SignalRead(
        id=signal.id,
        strategy_version_id=signal.strategy_version_id,
        strategy_run_id=signal.strategy_run_id,
        strategy_code=signal.strategy_version.strategy.code,
        strategy_version=signal.strategy_version.version,
        market=signal.market,
        symbol=signal.symbol,
        signal_date=signal.signal_date,
        signal_type=signal.signal_type,
        direction=signal.direction,
        confidence=signal.confidence,
        status=signal.status,
        reason=signal.reason,
        expires_at=signal.expires_at,
        details=signal.details,
        created_at=signal.created_at,
    )


def strategy_run_to_read(run: StrategyRun) -> StrategyRunRead:
    return StrategyRunRead(
        id=run.id,
        strategy_version_id=run.strategy_version_id,
        strategy_code=run.strategy_version.strategy.code,
        strategy_version=run.strategy_version.version,
        run_type=run.run_type,
        status=run.status,
        universe=run.universe,
        start_date=run.start_date,
        end_date=run.end_date,
        started_at=run.started_at,
        finished_at=run.finished_at,
        message=run.message,
        created_at=run.created_at,
    )
