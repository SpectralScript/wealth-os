from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import Signal, Strategy, StrategyRun, StrategyVersion, User
from app.schemas.strategy import (
    PythonStrategyCreateRequest,
    SignalRead,
    StrategyRead,
    StrategyRunRead,
    StrategyVersionRead,
)
from app.services.strategy_signals import (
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
    _ = current_user
    return [strategy_to_read(strategy) for strategy in list_strategies(db)]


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
    _ = current_user
    strategy = save_python_strategy_version(
        db,
        code=payload.code,
        name=payload.name,
        description=payload.description,
        version=payload.version,
        source_code=payload.source_code,
        parameters=payload.parameters,
        data_items=payload.data_items,
    )
    db.commit()
    return strategy_to_read(strategy)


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
) -> list[StrategyVersion]:
    _ = current_user
    return list_strategy_versions(db, strategy_id=strategy_id)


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


def strategy_to_read(strategy: Strategy) -> StrategyRead:
    active_versions = [version for version in strategy.versions if version.is_active]
    current_version = max(active_versions, key=lambda version: version.created_at, default=None)
    return StrategyRead(
        id=strategy.id,
        code=strategy.code,
        name=strategy.name,
        description=strategy.description,
        is_active=strategy.is_active,
        created_at=strategy.created_at,
        current_version=(
            StrategyVersionRead.model_validate(current_version)
            if current_version is not None
            else None
        ),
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
