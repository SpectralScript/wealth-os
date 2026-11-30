"""私有研究项目及材料、量化引用的 HTTP 入口。"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.advantage_research import AdvantageResearch
from app.application.earnings_research_ranking import earnings_research_ranking
from app.application.holding_research import HoldingResearch
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.protection_research import ProtectionResearch
from app.application.research_fusion import ResearchFusion
from app.application.research_judgments import ResearchJudgments
from app.application.research_projects import ResearchProjects, ResearchResultUnavailable
from app.application.research_synthesis import ResearchSynthesis
from app.db.session import get_db
from app.domain.advantage_research import (
    AdvantageStudyCreate,
    AdvantageStudyDetail,
    AdvantageStudyPage,
    AdvantageStudyRead,
    AdvantageStudyRunInput,
)
from app.domain.fundamental_research import A1ResearchRanking
from app.domain.holding_research import (
    HoldingCohortInput,
    HoldingCreate,
    HoldingInputs,
    HoldingPolicyInput,
    HoldingReplayInput,
    HoldingStudyDetail,
    HoldingStudyPage,
    HoldingStudyRead,
)
from app.domain.leading_momentum import LeadingStudyDetail
from app.domain.leading_momentum_replay import LeadingReplayInput, LeadingReplayRead
from app.domain.market_recovery import RecoveryRadar, RecoveryScope, RecoveryStudyDetail
from app.domain.market_recovery_replay import RecoveryReplayInput, RecoveryReplayRead
from app.domain.program_run import IdempotencyConflictError
from app.domain.protection_research import (
    ProtectionCreate,
    ProtectionDetail,
    ProtectionPage,
    ProtectionPreset,
    ProtectionPreviewRead,
    ProtectionPreviewRequest,
    ProtectionReplay,
    ProtectionStudyRead,
    ReentryCreate,
    ReentryRead,
)
from app.domain.research_fusion import (
    CaseCode,
    FusionBatch,
    FusionCreate,
    FusionJudgment,
    FusionReplay,
    FusionStudyDetail,
    FusionStudyPage,
    FusionStudyRead,
)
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
from app.domain.research_validation import ResearchEvidenceFilter
from app.domain.residual_reversal import ReversalRadar, ReversalStudyDetail
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.domain.sector_rotation import RotationStudyDetail
from app.domain.sector_rotation_replay import RotationReplayInput, RotationReplayRead
from app.domain.sentiment_replay import SentimentReplayInput, SentimentReplayRead
from app.domain.sentiment_research import SentimentBoardRead, SentimentScope, SentimentStudyDetail
from app.domain.strategy_routing import SubStrategyCode
from app.infrastructure.research.results import inspect_result
from app.infrastructure.wealth_quant.holding_research import policy_presets
from app.infrastructure.wealth_quant.protection_research import preview_profit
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
def list_research_projects(
    projects: Projects, cursor: UUID | None = None, strategy: SubStrategyCode | None = None
) -> ResearchProjectPage:
    return projects.list(cursor, strategy=strategy)


@router.post("", summary="登记本人研究项目")
def create_research_project(
    payload: ResearchProjectCreate,
    projects: Projects,
    key: RequestKey,
) -> ResearchProjectRead:
    with research_project_errors():
        return projects.create(payload, key)


@router.get("/reversal-radar", summary="查看本人 E1 截面的残差异常")
def list_reversal_radar(judgments: Judgments) -> ReversalRadar:
    with research_project_errors():
        return judgments.reversal.radar(judgments.clock())


@router.get("/sentiment-board", summary="查看本人短线策略的有效冻结研究")
def list_sentiment_board(scope: SentimentScope, judgments: Judgments) -> SentimentBoardRead:
    with research_project_errors():
        return judgments.sentiment.board(scope, judgments.clock())


@router.get("/recovery-radar", summary="查看本人 D1 或 D2 的最新冻结截面")
def list_recovery_radar(scope: RecoveryScope, judgments: Judgments) -> RecoveryRadar:
    with research_project_errors():
        return judgments.recovery.radar(scope, judgments.clock())


@router.get("/earnings-ranking", summary="查看本人 A1 项目已冻结的同报告期盈利事件")
def get_earnings_research_ranking(judgments: Judgments) -> A1ResearchRanking:
    with research_project_errors():
        return earnings_research_ranking(judgments.projects, now=judgments.clock())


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


@router.get(
    "/{project_id}/hypotheses/{version_id}/leading-momentum",
    summary="查看冻结的主线龙头与残差动量研究",
)
def get_research_leading_momentum(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> LeadingStudyDetail:
    with research_project_errors():
        return judgments.get_leading(project_id, version_id)


@router.post(
    "/{project_id}/hypotheses/{version_id}/leading-momentum/replay",
    summary="回放残差动量、行业过滤与右侧确认的成本后对照",
)
def replay_research_leading_momentum(
    project_id: UUID, version_id: UUID, payload: LeadingReplayInput, judgments: Judgments
) -> LeadingReplayRead:
    with research_project_errors():
        return judgments.replay_leading(project_id, version_id, payload)


@router.get(
    "/{project_id}/hypotheses/{version_id}/market-recovery", summary="查看冻结的市场与行业修复阶段"
)
def get_research_market_recovery(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> RecoveryStudyDetail:
    with research_project_errors():
        return judgments.get_recovery(project_id, version_id)


@router.post(
    "/{project_id}/hypotheses/{version_id}/market-recovery/replay",
    summary="回放超跌事件的确认、消融与退出对照",
)
def replay_research_market_recovery(
    project_id: UUID, version_id: UUID, payload: RecoveryReplayInput, judgments: Judgments
) -> RecoveryReplayRead:
    with research_project_errors():
        return judgments.replay_recovery(project_id, version_id, payload)


@router.get(
    "/{project_id}/hypotheses/{version_id}/residual-reversal",
    summary="查看冻结的个股残差、反转条件及事件证据",
)
def get_research_residual_reversal(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> ReversalStudyDetail:
    with research_project_errors():
        return judgments.get_reversal(project_id, version_id)


@router.post(
    "/{project_id}/hypotheses/{version_id}/residual-reversal/replay",
    summary="回放个股反转形成窗、退出与多头成本后对照",
)
def replay_research_residual_reversal(
    project_id: UUID, version_id: UUID, payload: ReversalReplayInput, judgments: Judgments
) -> ReversalReplayRead:
    with research_project_errors():
        return judgments.replay_reversal(project_id, version_id, payload)


@router.get(
    "/{project_id}/hypotheses/{version_id}/sentiment-events",
    summary="查看冻结的情绪指标、题材和公开事件",
)
def get_research_sentiment(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> SentimentStudyDetail:
    with research_project_errors():
        return judgments.get_sentiment(project_id, version_id)


@router.post(
    "/{project_id}/hypotheses/{version_id}/sentiment-events/replay",
    summary="回放短线盘口、排队证据和 1 至 5 日成本后对照",
)
def replay_research_sentiment(
    project_id: UUID, version_id: UUID, payload: SentimentReplayInput, judgments: Judgments
) -> SentimentReplayRead:
    with research_project_errors():
        return judgments.replay_sentiment(project_id, version_id, payload)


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


@router.get(
    "/{project_id}/hypotheses/{version_id}/sector-rotation",
    summary="查看冻结行业轮动截面与版本对照",
)
def get_research_sector_rotation(
    project_id: UUID, version_id: UUID, judgments: Judgments
) -> RotationStudyDetail:
    with research_project_errors():
        return judgments.get_rotation(project_id, version_id)


@router.post(
    "/{project_id}/hypotheses/{version_id}/sector-rotation/replay",
    summary="回放冻结行业轮动方案的七级成本后对照",
)
def replay_research_sector_rotation(
    project_id: UUID, version_id: UUID, payload: RotationReplayInput, judgments: Judgments
) -> RotationReplayRead:
    with research_project_errors():
        return judgments.replay_rotation(project_id, version_id, payload)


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
    project_id: UUID,
    synthesis: Synthesis,
    cursor: UUID | None = None,
    evidence_level: ResearchEvidenceFilter | None = None,
) -> ResearchConclusionPage:
    with research_project_errors():
        return synthesis.list_conclusions(project_id, cursor, evidence_level)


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


@router.get("/{project_id}/advantage-studies", summary="列出项目内冻结的因子与交易优势研究")
def list_advantage_studies(
    project_id: UUID,
    projects: Projects,
    cursor: UUID | None = None,
) -> AdvantageStudyPage:
    with research_project_errors():
        return AdvantageResearch(projects).list(project_id, cursor)


@router.post("/{project_id}/advantage-studies", summary="冻结因子或条件净收益的检验口径")
def freeze_advantage_study(
    project_id: UUID,
    command: AdvantageStudyCreate,
    projects: Projects,
    key: RequestKey,
) -> AdvantageStudyRead:
    with research_project_errors():
        return AdvantageResearch(projects).freeze(project_id, command, key)


@router.get("/{project_id}/advantage-studies/{study_id}", summary="查看优势研究及固定结果")
def read_advantage_study(
    project_id: UUID,
    study_id: UUID,
    projects: Projects,
) -> AdvantageStudyDetail:
    with research_project_errors():
        return AdvantageResearch(projects).get(project_id, study_id)


@router.get("/{project_id}/advantage-studies/{study_id}/inputs", summary="回读原始研究样本")
def get_advantage_study_inputs(
    project_id: UUID,
    study_id: UUID,
    projects: Projects,
) -> AdvantageStudyRunInput:
    with research_project_errors():
        return AdvantageResearch(projects).input(project_id, study_id)


@router.put("/{project_id}/advantage-studies/{study_id}/result", summary="复算并固定优势研究结果")
def evaluate_advantage_study(
    project_id: UUID,
    study_id: UUID,
    packet: AdvantageStudyRunInput,
    projects: Projects,
) -> AdvantageStudyDetail:
    with research_project_errors():
        return AdvantageResearch(projects).evaluate(project_id, study_id, packet)


def research_fusion(projects: Projects) -> ResearchFusion:
    return ResearchFusion(projects)


Fusion = Annotated[ResearchFusion, Depends(research_fusion)]


@router.get("/{project_id}/fusion-studies", summary="列出项目的量化与主观融合研究")
def list_fusion_studies(
    project_id: UUID, fusion: Fusion, cursor: UUID | None = None
) -> FusionStudyPage:
    with research_project_errors():
        return fusion.list(project_id, cursor)


@router.post("/{project_id}/fusion-studies", summary="在假设版本下冻结融合研究")
def freeze_fusion_study(
    project_id: UUID, command: FusionCreate, fusion: Fusion, key: RequestKey
) -> FusionStudyRead:
    with research_project_errors():
        return fusion.freeze(project_id, command, key)


@router.get("/{project_id}/fusion-studies/{study_id}", summary="查看当前阶段可见的研究资料")
def get_fusion_study(project_id: UUID, study_id: UUID, fusion: Fusion) -> FusionStudyDetail:
    with research_project_errors():
        return fusion.get(project_id, study_id)


@router.post(
    "/{project_id}/fusion-studies/{study_id}/cases", summary="登记冻结的观察及独立审查材料"
)
def register_fusion_cases(
    project_id: UUID, study_id: UUID, command: FusionBatch, fusion: Fusion
) -> FusionStudyDetail:
    with research_project_errors():
        return fusion.register(project_id, study_id, command)


@router.put(
    "/{project_id}/fusion-studies/{study_id}/cases/{case_id}/judgment",
    summary="锁定一个五层主观判断",
)
def record_fusion_judgment(
    project_id: UUID, study_id: UUID, case_id: CaseCode, command: FusionJudgment, fusion: Fusion
) -> FusionStudyDetail:
    with research_project_errors():
        return fusion.judge(project_id, study_id, case_id, command)


@router.put("/{project_id}/fusion-studies/{study_id}/seal", summary="封存研究记录并允许收益复算")
def seal_fusion_study(project_id: UUID, study_id: UUID, fusion: Fusion) -> FusionStudyDetail:
    with research_project_errors():
        return fusion.seal(project_id, study_id)


@router.put("/{project_id}/fusion-studies/{study_id}/result", summary="复算 Q、QH、H 三组纸面结果")
def replay_fusion_study(
    project_id: UUID, study_id: UUID, packet: FusionReplay, fusion: Fusion
) -> FusionStudyDetail:
    with research_project_errors():
        return fusion.replay(project_id, study_id, packet)


@router.get("/{project_id}/fusion-studies/{study_id}/inputs", summary="回读冻结的复算资料")
def read_fusion_inputs(project_id: UUID, study_id: UUID, fusion: Fusion) -> FusionReplay:
    with research_project_errors():
        return fusion.inputs(project_id, study_id)


def holding_research(projects: Projects) -> HoldingResearch:
    return HoldingResearch(projects)


Holding = Annotated[HoldingResearch, Depends(holding_research)]


@router.get("/{project_id}/holding-presets", summary="读取各策略的初始反馈和持有窗口")
def list_holding_presets(project_id: UUID, projects: Projects) -> dict[str, HoldingPolicyInput]:
    with research_project_errors():
        projects.require_project(project_id)
        return policy_presets()


@router.get("/{project_id}/holding-studies", summary="列出项目的右侧确认与多周期研究")
def list_holding_studies(
    project_id: UUID, holding: Holding, cursor: UUID | None = None
) -> HoldingStudyPage:
    with research_project_errors():
        return holding.list(project_id, cursor)


@router.post("/{project_id}/holding-studies", summary="冻结确认规则、反馈窗口与持有实验")
def freeze_holding_study(
    project_id: UUID, command: HoldingCreate, key: RequestKey, holding: Holding
) -> HoldingStudyRead:
    with research_project_errors():
        return holding.freeze(project_id, command, key)


@router.get("/{project_id}/holding-studies/{study_id}", summary="查看三个时钟及四组退出实验")
def get_holding_study(project_id: UUID, study_id: UUID, holding: Holding) -> HoldingStudyDetail:
    with research_project_errors():
        return holding.get(project_id, study_id)


@router.put("/{project_id}/holding-studies/{study_id}/cohort", summary="冻结发现时点和研究候选母集")
def register_holding_cohort(
    project_id: UUID, study_id: UUID, command: HoldingCohortInput, holding: Holding
) -> HoldingStudyDetail:
    with research_project_errors():
        return holding.register(project_id, study_id, command)


@router.put(
    "/{project_id}/holding-studies/{study_id}/result", summary="用时点资料复算反馈与模拟退出"
)
def replay_holding_study(
    project_id: UUID, study_id: UUID, packet: HoldingReplayInput, holding: Holding
) -> HoldingStudyDetail:
    with research_project_errors():
        return holding.evaluate(project_id, study_id, packet)


@router.put(
    "/{project_id}/holding-studies/{study_id}/observation", summary="追加前向持有的时点资料"
)
def record_holding_observation(
    project_id: UUID, study_id: UUID, packet: HoldingReplayInput, holding: Holding
) -> HoldingStudyDetail:
    with research_project_errors():
        return holding.observe(project_id, study_id, packet)


@router.get(
    "/{project_id}/holding-studies/{study_id}/inputs", summary="回读冻结的候选和原始回放资料"
)
def get_holding_inputs(project_id: UUID, study_id: UUID, holding: Holding) -> HoldingInputs:
    with research_project_errors():
        return holding.inputs(project_id, study_id)


def protection_research(projects: Projects) -> ProtectionResearch:
    return ProtectionResearch(projects)


Protection = Annotated[ProtectionResearch, Depends(protection_research)]


@router.post("/{project_id}/protection-preview", summary="演示动态保护及浮盈回吐")
def preview_exit_protection(
    project_id: UUID, packet: ProtectionPreviewRequest, projects: Projects
) -> ProtectionPreviewRead:
    with research_project_errors():
        projects.require_project(project_id)
        return preview_profit(packet)


@router.get(
    "/{project_id}/holding-studies/{holding_id}/protection-preset",
    summary="读取该策略的退出实验基线",
)
def get_protection_preset(
    project_id: UUID, holding_id: UUID, protection: Protection
) -> ProtectionPreset:
    with research_project_errors():
        return protection.preset(project_id, holding_id)


@router.get(
    "/{project_id}/holding-studies/{holding_id}/exit-studies", summary="列出原持有回放下的退出实验"
)
def list_protection_studies(
    project_id: UUID,
    holding_id: UUID,
    protection: Protection,
    cursor: UUID | None = None,
) -> ProtectionPage:
    with research_project_errors():
        return protection.list(project_id, holding_id, cursor)


@router.post(
    "/{project_id}/holding-studies/{holding_id}/exit-studies", summary="冻结风险规则及动态保护参数"
)
def freeze_protection_study(
    project_id: UUID,
    holding_id: UUID,
    command: ProtectionCreate,
    key: RequestKey,
    protection: Protection,
) -> ProtectionStudyRead:
    with research_project_errors():
        return protection.freeze(project_id, holding_id, command, key)


@router.get(
    "/{project_id}/holding-studies/{holding_id}/exit-studies/{study_id}",
    summary="查看持有状态、退出与重新参与证据",
)
def get_protection_study(
    project_id: UUID, holding_id: UUID, study_id: UUID, protection: Protection
) -> ProtectionDetail:
    with research_project_errors():
        return protection.get(project_id, holding_id, study_id)


@router.put(
    "/{project_id}/holding-studies/{holding_id}/exit-studies/{study_id}/result",
    summary="复算分层退出与组合表现",
)
def replay_protection_study(
    project_id: UUID,
    holding_id: UUID,
    study_id: UUID,
    packet: ProtectionReplay,
    protection: Protection,
) -> ProtectionDetail:
    with research_project_errors():
        return protection.evaluate(project_id, holding_id, study_id, packet)


@router.get(
    "/{project_id}/holding-studies/{holding_id}/exit-studies/{study_id}/inputs",
    summary="回读冻结的保护回放资料",
)
def get_protection_inputs(
    project_id: UUID, holding_id: UUID, study_id: UUID, protection: Protection
) -> ProtectionReplay:
    with research_project_errors():
        return protection.inputs(project_id, holding_id, study_id)


@router.post(
    "/{project_id}/holding-studies/{holding_id}/exit-studies/{study_id}/reentries",
    summary="登记清仓后的独立重新确认",
)
def register_reentry(
    project_id: UUID,
    holding_id: UUID,
    study_id: UUID,
    command: ReentryCreate,
    protection: Protection,
) -> ReentryRead:
    with research_project_errors():
        return protection.reenter(project_id, holding_id, study_id, command)
