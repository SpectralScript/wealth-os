"""私有研究项目及材料、量化引用的 HTTP 入口。"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments
from app.application.research_projects import ResearchProjects, ResearchResultUnavailable
from app.application.research_synthesis import ResearchSynthesis
from app.db.session import get_db
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import (
    ResearchEvidenceCreate,
    ResearchEvidencePage,
    ResearchEvidenceRead,
    ResearchHypothesisCreate,
    ResearchHypothesisFalsify,
    ResearchHypothesisPage,
    ResearchHypothesisRead,
    ResearchHypothesisSupersede,
)
from app.domain.research_projects import (
    ResearchMaterialAvailability,
    ResearchProjectCreate,
    ResearchProjectPage,
    ResearchProjectRead,
    ResearchReferenceCreate,
    ResearchReferencePage,
    ResearchReferenceRead,
)
from app.domain.research_synthesis import (
    ResearchConclusionCreate,
    ResearchConclusionDetail,
    ResearchConclusionPage,
    ResearchEventCreate,
    ResearchEventDetail,
    ResearchEventPage,
    ResearchInvalidation,
    ResearchReviewCommand,
)
from app.infrastructure.research.results import inspect_result
from app.models.auth import User

router = APIRouter(prefix="/research-projects", tags=["research-projects"])


@contextmanager
def research_project_errors() -> Iterator[None]:
    try:
        yield
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (IdempotencyConflictError, ResearchResultUnavailable) as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def research_projects(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ResearchProjects:
    with research_project_errors():
        return ResearchProjects(
            db,
            user.id,
            frozenset(role.code for role in user.roles),
            partial(inspect_result, db, user.id),
        )


Projects = Annotated[ResearchProjects, Depends(research_projects)]
RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


def research_judgments(projects: Projects) -> ResearchJudgments:
    return ResearchJudgments(projects)


Judgments = Annotated[ResearchJudgments, Depends(research_judgments)]


@router.get("", summary="分页查看本人的研究项目")
def list_research_projects(projects: Projects, cursor: UUID | None = None) -> ResearchProjectPage:
    return projects.list(cursor)


@router.post("", summary="登记本人研究项目")
def create_research_project(
    payload: ResearchProjectCreate,
    projects: Projects,
    key: RequestKey,
) -> ResearchProjectRead:
    with research_project_errors():
        return projects.create(payload, key)


@router.get("/{project_id}", summary="查看本人研究项目")
def get_research_project(project_id: UUID, projects: Projects) -> ResearchProjectRead:
    with research_project_errors():
        return projects.get(project_id)


@router.get("/{project_id}/references", summary="分页查询研究项目引用及当前状态")
def list_research_references(
    project_id: UUID,
    projects: Projects,
    cursor: UUID | None = None,
) -> ResearchReferencePage:
    with research_project_errors():
        return projects.references(project_id, cursor)


@router.post("/{project_id}/references", summary="登记外部材料或本人固定量化结果")
def add_research_reference(
    project_id: UUID,
    payload: ResearchReferenceCreate,
    projects: Projects,
) -> ResearchReferenceRead:
    with research_project_errors():
        return projects.add_reference(project_id, payload)


@router.put(
    "/{project_id}/references/{reference_id}/availability", summary="人工记录外部材料可用状态"
)
def set_research_material_availability(
    project_id: UUID,
    reference_id: UUID,
    payload: ResearchMaterialAvailability,
    projects: Projects,
) -> ResearchReferenceRead:
    with research_project_errors():
        return projects.change_reference_state(
            project_id, reference_id, "available" if payload.available else "unavailable"
        )


@router.put(
    "/{project_id}/references/{reference_id}/withdrawal", summary="撤回研究引用并保留原记录"
)
def withdraw_research_reference(
    project_id: UUID,
    reference_id: UUID,
    projects: Projects,
) -> ResearchReferenceRead:
    with research_project_errors():
        return projects.change_reference_state(project_id, reference_id, "withdrawn")


@router.get("/{project_id}/evidence", summary="分页查询项目的支持与反对证据")
def list_research_evidence(
    project_id: UUID, judgments: Judgments, cursor: UUID | None = None
) -> ResearchEvidencePage:
    with research_project_errors():
        return judgments.list_evidence(project_id, cursor)


@router.get("/{project_id}/evidence/{evidence_id}", summary="查询单条研究证据和当前来源状态")
def get_research_evidence(
    project_id: UUID, evidence_id: UUID, judgments: Judgments
) -> ResearchEvidenceRead:
    with research_project_errors():
        return judgments.get_evidence(project_id, evidence_id)


@router.post("/{project_id}/evidence", summary="登记事实、推论或观点的证据")
def add_research_evidence(
    project_id: UUID, payload: ResearchEvidenceCreate, judgments: Judgments, key: RequestKey
) -> ResearchEvidenceRead:
    with research_project_errors():
        return judgments.add_evidence(project_id, payload, key)


@router.get("/{project_id}/hypotheses", summary="分页查询假设及已保留的历史版本")
def list_research_hypotheses(
    project_id: UUID, judgments: Judgments, cursor: UUID | None = None
) -> ResearchHypothesisPage:
    with research_project_errors():
        return judgments.list_hypotheses(project_id, cursor)


@router.get("/{project_id}/hypotheses/{version_id}", summary="查询指定假设版本与期限和处置")
def get_research_hypothesis(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> ResearchHypothesisRead:
    with research_project_errors():
        return judgments.get_hypothesis(project_id, version_id)


@router.post("/{project_id}/hypotheses", summary="登记可证伪的研究假设")
def create_research_hypothesis(
    project_id: UUID, payload: ResearchHypothesisCreate, judgments: Judgments, key: RequestKey
) -> ResearchHypothesisRead:
    with research_project_errors():
        return judgments.save_hypothesis(project_id, payload, key)


@router.post(
    "/{project_id}/hypotheses/{version_id}/successor", summary="登记新版本并保留被取代版本"
)
def supersede_research_hypothesis(
    project_id: UUID,
    version_id: UUID,
    payload: ResearchHypothesisSupersede,
    judgments: Judgments,
    key: RequestKey,
) -> ResearchHypothesisRead:
    with research_project_errors():
        return judgments.save_hypothesis(project_id, payload, key, predecessor_id=version_id)


@router.put("/{project_id}/hypotheses/{version_id}/falsification", summary="记录人工证伪及依据")
def falsify_research_hypothesis(
    project_id: UUID, version_id: UUID, payload: ResearchHypothesisFalsify, judgments: Judgments
) -> ResearchHypothesisRead:
    with research_project_errors():
        return judgments.falsify(project_id, version_id, payload)


def research_synthesis(projects: Projects) -> ResearchSynthesis:
    return ResearchSynthesis(projects)


Synthesis = Annotated[ResearchSynthesis, Depends(research_synthesis)]


@router.get("/{project_id}/conclusions", summary="分页查询研究结论版本")
def list_research_conclusions(
    project_id: UUID, synthesis: Synthesis, cursor: UUID | None = None
) -> ResearchConclusionPage:
    with research_project_errors():
        return synthesis.list_conclusions(project_id, cursor)


@router.get("/{project_id}/conclusions/{item_id}", summary="回读结论依据及当前来源状态")
def get_research_conclusion(
    project_id: UUID, item_id: UUID, synthesis: Synthesis
) -> ResearchConclusionDetail:
    with research_project_errors():
        return synthesis.get_conclusion(project_id, item_id)


@router.post("/{project_id}/conclusions", summary="起草引用正反证据的研究结论版本")
def add_research_conclusion(
    project_id: UUID, payload: ResearchConclusionCreate, synthesis: Synthesis, key: RequestKey
) -> ResearchConclusionDetail:
    with research_project_errors():
        return synthesis.add_conclusion(project_id, payload, key)


@router.put("/{project_id}/conclusions/{item_id}/review", summary="人工批准或拒绝研究结论")
def review_research_conclusion(
    project_id: UUID, item_id: UUID, payload: ResearchReviewCommand, synthesis: Synthesis
) -> ResearchConclusionDetail:
    with research_project_errors():
        return synthesis.review_conclusion(project_id, item_id, payload)


@router.put("/{project_id}/conclusions/{item_id}/invalidation", summary="登记研究结论失效")
def invalidate_research_conclusion(
    project_id: UUID, item_id: UUID, payload: ResearchInvalidation, synthesis: Synthesis
) -> ResearchConclusionDetail:
    with research_project_errors():
        return synthesis.invalidate(project_id, item_id, payload.reason)


@router.get("/{project_id}/event-candidates", summary="分页查询人工事件候选")
def list_research_event_candidates(
    project_id: UUID, synthesis: Synthesis, cursor: UUID | None = None
) -> ResearchEventPage:
    with research_project_errors():
        return synthesis.list_events(project_id, cursor)


@router.get("/{project_id}/event-candidates/{item_id}", summary="回读事件事实与人工判断")
def get_research_event_candidate(
    project_id: UUID, item_id: UUID, synthesis: Synthesis
) -> ResearchEventDetail:
    with research_project_errors():
        return synthesis.get_event(project_id, item_id)


@router.post("/{project_id}/event-candidates", summary="登记人工整理的结构化事件候选")
def add_research_event_candidate(
    project_id: UUID, payload: ResearchEventCreate, synthesis: Synthesis, key: RequestKey
) -> ResearchEventDetail:
    with research_project_errors():
        return synthesis.add_event(project_id, payload, key)


@router.put("/{project_id}/event-candidates/{item_id}/review", summary="人工批准或拒绝事件候选")
def review_research_event_candidate(
    project_id: UUID, item_id: UUID, payload: ResearchReviewCommand, synthesis: Synthesis
) -> ResearchEventDetail:
    with research_project_errors():
        return synthesis.review_event(project_id, item_id, payload)
