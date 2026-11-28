"""风险运行登记、本人查询、取消、重试与原引用修复入口。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.auth import get_current_user
from app.application.automation_scheduler import check_automation_retry_slot
from app.application.data_preparation import (
    preparation_options,
    preparation_source,
    require_preparation_role,
)
from app.application.program_run_console import detail as console_detail
from app.application.program_run_recovery import request_retry
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionNotFoundError,
    ExecutionRecord,
    query_execution,
    query_result,
    request_cancellation,
    submit_execution,
)
from app.application.quant_gateway import (
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
)
from app.application.strategy_comparison import StrategyComparisonConflict, StrategyComparisons
from app.application.strategy_versions import EDITORS
from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import get_db
from app.domain.backtest_provenance import BacktestProvenanceRead
from app.domain.data_preparation import DataPreparationSubmission, freeze_preparation_input
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.fixed_backtest import (
    FixedBacktestCreate,
    FixedBacktestOverviewRead,
    RealMarketOption,
)
from app.domain.fixed_backtest_details import (
    MAX_DETAIL_PAGE,
    MAX_DETAIL_ROWS,
    DetailSection,
    FixedBacktestDetailsRead,
    backtest_details_view,
)
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.model_validation import ModelValidationCreate
from app.domain.program_run import (
    IdempotencyConflictError,
    ProgramRunConcurrencyError,
    ProgramRunStatus,
    ProgramRunTransitionError,
)
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.infrastructure.program_runs.backtest_provenance import read_backtest_provenance
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.console import events as console_events
from app.infrastructure.program_runs.console import list_runs
from app.infrastructure.program_runs.fixed_backtest import (
    list_market_references,
    submit_fixed_backtest,
)
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.model_validation import submit_model_validation
from app.infrastructure.program_runs.recovery import restore_projection
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
    result_contract,
    result_projection,
    summary,
)
from app.infrastructure.program_runs.strategy import (
    require_run_result_access,
    require_run_source_access,
)
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models import User
from app.schemas.data_preparation import DataPreparationCreate, DataPreparationOptionsRead
from app.schemas.program_run import ProgramRunRead
from app.schemas.risk_execution import (
    CancelExecutionRequest,
    RecoveryExecutionRequest,
    RiskExecutionCreate,
    RiskExecutionRead,
)
from app.schemas.run_console import (
    ExecutionEnvironmentRead,
    RunConsoleDetail,
    RunConsoleEvents,
    RunConsolePage,
)
from app.schemas.strategy_comparison import (
    StrategyComparisonRead,
    StrategyReviewRead,
    StrategyReviewSave,
)

router = APIRouter(prefix="/program-runs", tags=["program-runs"])
CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


def response_for(record: ExecutionRecord, reused: bool = False) -> RiskExecutionRead:
    return RiskExecutionRead(
        operation=record.run.runner.name,  # type: ignore[arg-type]
        run=ProgramRunRead.model_validate(record.run),
        reused=reused,
        dispatch_status=record.dispatch_status,  # type: ignore[arg-type]
        result_projection=record.result_projection,
        persist_result=record.persist_result,
        recovery_attempts=record.recovery_attempts,
        projection_version=record.projection_version,
        result_reference=summary(record.result_reference),
        input_snapshot=json.loads(record.input_json),
        environment_snapshot=json.loads(record.environment_json),
    )


@router.get(
    "/environments",
    response_model=list[ExecutionEnvironmentRead],
    summary="查看允许登记的源码执行环境",
)
def environments(user: CurrentUser) -> list[ExecutionEnvironmentRead]:
    if not user.is_active:
        raise HTTPException(403, "当前用户不可查看执行环境。")
    try:
        settings = get_settings()
        return [
            ExecutionEnvironmentRead.model_validate(
                {
                    **item,
                    "execution_enabled": settings.program_run_dispatch_enabled,
                    "result_storage_available": settings.program_run_result_root is not None,
                }
            )
            for item in FixedEnvironmentCatalog().entries()
        ]
    except ExecutionEnvironmentError as error:
        raise HTTPException(503, str(error)) from error


@router.get(
    "/data-preparations/options",
    response_model=DataPreparationOptionsRead,
    summary="查看本轮数据准备的受控来源",
)
def data_preparation_options(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    return preparation_options(db, user)


@router.post(
    "/data-preparations",
    response_model=RiskExecutionRead,
    status_code=202,
    summary="登记有限范围的离线数据准备",
)
def prepare_data(
    payload: DataPreparationCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> RiskExecutionRead:
    try:
        require_preparation_role(user)
        source = preparation_source(db, payload.source_id)
        catalog = FixedEnvironmentCatalog()
        environment = json.loads(catalog.resolve(payload.environment_profile_id))
        command = DataPreparationSubmission(
            freeze_preparation_input(
                source_id=source.id,
                source_revision=source.lock_version,
                symbols=tuple(payload.symbols),
                start=payload.start,
                end=payload.end,
                shared=payload.shared,
                execution_environment_id=environment["execution_environment_id"],
                plan_ids=payload.plan_ids,
                fixed_versions=payload.fixed_versions,
                observation_profile=payload.observation_profile,
                fixed_dataset_id=payload.fixed_dataset_id,
            ),
            payload.environment_profile_id,
            key,
        )
        record, reused = submit_execution(
            SqlExecutionRepository(db),
            catalog,
            owner=user.id,
            active=user.is_active,
            command=command,
            now=now_china(),
            queue=get_settings().celery_research_queue,
        )
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except IdempotencyConflictError as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except ExecutionEnvironmentError as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    response.status_code = 200 if reused else 202
    return response_for(record, reused)


@router.post("", response_model=RiskExecutionRead, status_code=202, summary="登记固定风险执行请求")
def submit(
    payload: RiskExecutionCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> RiskExecutionRead:
    try:
        record, reused = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner=user.id,
            active=user.is_active,
            command=payload.to_domain(idempotency_key),
            now=now_china(),
            queue=get_settings().celery_research_queue,
            storage_available=get_settings().program_run_result_root is not None,
        )
    except IdempotencyConflictError as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ExecutionEnvironmentError as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    response.status_code = 200 if reused else 202
    return response_for(record, reused)


@router.get("", response_model=RunConsolePage, summary="分页查看本人的程序运行")
def list_owned(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    before: Annotated[str | None, Query(max_length=256)] = None,
    status: ProgramRunStatus | None = None,
    operation: Literal[
        "risk.calculate",
        "data.prepare",
        "dataset.create",
        "dataset.check",
        "factor.evaluate",
        "strategy.run",
        "backtest.fixed",
        "model.baseline",
        "model.validate",
    ]
    | None = None,
    readable_results: bool = False,
    scope: Literal["attention", "search"] | None = None,
    q: Annotated[
        str | None, Query(min_length=1, max_length=96, pattern=r"^[^\x00-\x1f\x7f]+$")
    ] = None,
) -> RunConsolePage:
    try:
        return RunConsolePage.model_validate(
            list_runs(
                db,
                owner=user.id,
                active=user.is_active,
                now=now_china(),
                limit=limit,
                before=before,
                status=status.value if status else None,
                operation=operation,
                readable_results=readable_results,
                scope=scope,
                query=q,
            )
        )
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get(
    "/{run_id}/console", response_model=RunConsoleDetail, summary="读取本人运行的控制台投影"
)
def console(run_id: str, user: CurrentUser, db: DbSession) -> RunConsoleDetail:
    try:
        record = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=run_id
        )
        require_run_result_access(db, record)
        return RunConsoleDetail.model_validate(console_detail(record, now_china()))
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error


@router.get(
    "/{run_id}/events", response_model=RunConsoleEvents, summary="有界读取本人的脱敏运行事件"
)
def events(
    run_id: str,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    before: Annotated[str | None, Query(max_length=256)] = None,
) -> RunConsoleEvents:
    try:
        return RunConsoleEvents.model_validate(
            console_events(
                db,
                owner=user.id,
                active=user.is_active,
                run_id=run_id,
                limit=limit,
                before=before,
            )
        )
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/{run_id}", response_model=RiskExecutionRead, summary="读取本人运行及固定快照")
def detail(run_id: str, user: CurrentUser, db: DbSession) -> RiskExecutionRead:
    try:
        record = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=run_id
        )
        require_run_result_access(db, record)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    return response_for(record)


@router.post("/{run_id}/cancel", response_model=RiskExecutionRead, summary="请求取消本人运行")
def cancel(
    run_id: str, payload: CancelExecutionRequest, user: CurrentUser, db: DbSession
) -> RiskExecutionRead:
    try:
        require_run_result_access(
            db,
            query_execution(
                SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=run_id
            ),
        )
        record = request_cancellation(
            SqlExecutionRepository(db),
            owner=user.id,
            active=user.is_active,
            run_id=run_id,
            request_id=payload.request_id,
            reason=payload.reason,
            expected_version=payload.expected_version,
            now=now_china(),
        )
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (
        ProgramRunConcurrencyError,
        ProgramRunTransitionError,
        IdempotencyConflictError,
    ) as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return response_for(record)


@router.get("/{run_id}/result", summary="有界读取本人的长期运行结果")
def result(
    run_id: str,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    max_bytes: Annotated[int, Query(ge=1, le=32768)] = 32768,
) -> dict[str, Any]:
    record, value = read_saved_result(run_id, user, db, max_bytes=max_bytes)
    response.headers["Cache-Control"] = "private, no-store"
    return {
        "reference": summary(record.result_reference),
        "contract": result_contract(record),
        "result": result_projection(record, value),
    }


@router.get(
    "/{run_id}/backtest-overview",
    response_model=FixedBacktestOverviewRead,
    summary="从本人已保存的固定回测读取总览",
)
def backtest_overview(run_id: str, user: CurrentUser, db: DbSession) -> FixedBacktestOverviewRead:
    record, value = read_saved_result(
        run_id, user, db, max_bytes=32768, operation=BACKTEST_OPERATION
    )
    assert record.result_reference is not None
    try:
        return FixedBacktestOverviewRead(
            artifact_hash=str(record.result_reference["artifact_hash"]),
            overview=get_quant_gateway().describe_fixed_backtest(value),
        )
    except QuantGatewayArtifactError as error:
        raise HTTPException(410, str(error)) from error
    except (QuantGatewayDependencyError, QuantGatewayIncompatibleError) as error:
        raise HTTPException(503, str(error)) from error


@router.get(
    "/{run_id}/backtest-details",
    response_model=FixedBacktestDetailsRead,
    summary="有界读取本人固定回测明细和约束证据",
)
def backtest_details(
    run_id: str,
    user: CurrentUser,
    db: DbSession,
    section: DetailSection = "sessions",
    page: Annotated[int, Query(ge=1, le=MAX_DETAIL_PAGE)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_DETAIL_ROWS)] = 2,
) -> FixedBacktestDetailsRead:
    record, value = read_saved_result(
        run_id, user, db, max_bytes=32768, operation=BACKTEST_OPERATION
    )
    assert record.result_reference is not None
    try:
        return backtest_details_view(
            value,
            run_id=record.run.run_id,
            artifact_hash=str(record.result_reference["artifact_hash"]),
            section=section,
            page=page,
            page_size=page_size,
        )
    except (ValueError, TypeError, KeyError) as error:
        raise HTTPException(410, "已保存的回测制品未通过明细契约校验。") from error


@router.get(
    "/{run_id}/backtest-provenance",
    response_model=BacktestProvenanceRead,
    summary="追溯本人固定回测的策略、数据、执行及原生制品版本",
)
def backtest_provenance(
    run_id: UUID, response: Response, user: CurrentUser, db: DbSession
) -> BacktestProvenanceRead:
    record, value = read_saved_result(
        str(run_id), user, db, max_bytes=32768, operation=BACKTEST_OPERATION
    )
    try:
        result = read_backtest_provenance(db, record, value)
    except (ValueError, TypeError, KeyError) as error:
        raise HTTPException(410, "无法校验已保存回测的版本链。") from error
    response.headers["Cache-Control"] = "private, no-store"
    return result


@contextmanager
def strategy_comparison_errors() -> Iterator[None]:
    try:
        yield
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except StrategyComparisonConflict as error:
        raise HTTPException(409, str(error)) from error
    except ResultTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except ResultUnavailable as error:
        raise HTTPException(410, str(error)) from error
    except QuantGatewayArtifactError as error:
        raise HTTPException(410, str(error)) from error
    except (QuantGatewayDependencyError, QuantGatewayIncompatibleError) as error:
        raise HTTPException(503, str(error)) from error
    except IsolationUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get(
    "/{run_id}/strategy-comparison",
    response_model=StrategyComparisonRead,
    summary="比较本人两次固定策略回测",
)
def strategy_comparison(
    run_id: UUID, variant_run_id: UUID, user: CurrentUser, db: DbSession
) -> StrategyComparisonRead:
    service = StrategyComparisons(
        db, ManagedResults(get_settings().program_run_result_root), get_quant_gateway(), user=user
    )
    with strategy_comparison_errors():
        return service.compare(str(run_id), str(variant_run_id))


@router.put(
    "/{run_id}/strategy-comparison/review",
    response_model=StrategyReviewRead,
    summary="保存本人对固定策略比较的人工结论",
)
def save_strategy_review(
    run_id: UUID,
    variant_run_id: UUID,
    payload: StrategyReviewSave,
    user: CurrentUser,
    db: DbSession,
) -> StrategyReviewRead:
    service = StrategyComparisons(
        db, ManagedResults(get_settings().program_run_result_root), get_quant_gateway(), user=user
    )
    with strategy_comparison_errors():
        return service.save(str(run_id), str(variant_run_id), payload)


def read_saved_result(
    run_id: str, user: User, db: Session, *, max_bytes: int, operation: str | None = None
) -> tuple[ExecutionRecord, dict[str, Any]]:
    def check_access(record: ExecutionRecord) -> None:
        if operation is not None and record.run.runner.name != operation:
            raise ExecutionNotFoundError("该运行没有固定回测结果。")
        require_run_result_access(db, record)

    try:
        return query_result(
            SqlExecutionRepository(db),
            ManagedResults(get_settings().program_run_result_root),
            owner=user.id,
            active=user.is_active,
            run_id=run_id,
            max_bytes=max_bytes,
            check_access=check_access,
        )
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ResultTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except ResultUnavailable as error:
        raise HTTPException(410, str(error)) from error
    except IsolationUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get(
    "/{run_id}/fixed-backtest-markets",
    response_model=list[RealMarketOption],
    summary="列出本人策略可选择的固定归档行情",
)
def fixed_backtest_markets(
    run_id: UUID, user: CurrentUser, db: DbSession
) -> list[RealMarketOption]:
    try:
        source = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=str(run_id)
        )
        if (
            source.run.runner.name != STRATEGY_OPERATION
            or source.run.status != ProgramRunStatus.SUCCEEDED
        ):
            raise ExecutionNotFoundError("该运行没有可用于回测的策略信号。")
        if not {role.code for role in user.roles} & EDITORS:
            raise ExecutionForbiddenError("当前角色不可配置固定回测。")
        require_run_result_access(db, source)
        return list_market_references(db, user.id)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(410, "已授权的归档引用不满足固定行情契约。") from error


@router.post(
    "/{run_id}/fixed-backtests",
    response_model=RiskExecutionRead,
    status_code=202,
    summary="从本人策略信号发起固定模拟回测",
)
def create_fixed_backtest(
    run_id: str,
    payload: FixedBacktestCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> RiskExecutionRead:
    try:
        source = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=run_id
        )
        if not {role.code for role in user.roles} & EDITORS:
            raise ExecutionForbiddenError("当前角色不可配置固定回测。")
        record, reused = submit_fixed_backtest(db, source, payload, key)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except IdempotencyConflictError as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except (ResultUnavailable, ResultTooLarge, QuantGatewayArtifactError) as error:
        raise HTTPException(410, "策略原生制品缺失、超出容量或完整性校验失败。") from error
    except (
        ExecutionEnvironmentError,
        IsolationUnavailable,
        QuantGatewayDependencyError,
        QuantGatewayIncompatibleError,
    ) as error:
        raise HTTPException(503, str(error)) from error
    except (QuantGatewayInputError, ValueError) as error:
        raise HTTPException(422, str(error)) from error
    response.status_code = 200 if reused else 202
    return response_for(record, reused)


@router.get(
    "/{run_id}/model-validations",
    response_model=RunConsolePage,
    summary="分页查看本人固定基线的开发验证",
)
def model_validations(
    run_id: UUID,
    user: CurrentUser,
    db: DbSession,
    before: Annotated[str | None, Query(max_length=256)] = None,
) -> RunConsolePage:
    try:
        source = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=str(run_id)
        )
        if source.run.runner.name != BASELINE_OPERATION:
            raise ExecutionNotFoundError("未找到该基线运行。")
        require_run_result_access(db, source)
        return RunConsolePage.model_validate(
            list_runs(
                db,
                owner=user.id,
                active=user.is_active,
                now=now_china(),
                limit=20,
                before=before,
                status=None,
                operation=VALIDATION_OPERATION,
                domain_ref=str(run_id),
            )
        )
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post(
    "/{run_id}/model-validations",
    response_model=RiskExecutionRead,
    status_code=202,
    summary="从本人已保存基线发起开发验证",
)
def create_model_validation(
    run_id: UUID,
    payload: ModelValidationCreate,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> RiskExecutionRead:
    try:
        source = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=str(run_id)
        )
        record, reused = submit_model_validation(db, source, payload.baseline_artifact_hash, key)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (IdempotencyConflictError, ProgramRunTransitionError) as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except ExecutionEnvironmentError as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    response.status_code = 200 if reused else 202
    return response_for(record, reused)


@router.post(
    "/{run_id}/retry",
    response_model=RiskExecutionRead,
    status_code=202,
    summary="按冻结输入新建本人重试运行",
)
def retry(
    run_id: str,
    payload: RecoveryExecutionRequest,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> RiskExecutionRead:
    try:
        parent = query_execution(
            SqlExecutionRepository(db), owner=user.id, active=user.is_active, run_id=run_id
        )
        if parent.run.automation_plan_ref is not None:
            check_automation_retry_slot(db, parent.run.automation_plan_ref, user.id, key)
        require_run_result_access(db, parent)
        require_run_source_access(db, parent, execute=True)
        if parent.run.runner.name == "data.prepare":
            require_preparation_role(user)
        record, reused = request_retry(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner=user.id,
            active=user.is_active,
            run_id=run_id,
            key=key,
            expected_version=payload.expected_version,
            now=now_china(),
            storage_available=get_settings().program_run_result_root is not None,
        )
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except ExecutionEnvironmentError as error:
        raise HTTPException(503, str(error)) from error
    except (
        ProgramRunConcurrencyError,
        ProgramRunTransitionError,
        IdempotencyConflictError,
    ) as error:
        db.rollback()
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    response.status_code = 200 if reused else 202
    return response_for(record, reused)


@router.post(
    "/{run_id}/restore-result",
    response_model=RiskExecutionRead,
    summary="通过公共 reader 修复本人结果投影",
)
def restore_result(
    run_id: str, payload: RecoveryExecutionRequest, user: CurrentUser, db: DbSession
) -> RiskExecutionRead:
    try:
        record, reused = restore_projection(
            sessionmaker(bind=db.get_bind()),
            ManagedResults(get_settings().program_run_result_root),
            owner=user.id,
            active=user.is_active,
            run_id=run_id,
            expected_version=payload.expected_version,
        )
        return response_for(record, reused)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (ProgramRunConcurrencyError, ProgramRunTransitionError) as error:
        raise HTTPException(409, str(error)) from error
    except ResultTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except ResultUnavailable as error:
        raise HTTPException(410, str(error)) from error
    except IsolationUnavailable as error:
        raise HTTPException(503, str(error)) from error
