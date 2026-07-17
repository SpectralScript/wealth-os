from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.backtesting.python_runner import run_python_backtest, run_python_parameter_scan
from app.db.session import get_db
from app.models import BacktestReport, BacktestRun, User
from app.schemas.backtest import (
    BacktestCreateRequest,
    BacktestEquityPointRead,
    BacktestReportRead,
    BacktestRunRead,
    BacktestTradeRead,
    PythonBacktestCreateRequest,
    PythonBacktestParameterScanRead,
    PythonBacktestParameterScanRequest,
    PythonBacktestRunRead,
)
from app.services.backtests import (
    get_backtest,
    get_backtest_report,
    list_backtest_equity,
    list_backtest_trades,
    list_backtests,
    run_backtest,
)

router = APIRouter(tags=["backtests"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.post(
    "/backtests",
    response_model=BacktestRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建回测",
    description="使用策略代码、市场、证券、日期范围和初始资金创建并运行一次回测。",
)
def create_backtest(
    payload: BacktestCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> BacktestRunRead:
    _ = current_user
    run = run_backtest(
        db,
        strategy_code=payload.strategy_code,
        version=payload.version,
        market=payload.market,
        symbols=payload.symbols,
        start_date=payload.start_date,
        end_date=payload.end_date,
        initial_cash=payload.initial_cash,
        fee_model=payload.fee_model,
        slippage_model=payload.slippage_model,
    )
    db.commit()
    return backtest_run_to_read(run, get_backtest_report(db, run.id))


@router.post(
    "/backtests/python",
    response_model=PythonBacktestRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="运行 Python 量化回测",
    description=(
        "执行类似 JoinQuant 的 Python 策略代码，并直接使用 WealthQuant "
        "数据项中的日 K 数据完成即时回测。"
    ),
)
def create_python_backtest(
    payload: PythonBacktestCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PythonBacktestRunRead:
    _ = current_user
    try:
        result = run_python_backtest(
            db,
            name=payload.name,
            code=payload.code,
            market=payload.market,
            symbols=payload.symbols,
            start_date=payload.start_date,
            end_date=payload.end_date,
            initial_cash=payload.initial_cash,
            data_items=payload.data_items,
            parameters=payload.parameters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return PythonBacktestRunRead.model_validate(result)


@router.post(
    "/backtests/python/parameter-scan",
    response_model=PythonBacktestParameterScanRead,
    status_code=status.HTTP_201_CREATED,
    summary="扫描 Python 策略参数",
    description=(
        "基于同一段 Python 策略代码批量展开参数组合，按目标指标排序，"
        "用于研究工作台快速比较候选策略参数。"
    ),
)
def create_python_parameter_scan(
    payload: PythonBacktestParameterScanRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PythonBacktestParameterScanRead:
    _ = current_user
    try:
        result = run_python_parameter_scan(
            db,
            name=payload.name,
            code=payload.code,
            market=payload.market,
            symbols=payload.symbols,
            start_date=payload.start_date,
            end_date=payload.end_date,
            initial_cash=payload.initial_cash,
            data_items=payload.data_items,
            parameters=payload.parameters,
            parameter_grid=payload.parameter_grid,
            sort_metric=payload.sort_metric,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return PythonBacktestParameterScanRead.model_validate(result)


@router.get(
    "/backtests",
    response_model=list[BacktestRunRead],
    summary="列出回测",
    description="返回认证用户可查看的回测运行，支持按策略和状态筛选。",
)
def get_backtests(
    current_user: CurrentUser,
    db: DbSession,
    strategy_code: str | None = None,
    status: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[BacktestRunRead]:
    _ = current_user
    runs = list_backtests(
        db,
        filters={
            "strategy_code": strategy_code,
            "status": status,
            "limit": limit,
            "offset": offset,
        },
    )
    reports = {report.backtest_run_id: report for report in load_reports_for_runs(db, runs)}
    return [backtest_run_to_read(run, reports.get(run.id)) for run in runs]


@router.get(
    "/backtests/{backtest_id}",
    response_model=BacktestRunRead,
    summary="获取回测详情",
    description="返回回测运行配置快照、状态和报告摘要。",
)
def get_backtest_detail(
    backtest_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> BacktestRunRead:
    _ = current_user
    run = get_backtest(db, backtest_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该回测。")
    return backtest_run_to_read(run, get_backtest_report(db, run.id))


@router.get(
    "/backtests/{backtest_id}/equity",
    response_model=list[BacktestEquityPointRead],
    summary="获取回测权益曲线",
    description="返回指定回测的逐日权益曲线。",
)
def get_backtest_equity(
    backtest_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[BacktestEquityPointRead]:
    _ = current_user
    ensure_backtest_exists(db, backtest_id)
    return [
        BacktestEquityPointRead.model_validate(point)
        for point in list_backtest_equity(db, backtest_id)
    ]


@router.get(
    "/backtests/{backtest_id}/trades",
    response_model=list[BacktestTradeRead],
    summary="获取回测交易明细",
    description="返回指定回测的模拟成交记录。",
)
def get_backtest_trades(
    backtest_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[BacktestTradeRead]:
    _ = current_user
    ensure_backtest_exists(db, backtest_id)
    return [
        BacktestTradeRead.model_validate(trade)
        for trade in list_backtest_trades(db, backtest_id)
    ]


@router.get(
    "/backtests/{backtest_id}/report",
    response_model=BacktestReportRead,
    summary="获取回测报告",
    description="返回指定回测的指标报告。",
)
def get_backtest_report_detail(
    backtest_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> BacktestReportRead:
    _ = current_user
    ensure_backtest_exists(db, backtest_id)
    report = get_backtest_report(db, backtest_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该回测报告。")
    return BacktestReportRead.model_validate(report)


def ensure_backtest_exists(db: Session, backtest_id: str) -> BacktestRun:
    run = get_backtest(db, backtest_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该回测。")
    return run


def load_reports_for_runs(db: Session, runs: list[BacktestRun]) -> list[BacktestReport]:
    if not runs:
        return []
    ids = [run.id for run in runs]
    return list(
        db.scalars(
            select(BacktestReport).where(BacktestReport.backtest_run_id.in_(ids))
        )
    )


def backtest_run_to_read(
    run: BacktestRun,
    report: BacktestReport | None,
) -> BacktestRunRead:
    strategy_version = run.strategy_version
    return BacktestRunRead(
        id=run.id,
        strategy_version_id=run.strategy_version_id,
        strategy_code=strategy_version.strategy.code,
        strategy_version=strategy_version.version,
        name=run.name,
        status=run.status,
        market=run.market,
        universe=run.universe,
        start_date=run.start_date,
        end_date=run.end_date,
        initial_cash=run.initial_cash,
        cash=run.cash,
        holdings=run.holdings,
        parameters=run.parameters,
        fee_model=run.fee_model,
        slippage_model=run.slippage_model,
        rule_snapshot=run.rule_snapshot,
        started_at=run.started_at,
        finished_at=run.finished_at,
        message=run.message,
        created_at=run.created_at,
        report=BacktestReportRead.model_validate(report) if report is not None else None,
    )
