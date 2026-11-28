"""本人策略版本与受管制品目录。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal, require_market_viewer
from app.api.schemas.strategy_versions import (
    StrategyAvailabilityUpdate,
    StrategyDirectoryRead,
    StrategyRegistration,
    StrategyVersionRead,
)
from app.api.v1.auth import get_current_user
from app.api.v1.model_comparisons import comparison_errors
from app.api.v1.research_projects import Synthesis
from app.application.model_adoptions import ModelAdoptions
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.quant_gateway import QuantGateway, QuantGatewayError, QuantGatewayInputError
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_certification_examples import certification_example
from app.application.strategy_evidence import StrategyEvidenceReviews
from app.application.strategy_routing import StrategyResearchRouting
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.model_adoption import ModelDecisionCommand, ModelDecisionPage, ModelDecisionRead
from app.domain.strategy_applications import StrategyApplicationConflict
from app.domain.strategy_certification import (
    CertificationExport,
    CertificationFinding,
    CertificationPlan,
    CertificationRegistration,
    CertificationSubmission,
)
from app.domain.strategy_evidence import StrategyEvidenceCommand, StrategyEvidenceRead
from app.domain.strategy_routing import StrategyResearchRoute
from app.domain.strategy_versions import StrategyPackageError, StrategyPackageMissing
from app.infrastructure.program_runs.results import ManagedResults
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.market_environment import (
    read_market_environment,
    refresh_market_environment,
)
from app.infrastructure.wealth_quant.research_market import routing_market_facts
from app.models import User

router = APIRouter(prefix="/strategy-versions", tags=["strategy-versions"])


def directory(
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]
) -> StrategyVersions:
    return StrategyVersions(
        db,
        StrategyPackages(get_settings().strategy_package_root),
        owner=user.id,
        roles=frozenset(role.code for role in user.roles),
    )


Directory = Annotated[StrategyVersions, Depends(directory)]


@contextmanager
def version_errors() -> Iterator[None]:
    try:
        yield
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (ExecutionNotFoundError, StrategyPackageMissing) as error:
        raise HTTPException(404, str(error)) from error
    except StrategyVersionConflict as error:
        raise HTTPException(409, str(error)) from error
    except StrategyPackageError as error:
        raise HTTPException(503, str(error)) from error


@router.get("", summary="查看本人策略版本和已验真的受管制品")
def list_versions(
    service: Directory, offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0
) -> StrategyDirectoryRead:
    return StrategyDirectoryRead.model_validate(service.list(offset))


@router.post("", summary="登记本人固定策略版本")
def register(payload: StrategyRegistration, service: Directory) -> StrategyVersionRead:
    with version_errors():
        return StrategyVersionRead.model_validate(service.register(payload.artifact_id))


@router.put("/{version_id}/availability", summary="启用或禁用本人策略版本")
def set_availability(
    version_id: UUID, payload: StrategyAvailabilityUpdate, service: Directory
) -> StrategyVersionRead:
    with version_errors():
        return StrategyVersionRead.model_validate(
            service.set_enabled(
                str(version_id),
                enabled=payload.enabled,
                revision=payload.revision,
            )
        )


def evidence_reviews(service: Directory, research: Synthesis) -> StrategyEvidenceReviews:
    return StrategyEvidenceReviews(service, research)


EvidenceReviews = Annotated[StrategyEvidenceReviews, Depends(evidence_reviews)]


@router.get(
    "/research-route",
    dependencies=[Depends(require_market_viewer)],
    summary="按已确认市场状态和实证结论读取 V5.0 策略研究路由",
)
def get_research_route(
    service: EvidenceReviews,
    background_tasks: BackgroundTasks,
) -> StrategyResearchRoute:
    snapshot, refresh = read_market_environment()
    if refresh:
        background_tasks.add_task(refresh_market_environment)
    return StrategyResearchRouting(service).read(routing_market_facts(snapshot))


@router.get("/{version_id}/evidence-review", summary="查看固定策略版本的实证复核和候选资格")
def get_evidence_review(
    version_id: UUID, service: EvidenceReviews, before: Annotated[int | None, Query(ge=1)] = None
) -> StrategyEvidenceRead:
    with version_errors():
        return service.get(version_id, before)


@router.put("/{version_id}/evidence-review", summary="保存固定策略版本的人工实证复核")
def save_evidence_review(
    version_id: UUID, command: StrategyEvidenceCommand, service: EvidenceReviews
) -> StrategyEvidenceRead:
    with version_errors():
        return service.save(version_id, command)


CertificationGateway = Annotated[QuantGateway, Depends(get_quant_gateway)]


@contextmanager
def certification_errors() -> Iterator[None]:
    with version_errors():
        try:
            yield
        except QuantGatewayInputError as exc:
            raise HTTPException(422, str(exc)) from exc
        except QuantGatewayError as exc:
            raise HTTPException(503, "认证计算环境暂不可用，请核对量化源码。") from exc


@router.get("/{version_id}/certification/example", summary="查看隔离的认证计算合成示例")
def get_certification_example(
    version_id: UUID,
    service: EvidenceReviews,
    gateway: CertificationGateway,
) -> CertificationFinding:
    with certification_errors():
        service.versions.owned(str(version_id))
        return certification_example(gateway)


@router.put("/{version_id}/certification/plan", summary="冻结策略认证的验证区间、参数和阈值")
def register_certification(
    version_id: UUID,
    command: CertificationPlan,
    service: EvidenceReviews,
    gateway: CertificationGateway,
) -> CertificationRegistration:
    with certification_errors():
        return service.certifications.register(version_id, command, gateway)


@router.post("/{version_id}/certification/result", summary="提交一次冻结验证并计算八项审查")
def submit_certification(
    version_id: UUID,
    command: CertificationSubmission,
    service: EvidenceReviews,
    gateway: CertificationGateway,
) -> CertificationFinding:
    with certification_errors():
        return service.certifications.submit(version_id, command, gateway)


@router.get("/{version_id}/certification/export", summary="导出本人冻结方案、回执和重算输入")
def export_certification(version_id: UUID, service: EvidenceReviews) -> CertificationExport:
    with version_errors():
        return service.certifications.export(version_id)


def model_adoptions(
    service: Directory,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> ModelAdoptions:
    if not principal.roles:
        raise HTTPException(403, "当前账号无权查看策略模型决定。")
    return ModelAdoptions(
        service, principal, ManagedResults(get_settings().program_run_result_root)
    )


Adoptions = Annotated[ModelAdoptions, Depends(model_adoptions)]


@router.get("/{version_id}/model-decisions", summary="查看策略版本的模型采用与回滚记录")
def model_decisions(
    version_id: UUID, service: Adoptions, before: Annotated[int | None, Query(ge=1)] = None
) -> ModelDecisionPage:
    with comparison_errors():
        try:
            return service.list(version_id, before)
        except StrategyApplicationConflict as error:
            raise HTTPException(409, str(error)) from error


@router.post("/{version_id}/model-decisions", status_code=201, summary="保存策略版本的人工模型决定")
def decide_model(
    version_id: UUID, command: ModelDecisionCommand, service: Adoptions
) -> ModelDecisionRead:
    with comparison_errors():
        try:
            return service.decide(version_id, command)
        except StrategyApplicationConflict as error:
            raise HTTPException(409, str(error)) from error
