from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.jobs.types import JobType
from app.models import BacktestReport, BacktestRun, User
from app.schemas.backtest import (
    BacktestCreateRequest,
    BacktestEquityPointRead,
    BacktestReportRead,
    BacktestRunRead,
    BacktestTradeRead,
    PythonBacktestCreateRequest,
    PythonBacktestParameterScanRequest,
    PythonStrategyValidationRequest,
    PythonVectorizedParameterScanRequest,
    QlibWorkflowCreateRequest,
)
from app.schemas.job import JobRunRead
from app.services.backtests import (
    get_backtest,
    get_backtest_report,
    list_backtest_equity,
    list_backtest_trades,
    list_backtests,
    run_backtest,
)
from app.services.jobs import (
    JobIdempotencyConflictError,
    create_job,
    fail_job,
    get_job_for_user,
    mark_job_dispatched,
)
from app.workers.dispatcher import JobDispatcher, get_job_dispatcher

router = APIRouter(tags=["backtests"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
Dispatcher = Annotated[JobDispatcher, Depends(get_job_dispatcher)]
IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", max_length=128),
]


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
        owner_user_id=current_user.id,
        strategy_code=payload.strategy_code,
        version=payload.version,
        market=payload.market,
        symbols=payload.symbols,
        start_date=payload.start_date,
        end_date=payload.end_date,
        initial_cash=payload.initial_cash,
        fee_model=payload.fee_model,
        slippage_model=payload.slippage_model,
        price_adjustment_mode=payload.price_adjustment_mode,
    )
    db.commit()
    return backtest_run_to_read(run, get_backtest_report(db, run.id))


@router.post(
    "/backtests/python/runs",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="异步运行 Python 量化回测",
    description=(
        "创建持久化研究任务并交由独立 Research Worker 执行。"
        "通过 Location 或任务查询端点获取进度和结果。"
    ),
)
def create_python_backtest_job(
    payload: PythonBacktestCreateRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    ensure_python_research_environment()
    return submit_python_job(
        db=db,
        response=response,
        dispatcher=dispatcher,
        owner_user_id=current_user.id,
        job_type=JobType.PYTHON_BACKTEST,
        payload=payload.model_dump(mode="json"),
        idempotency_key=idempotency_key,
    )


@router.post(
    "/backtests/python/parameter-scans",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="异步扫描 Python 策略参数",
    description=(
        "创建持久化参数扫描任务并交由独立 Research Worker 执行。"
        "通过 Location 或任务查询端点获取进度和结果。"
    ),
)
def create_python_parameter_scan_job(
    payload: PythonBacktestParameterScanRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    ensure_python_research_environment()
    return submit_python_job(
        db=db,
        response=response,
        dispatcher=dispatcher,
        owner_user_id=current_user.id,
        job_type=JobType.PYTHON_PARAMETER_SCAN,
        payload=payload.model_dump(mode="json"),
        idempotency_key=idempotency_key,
    )


@router.post(
    "/backtests/python/vectorized-scans",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="异步执行纯目标权重向量化扫描",
    description=(
        "使用显式 build_target_weights 纯函数通过 vectorbt 快速筛选参数，再由"
        " WealthQuant 事件引擎对候选短名单执行整手、最低佣金和下一交易日开盘成交的"
        "精确复排。任务同时执行逐日前缀前视审计、双路径目标权重对账和规范成交带重放；"
        "全样本扫描仅用于探索，不能替代滚动样本外验证。"
    ),
)
def create_python_vectorized_scan_job(
    payload: PythonVectorizedParameterScanRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    ensure_python_research_environment()
    return submit_python_job(
        db=db,
        response=response,
        dispatcher=dispatcher,
        owner_user_id=current_user.id,
        job_type=JobType.PYTHON_VECTORIZED_SCAN,
        payload=payload.model_dump(mode="json"),
        idempotency_key=idempotency_key,
    )


@router.post(
    "/backtests/python/strategy-validations",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="异步执行 Python 策略滚动验收",
    description=(
        "按滚动训练/样本外窗口重新选择参数，并执行正式基准、参数稳定性和成本倍数压力验收。"
        "每个样本外窗口同时由 vectorbt 重放规范成交带并执行版本化一致性容差检查。"
        "结果作为独立不可变研究运行保存，不使用全样本最优结果冒充样本外证据。"
    ),
)
def create_python_strategy_validation_job(
    payload: PythonStrategyValidationRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    ensure_python_research_environment()
    return submit_python_job(
        db=db,
        response=response,
        dispatcher=dispatcher,
        owner_user_id=current_user.id,
        job_type=JobType.PYTHON_STRATEGY_VALIDATION,
        payload=payload.model_dump(mode="json"),
        idempotency_key=idempotency_key,
    )


@router.post(
    "/research/qlib/workflows",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="异步执行 Qlib 原生因子研究工作流",
    description=(
        "使用 WealthQuant 冻结的 point-in-time 数据构建 Qlib DatasetH，"
        "在独立研究沙箱中执行受控 Model、Recorder 与 SignalRecord。"
        "接口不接受外部 provider_uri、任意 module_path 或 Qlib 组合回测结果；"
        "预测因子仍须经过系统标签重算、质量门禁与人工复核。"
    ),
)
def create_qlib_workflow_job(
    payload: QlibWorkflowCreateRequest,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    ensure_python_research_environment()
    return submit_python_job(
        db=db,
        response=response,
        dispatcher=dispatcher,
        owner_user_id=current_user.id,
        job_type=JobType.QLIB_WORKFLOW,
        payload=payload.model_dump(mode="json"),
        idempotency_key=idempotency_key,
    )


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
    runs = list_backtests(
        db,
        filters={
            "strategy_code": strategy_code,
            "status": status,
            "limit": limit,
            "offset": offset,
            "owner_user_id": current_user.id,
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
    run = get_backtest(db, backtest_id, owner_user_id=current_user.id)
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
    ensure_backtest_exists(db, backtest_id, current_user.id)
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
    ensure_backtest_exists(db, backtest_id, current_user.id)
    return [
        BacktestTradeRead.model_validate(trade) for trade in list_backtest_trades(db, backtest_id)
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
    ensure_backtest_exists(db, backtest_id, current_user.id)
    report = get_backtest_report(db, backtest_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该回测报告。")
    return BacktestReportRead.model_validate(report)


def submit_python_job(
    *,
    db: Session,
    response: Response,
    dispatcher: JobDispatcher,
    owner_user_id: str,
    job_type: JobType,
    payload: dict[str, object],
    idempotency_key: str | None,
) -> JobRunRead:
    settings = get_settings()
    try:
        creation = create_job(
            db,
            owner_user_id=owner_user_id,
            job_type=job_type,
            payload=payload,
            queue=settings.celery_research_queue,
            idempotency_key=idempotency_key,
            max_attempts=settings.research_job_max_attempts,
        )
    except JobIdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    db.commit()
    job = creation.job
    db.refresh(job)
    should_dispatch = creation.created or (job.status == "queued" and job.celery_task_id is None)
    if should_dispatch:
        try:
            task_id = dispatcher.dispatch(job.id, job_type)
        except Exception as exc:
            db.refresh(job)
            fail_job(
                db,
                job,
                error_code="research_queue_unavailable",
                error_message="研究任务已保存，但暂时无法提交到执行队列。",
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "研究任务队列暂时不可用，请稍后重试。",
                    "job_id": job.id,
                },
            ) from exc
        db.refresh(job)
        mark_job_dispatched(db, job, task_id)
        db.commit()

    persisted_job = get_job_for_user(db, job.id, owner_user_id)
    if persisted_job is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="研究任务创建后无法读取。",
        )
    response.headers["Location"] = f"{settings.api_v1_prefix}/jobs/{persisted_job.id}"
    return JobRunRead.model_validate(persisted_job)


def ensure_python_research_environment() -> None:
    settings = get_settings()
    if settings.environment not in {"development", "test"} and (
        settings.research_sandbox_backend != "gateway" or not settings.research_execution_enabled
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Python 研究执行当前只允许在 development 或 test 环境使用；"
                "staging 和 production 必须显式启用强隔离 Sandbox Gateway。"
            ),
        )


def ensure_backtest_exists(
    db: Session,
    backtest_id: str,
    owner_user_id: str,
) -> BacktestRun:
    run = get_backtest(db, backtest_id, owner_user_id=owner_user_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该回测。")
    return run


def load_reports_for_runs(db: Session, runs: list[BacktestRun]) -> list[BacktestReport]:
    if not runs:
        return []
    ids = [run.id for run in runs]
    return list(db.scalars(select(BacktestReport).where(BacktestReport.backtest_run_id.in_(ids))))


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
