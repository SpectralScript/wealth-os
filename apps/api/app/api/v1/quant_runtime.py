"""WealthQuant 单一量化权威入口。"""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_input_configurations
from app.api.schemas.factor_catalog import (
    FACTOR_IDENTIFIER_PATTERN,
    FACTOR_WINDOW_PATTERN,
    FactorCatalogRead,
    FactorDetailRead,
)
from app.api.schemas.prediction_research import PredictionFamilyRead
from app.api.v1.auth import get_current_user
from app.application.input_configuration import InputConfigurations
from app.application.jobs import QuantJobDispatchError, submit_quant_job_use_case
from app.application.quant_authority import (
    QuantAuthorityBlockedError,
    QuantCapability,
    build_quant_authority_report,
    require_quant_authority,
)
from app.application.quant_gateway import (
    QuantArtifactReference,
    QuantDataCatalogRequest,
    QuantDataReadRequest,
    QuantExperimentDefinitionRequest,
    QuantFactorRiskRequest,
    QuantGateway,
    QuantGatewayDependencyError,
    QuantGatewayError,
    QuantGatewayInputError,
    QuantLinearConstraint,
    QuantModelApproval,
    QuantModelTransitionRequest,
    QuantOptimizationEngine,
    QuantOptimizationRequest,
    QuantResearchRunResult,
    QuantRiskRequest,
    QuantVectorbtScreenRequest,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.advantage_research import AtlasFactorCardRead
from app.domain.trading_edge import (
    EarningsValuationRead,
    EarningsValuationScenario,
    ExpectancyRead,
    ExpectancyScenario,
    FundamentalRepricingRead,
    FundamentalRepricingScenario,
    ResidualReturnRead,
    ResidualReturnScenario,
)
from app.infrastructure.wealth_quant.advantage_research import factor_cards
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models import User
from app.schemas.job import JobRunRead
from app.schemas.quant_runtime import (
    QuantArtifactManifestRead,
    QuantArtifactReferenceCreate,
    QuantArtifactValueRead,
    QuantAuthorityRead,
    QuantCapabilityAuthorityRead,
    QuantDataReadCreate,
    QuantDataReadResponse,
    QuantDataSnapshotRead,
    QuantExperimentCreate,
    QuantExperimentRead,
    QuantFactorRiskCreate,
    QuantFactorRiskRead,
    QuantJobCreate,
    QuantModelRegistrationRead,
    QuantModelTransitionCreate,
    QuantOptimizationCreate,
    QuantOptimizationRead,
    QuantResearchRunRead,
    QuantRiskCreate,
    QuantRiskRead,
    QuantVectorbtScreenCreate,
    QuantVectorbtScreenRead,
)
from app.services.jobs import JobIdempotencyConflictError
from app.workers.dispatcher import JobDispatcher, get_job_dispatcher

router = APIRouter(prefix="/quant", tags=["quant-runtime"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Gateway = Annotated[QuantGateway, Depends(get_quant_gateway)]
Dispatcher = Annotated[JobDispatcher, Depends(get_job_dispatcher)]
IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", max_length=128),
]


@router.post("/trading-edge/expectancy", summary="演示成本后的单笔交易期望")
def preview_trade_expectancy(
    scenario: ExpectancyScenario, _current_user: CurrentUser, gateway: Gateway
) -> ExpectancyRead:
    try:
        return gateway.simulate_trade_expectancy(scenario)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error


@router.post("/trading-edge/earnings-valuation", summary="演示盈利、估值与现金股息的收益拆解")
def preview_earnings_valuation(
    scenario: EarningsValuationScenario, _current_user: CurrentUser, gateway: Gateway
) -> EarningsValuationRead:
    try:
        return gateway.simulate_earnings_valuation(scenario)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error


@router.post("/trading-edge/fundamental-repricing", summary="演示产业重估情景与隐含盈利要求")
def preview_fundamental_repricing(
    scenario: FundamentalRepricingScenario, _current_user: CurrentUser, gateway: Gateway
) -> FundamentalRepricingRead:
    try:
        return gateway.simulate_fundamental_repricing(scenario)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error


@router.post("/trading-edge/residual-return", summary="演示共同因素与累计残差收益")
def preview_residual_return(
    scenario: ResidualReturnScenario, _current_user: CurrentUser, gateway: Gateway
) -> ResidualReturnRead:
    try:
        return gateway.simulate_residual_return(scenario)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error


@router.get("/factor-research-cards", summary="查看统一变量角色及因子研究卡片")
def list_factor_research_cards(_current_user: CurrentUser) -> list[AtlasFactorCardRead]:
    try:
        return factor_cards()
    except QuantGatewayDependencyError as error:
        raise _factor_catalog_error(error) from error


@router.get("/prediction-research", summary="查看模型族及研究任务目录")
def prediction_research(_current_user: CurrentUser) -> list[PredictionFamilyRead]:
    from app.infrastructure.wealth_quant.prediction_research import catalog

    try:
        return [PredictionFamilyRead.model_validate(family) for family in catalog()]
    except QuantGatewayDependencyError as error:
        raise _factor_catalog_error(error) from error


@router.get("/factors", response_model=FactorCatalogRead, summary="查看因子目录")
def list_factor_catalog(
    _current_user: CurrentUser, gateway: Gateway,
    inputs: Annotated[InputConfigurations, Depends(get_input_configurations)],
    research_inputs: bool = False,
) -> FactorCatalogRead:
    try:
        result = gateway.list_factors()
    except QuantGatewayError as error:
        raise _factor_catalog_error(error) from error
    catalog = FactorCatalogRead.model_validate(result)
    if research_inputs:
        principal = CatalogPrincipal(
            f"user:{_current_user.id}", frozenset(role.code for role in _current_user.roles),
        )
        from app.infrastructure.wealth_quant.factor_daily import daily_summaries

        catalog.evaluation_missing_inputs = inputs.factor_input_readiness(principal)
        catalog.daily_evaluations = daily_summaries(
            inputs.factor_scope(principal), result, catalog.evaluation_missing_inputs,
        )
    return catalog


@router.get("/factors/{name}", response_model=FactorDetailRead, summary="查看因子定义与依赖")
def get_factor_detail(
    name: Annotated[str, Path(min_length=1, max_length=128, pattern=FACTOR_IDENTIFIER_PATTERN)],
    _current_user: CurrentUser,
    gateway: Gateway,
    window: Annotated[str | None, Query(pattern=FACTOR_WINDOW_PATTERN)] = None,
    value_transform: Annotated[Literal["log", "log1p"] | None, Query()] = None,
) -> FactorDetailRead:
    try:
        result = (
            gateway.describe_factor(name, window=window, value_transform=value_transform)
            if window or value_transform else gateway.describe_factor(name)
        )
    except QuantGatewayInputError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except QuantGatewayError as error:
        raise _factor_catalog_error(error) from error
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="当前 WealthQuant 未登记该因子。"
        )
    return FactorDetailRead.model_validate(result)


def _factor_catalog_error(error: QuantGatewayError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"code": error.code, "message": str(error)},
    )


@router.get(
    "/authority",
    response_model=QuantAuthorityRead,
    summary="查看单一量化权威状态",
)
def get_quant_authority(
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantAuthorityRead:
    report = build_quant_authority_report(get_settings(), gateway)
    return QuantAuthorityRead(
        schema_version=report.schema_version,
        environment=report.environment,
        authority=report.authority,
        package_version=report.package_version,
        public_api_version=report.public_api_version,
        compatible=report.compatible,
        capabilities=[
            QuantCapabilityAuthorityRead(
                capability=item.capability.value,
                selected_backend=item.selected_backend,
                ready=item.ready,
                blockers=list(item.blockers),
                required_public_capability=item.required_public_capability,
                required_optional_dependencies=list(item.required_optional_dependencies),
            )
            for item in report.capabilities
        ],
        excluded_platform_responsibilities=list(report.excluded_platform_responsibilities),
    )


@router.get(
    "/data/snapshots",
    response_model=list[QuantDataSnapshotRead],
    summary="列出 WealthQuant 数据快照",
)
def get_quant_data_snapshots(
    _current_user: CurrentUser,
    gateway: Gateway,
    layer: str | None = None,
    asset_key: str | None = None,
    as_of_lte: datetime | None = None,
    include_quarantine: bool = False,
    limit: Annotated[int, Query(ge=1, le=1_000)] = 100,
) -> list[QuantDataSnapshotRead]:
    _require(gateway, QuantCapability.DATA_SNAPSHOT_READ)
    try:
        results = gateway.list_data_snapshots(
            QuantDataCatalogRequest(
                layer=layer,
                asset_key=asset_key,
                as_of_lte=as_of_lte,
                include_quarantine=include_quarantine,
                limit=limit,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return [QuantDataSnapshotRead.model_validate(item) for item in results]


@router.post(
    "/data/read",
    response_model=QuantDataReadResponse,
    summary="有界读取 WealthQuant 数据快照",
)
def read_quant_data_snapshot(
    payload: QuantDataReadCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantDataReadResponse:
    _require(gateway, QuantCapability.DATA_SNAPSHOT_READ)
    try:
        result = gateway.read_data_snapshot(
            QuantDataReadRequest(
                contract=payload.contract,
                snapshot_id=payload.snapshot_id,
                partition_keys=tuple(payload.partition_keys),
                columns=tuple(payload.columns),
                effective_start=payload.effective_start,
                effective_end=payload.effective_end,
                known_at_lte=payload.known_at_lte,
                ingested_at_lte=payload.ingested_at_lte,
                max_rows=payload.max_rows,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantDataReadResponse.model_validate(result)


@router.post(
    "/experiments",
    response_model=QuantExperimentRead,
    status_code=status.HTTP_201_CREATED,
    summary="定义 WealthQuant 实验",
)
def create_quant_experiment(
    payload: QuantExperimentCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantExperimentRead:
    _require(gateway, QuantCapability.EXPERIMENT_REGISTRY)
    try:
        result = gateway.define_experiment(
            QuantExperimentDefinitionRequest(
                experiment_id=payload.experiment_id,
                name=payload.name,
                objective=payload.objective,
                tags=tuple(payload.tags),
                created_at=payload.created_at,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantExperimentRead.model_validate(result)


@router.get(
    "/experiments/{experiment_id}/runs",
    response_model=list[QuantResearchRunRead],
    summary="列出 WealthQuant 实验运行",
)
def get_quant_research_runs(
    experiment_id: str,
    _current_user: CurrentUser,
    gateway: Gateway,
    metric_name: str | None = None,
    split: str = "validation",
    minimize: bool = False,
) -> list[QuantResearchRunRead]:
    _require(gateway, QuantCapability.EXPERIMENT_REGISTRY)
    try:
        results = (
            gateway.list_research_runs(experiment_id)
            if metric_name is None
            else gateway.compare_research_runs(
                experiment_id,
                metric_name=metric_name,
                split=split,
                minimize=minimize,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return [_research_run_response(item) for item in results]


@router.get(
    "/experiments/{experiment_id}/runs/{run_id}",
    response_model=QuantResearchRunRead,
    summary="读取单个 WealthQuant 实验运行",
)
def get_quant_research_run(
    experiment_id: str,
    run_id: str,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantResearchRunRead:
    _require(gateway, QuantCapability.EXPERIMENT_REGISTRY)
    try:
        result = gateway.get_research_run(experiment_id, run_id)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return _research_run_response(result)


@router.post(
    "/artifacts/inspect",
    response_model=QuantArtifactManifestRead,
    summary="检查 WealthQuant 制品清单",
)
def inspect_quant_artifact(
    payload: QuantArtifactReferenceCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantArtifactManifestRead:
    _require(gateway, QuantCapability.ARTIFACT_READ)
    try:
        result = gateway.inspect_artifact(_artifact_reference(payload))
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantArtifactManifestRead(
        reference=_artifact_dict(result.reference),
        created_at=result.created_at,
        metadata=dict(result.metadata),
    )


@router.post(
    "/artifacts/read-json",
    response_model=QuantArtifactValueRead,
    summary="读取安全 JSON WealthQuant 制品",
)
def read_quant_artifact_json(
    payload: QuantArtifactReferenceCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantArtifactValueRead:
    _require(gateway, QuantCapability.ARTIFACT_READ)
    try:
        result = gateway.read_artifact_json(_artifact_reference(payload))
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantArtifactValueRead(
        reference=_artifact_dict(result.reference),
        value=result.value,
    )


@router.post(
    "/risk/covariance",
    response_model=QuantRiskRead,
    summary="计算 WealthQuant 协方差风险",
)
def calculate_quant_risk(
    payload: QuantRiskCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantRiskRead:
    _require(gateway, QuantCapability.RISK_PROJECTION)
    try:
        result = gateway.calculate_risk(
            QuantRiskRequest(covariance=payload.covariance, weights=payload.weights)
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantRiskRead.model_validate(result)


@router.post(
    "/risk/factor",
    response_model=QuantFactorRiskRead,
    summary="估计 WealthQuant 线性因子风险",
)
def calculate_quant_factor_risk(
    payload: QuantFactorRiskCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantFactorRiskRead:
    _require(gateway, QuantCapability.FACTOR_RISK)
    try:
        result = gateway.estimate_factor_risk(
            QuantFactorRiskRequest(
                asset_returns=payload.asset_returns,
                factor_returns=payload.factor_returns,
                ridge=payload.ridge,
                minimum_observations=payload.minimum_observations,
                annualization_factor=payload.annualization_factor,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantFactorRiskRead.model_validate(result)


@router.post(
    "/portfolio/optimize",
    response_model=QuantOptimizationRead,
    summary="执行 WealthQuant 组合优化",
)
def optimize_quant_portfolio(
    payload: QuantOptimizationCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantOptimizationRead:
    _require(gateway, QuantCapability.PORTFOLIO_OPTIMIZATION)
    try:
        result = gateway.optimize(
            QuantOptimizationRequest(
                covariance=payload.covariance,
                anchor_weights=payload.anchor_weights,
                asset_bounds=payload.asset_bounds,
                max_turnover=payload.max_turnover,
                l2_gamma=payload.l2_gamma,
                linear_constraints=tuple(
                    QuantLinearConstraint(**item.model_dump())
                    for item in payload.linear_constraints
                ),
                engine=QuantOptimizationEngine(payload.engine),
                solver=payload.solver,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantOptimizationRead.model_validate(result)


@router.get(
    "/models/{model_id}/versions/{model_version}",
    response_model=QuantModelRegistrationRead,
    summary="读取 WealthQuant 当前模型登记",
)
def get_quant_model_registration(
    model_id: str,
    model_version: str,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantModelRegistrationRead:
    _require(gateway, QuantCapability.MODEL_TRAINING)
    try:
        result = gateway.get_model_registration(model_id, model_version)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantModelRegistrationRead.model_validate(result)


@router.get(
    "/models/{model_id}/versions/{model_version}/history",
    response_model=list[QuantModelRegistrationRead],
    summary="列出 WealthQuant 模型登记事件链",
)
def get_quant_model_registration_history(
    model_id: str,
    model_version: str,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> list[QuantModelRegistrationRead]:
    _require(gateway, QuantCapability.MODEL_TRAINING)
    try:
        results = gateway.list_model_registration_history(model_id, model_version)
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return [QuantModelRegistrationRead.model_validate(item) for item in results]


@router.post(
    "/models/{model_id}/versions/{model_version}/transitions",
    response_model=QuantModelRegistrationRead,
    summary="迁移 WealthQuant 模型登记状态",
    description="人工批准由当前 WealthOS 用户授权，但唯一模型事件链写入 WealthQuant。",
)
def transition_quant_model(
    model_id: str,
    model_version: str,
    payload: QuantModelTransitionCreate,
    current_user: CurrentUser,
    gateway: Gateway,
) -> QuantModelRegistrationRead:
    _require(gateway, QuantCapability.MODEL_TRAINING)
    approval = (
        None
        if payload.target != "approved"
        else QuantModelApproval(
            actor_ref=f"wealth-os-user:{current_user.id}",
            purpose=payload.purpose or "",
            approved_at=payload.created_at,
            valid_until=payload.valid_until or payload.created_at,
            rollback_model_version=payload.rollback_model_version,
        )
    )
    try:
        result = gateway.transition_model(
            QuantModelTransitionRequest(
                model_id=model_id,
                model_version=model_version,
                target=payload.target,
                created_at=payload.created_at,
                expected_registration_hash=payload.expected_registration_hash,
                approval=approval,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantModelRegistrationRead.model_validate(result)


@router.post(
    "/backtests/vectorbt-screens",
    response_model=QuantVectorbtScreenRead,
    summary="执行 WealthQuant vectorbt 快速筛选",
)
def run_quant_vectorbt_screen(
    payload: QuantVectorbtScreenCreate,
    _current_user: CurrentUser,
    gateway: Gateway,
) -> QuantVectorbtScreenRead:
    _require(gateway, QuantCapability.VECTORBT_SCREEN)
    try:
        result = gateway.screen_vectorbt(
            QuantVectorbtScreenRequest(
                close=payload.close,
                entries=payload.entries,
                exits=payload.exits,
                fees=payload.fees,
                frequency=payload.frequency,
            )
        )
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    return QuantVectorbtScreenRead.model_validate(result)


@router.post(
    "/jobs",
    response_model=JobRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="提交 WealthQuant 原生长任务",
)
def create_quant_job(
    payload: QuantJobCreate,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
    gateway: Gateway,
    idempotency_key: IdempotencyKey = None,
) -> JobRunRead:
    try:
        job = submit_quant_job_use_case(
            db,
            user_id=current_user.id,
            job_type=payload.job_type,
            payload=payload.payload,
            idempotency_key=idempotency_key,
            dispatcher=dispatcher,
            quant_gateway=gateway,
        )
    except QuantAuthorityBlockedError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except QuantGatewayError as error:
        raise _gateway_http_error(error) from error
    except JobIdempotencyConflictError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except QuantJobDispatchError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"message": str(error), "job_id": error.job_id},
        ) from error
    response.headers["Location"] = f"{get_settings().api_v1_prefix}/jobs/{job.id}"
    return job


def _require(gateway: QuantGateway, capability: QuantCapability) -> None:
    try:
        require_quant_authority(get_settings(), gateway, capability)
    except QuantAuthorityBlockedError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


def _gateway_http_error(error: QuantGatewayError) -> HTTPException:
    code = (
        status.HTTP_503_SERVICE_UNAVAILABLE
        if isinstance(error, QuantGatewayDependencyError)
        else status.HTTP_502_BAD_GATEWAY
    )
    return HTTPException(status_code=code, detail=str(error))


def _artifact_reference(payload: QuantArtifactReferenceCreate) -> QuantArtifactReference:
    return QuantArtifactReference(**payload.model_dump())


def _artifact_dict(value: QuantArtifactReference) -> dict[str, Any]:
    return {
        "artifact_hash": value.artifact_hash,
        "kind": value.kind,
        "media_type": value.media_type,
        "byte_count": value.byte_count,
        "locator": value.locator,
        "manifest_hash": value.manifest_hash,
    }


def _research_run_response(value: QuantResearchRunResult) -> QuantResearchRunRead:
    return QuantResearchRunRead(
        run_id=value.run_id,
        experiment_id=value.experiment_id,
        dataset_snapshot_id=value.dataset_snapshot_id,
        status=value.status,
        run_hash=value.run_hash,
        completed_at=value.completed_at,
        metrics=[
            {
                "name": metric.name,
                "split": metric.split,
                "value": metric.value,
                "direction": metric.direction,
            }
            for metric in value.metrics
        ],
        artifacts=[_artifact_dict(artifact) for artifact in value.artifacts],
        failure_code=value.failure_code,
        failure_message=value.failure_message,
    )
