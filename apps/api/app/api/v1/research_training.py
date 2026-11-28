"""个人研究训练工作台及历史盲测。"""

from uuid import UUID

from fastapi import APIRouter

from app.api.v1.research_projects import Projects, RequestKey, research_project_errors
from app.application.research_training import ResearchTraining
from app.core.time import now_china
from app.domain.research_training import (
    CaseType,
    ErrorCode,
    TrainingAttemptPage,
    TrainingAttemptRead,
    TrainingImport,
    TrainingImportRead,
    TrainingJudgment,
    TrainingMilestoneRead,
    TrainingMilestoneSubmit,
    TrainingOrigin,
    TrainingOverview,
    TrainingReview,
    TrainingStart,
    TrainingState,
)
from app.domain.strategy_routing import SubStrategyCode

router = APIRouter(prefix="/research-training", tags=["research-training"])


@router.get("", summary="查看学习路线、阶段成果及案例覆盖")
def get_training(projects: Projects) -> TrainingOverview:
    with research_project_errors():
        return ResearchTraining(projects).overview()


@router.post("/library", summary="导入已冻结的全部历史候选")
def import_training_library(payload: TrainingImport, projects: Projects) -> TrainingImportRead:
    with research_project_errors():
        return ResearchTraining(projects).import_cohort(payload)


@router.get("/attempts", summary="按策略、状态和案例类型查找本人练习")
def list_training_attempts(
    projects: Projects,
    strategy: SubStrategyCode | None = None,
    state: TrainingState | None = None,
    origin: TrainingOrigin | None = None,
    case_type: CaseType | None = None,
    error_code: ErrorCode | None = None,
    cursor: UUID | None = None,
) -> TrainingAttemptPage:
    with research_project_errors():
        return ResearchTraining(projects).list_attempts(
            strategy, state, origin, case_type, error_code, cursor
        )


@router.post("/attempts", status_code=201, summary="抽取一个尚未练习的匿名案例")
def start_training_attempt(
    payload: TrainingStart,
    projects: Projects,
    key: RequestKey,
) -> TrainingAttemptRead:
    with research_project_errors():
        return ResearchTraining(projects).start(payload, key, now_china())


@router.get("/attempts/{identifier}", summary="读取本人练习及当前可见资料")
def get_training_attempt(identifier: UUID, projects: Projects) -> TrainingAttemptRead:
    with research_project_errors():
        return ResearchTraining(projects).get(identifier)


@router.put("/attempts/{identifier}/judgment", summary="锁定当时判断、失败条件及反馈窗口")
def record_training_judgment(
    identifier: UUID,
    payload: TrainingJudgment,
    projects: Projects,
) -> TrainingAttemptRead:
    with research_project_errors():
        return ResearchTraining(projects).judge(identifier, payload, now_china())


@router.put("/attempts/{identifier}/reveal", summary="解封已完成判断的后续行情及结果")
def reveal_training_outcome(identifier: UUID, projects: Projects) -> TrainingAttemptRead:
    with research_project_errors():
        return ResearchTraining(projects).reveal(identifier, now_china())


@router.put("/attempts/{identifier}/review", summary="归档规则遵守、结果归因和改进动作")
def review_training_attempt(
    identifier: UUID,
    payload: TrainingReview,
    projects: Projects,
) -> TrainingAttemptRead:
    with research_project_errors():
        return ResearchTraining(projects).review(identifier, payload, now_china())


@router.post("/milestones", summary="保存个人训练阶段成果")
def complete_training_milestone(
    payload: TrainingMilestoneSubmit,
    projects: Projects,
) -> TrainingMilestoneRead:
    with research_project_errors():
        return ResearchTraining(projects).complete(payload, now_china())
