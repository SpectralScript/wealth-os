"""关联已存在的研究结论，按固定策略制品保存人工复核。"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.research_projects import utc
from app.application.research_synthesis import ResearchSynthesis
from app.application.strategy_certification import StrategyCertifications
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.domain.fixed_backtest import REAL_MARKET_POLICY
from app.domain.research_synthesis import ResearchConclusionDetail
from app.domain.strategy_certification import StrategyCertificationRead
from app.domain.strategy_evidence import (
    EDGE_LAYERS,
    REVENUE_SOURCES_BY_FAMILY,
    STAGES,
    EvidenceOutcome,
    EvidenceStage,
    LiveEvidenceOutcome,
    StrategyEdgeLayerRead,
    StrategyEvidenceAssessment,
    StrategyEvidenceCommand,
    StrategyEvidenceFinding,
    StrategyEvidenceRead,
    StrategyEvidenceRevision,
    StrategyEvidenceStageRead,
)
from app.domain.strategy_routing import SUB_STRATEGIES
from app.models.strategy_evidence import StrategyEvidenceReview
from app.models.strategy_version import StrategyVersion
from app.services.auth import write_audit

HISTORY_LIMIT = 8


@dataclass(frozen=True)
class VerifiedEvidence:
    stages: list[StrategyEvidenceStageRead]
    layers: list[StrategyEdgeLayerRead]
    findings: list[StrategyEvidenceFinding]
    conclusions: dict[UUID, ResearchConclusionDetail | None]

    @property
    def candidate_ready(self) -> bool:
        return all(item.outcome == "passed" for item in (*self.stages, *self.layers))


def _evidence_status(
    outcome: EvidenceOutcome | None, conclusion: ResearchConclusionDetail | None
) -> tuple[LiveEvidenceOutcome, list[str]]:
    if outcome is None:
        return "missing", []
    if conclusion is None:
        return "unavailable", ["无法读取原研究结论。"]
    blockers = conclusion.review_blockers.copy()
    if conclusion.status != "approved":
        blockers.append("原研究结论当前未获批或已失效。")
    return ("unavailable" if blockers else outcome), blockers


def _stage_blocker(
    stage: EvidenceStage, conclusion: ResearchConclusionDetail, version: StrategyVersion
) -> str | None:
    support = [
        item
        for item in conclusion.evidence
        if item.direction == "support" and item.source_state == "available"
    ]
    archived_replay = any(
        item.backtest is not None
        and str(item.backtest.strategy_version_id) == version.id
        and item.backtest.strategy_artifact_id == version.artifact_id
        and item.backtest.market_policy == REAL_MARKET_POLICY
        for item in support
    )
    level = conclusion.evidence_level
    if stage == "independent_replication":
        if (
            level == "factor_study" and any(item.operation == "factor.evaluate" for item in support)
        ) or (level in {"strategy_backtest", "out_of_sample_forward"} and archived_replay):
            return None
        return "独立复现须关联可验真的因子评估，或同一策略版本的真实归档行情回测。"
    if stage == "execution_backtest":
        if level in {"strategy_backtest", "out_of_sample_forward"} and archived_replay:
            return None
        return "成交约束回测须关联同一策略版本的真实归档行情回测。"
    plan = conclusion.validation_plan
    expected = "forward" if stage == "forward_validation" else "out_of_sample"
    if level != "out_of_sample_forward" or plan is None or plan.mode != expected:
        return "请关联对应样本外或前向方案的最高层次研究结论。"
    if str(plan.strategy_version_id) != version.id or plan.artifact_id != version.artifact_id:
        return "冻结验证方案须对应当前策略版本和制品。"
    return None


class StrategyEvidenceReviews:
    def __init__(self, versions: StrategyVersions, research: ResearchSynthesis) -> None:
        self.versions = versions
        self.research = research
        self.db = versions.db
        self.can_review = versions.can_manage and research.projects.can_manage
        self.certifications = StrategyCertifications(versions, research)

    def _current(self, version_id: str) -> StrategyEvidenceReview | None:
        return self.db.scalar(
            select(StrategyEvidenceReview)
            .filter_by(strategy_version_id=version_id)
            .order_by(StrategyEvidenceReview.revision.desc())
            .limit(1)
        )

    @staticmethod
    def _revision(row: StrategyEvidenceReview) -> StrategyEvidenceRevision:
        return StrategyEvidenceRevision(
            revision=row.revision,
            artifact_id=row.artifact_id,
            assessment=StrategyEvidenceAssessment.model_validate(row.assessment),
            findings=[StrategyEvidenceFinding.model_validate(item) for item in row.findings],
            project_title=row.project_title,
            recorded_by=row.recorded_by,
            recorded_at=utc(row.recorded_at),
        )

    def _verify_evidence(
        self,
        version: StrategyVersion,
        assessment: StrategyEvidenceAssessment | None,
        *,
        saving: bool = False,
    ) -> VerifiedEvidence:
        checks = {item.stage: item for item in assessment.checks} if assessment else {}
        hypothesis = assessment.edge_hypothesis if assessment else None
        edge_checks = {item.layer: item for item in hypothesis.checks} if hypothesis else {}
        conclusions: dict[UUID, ResearchConclusionDetail | None] = {}

        def read(conclusion_id: UUID | None) -> ResearchConclusionDetail | None:
            if assessment is None or conclusion_id is None:
                return None
            if conclusion_id in conclusions:
                return conclusions[conclusion_id]
            try:
                conclusions[conclusion_id] = self.research.get_conclusion(
                    assessment.project_id, conclusion_id, lock=saving, verify_results=True
                )
            except ExecutionNotFoundError:
                if saving:
                    raise
                conclusions[conclusion_id] = None
            return conclusions[conclusion_id]

        stages, layers, findings = [], [], []
        subtype = (
            assessment.routing_scope.sub_strategy
            if assessment and assessment.routing_scope
            else None
        )
        for stage in STAGES:
            check = checks.get(stage)
            conclusion = read(check.conclusion_id if check else None)
            outcome, blockers = _evidence_status(check.outcome if check else None, conclusion)
            if outcome == "passed" and conclusion:
                blocker = _stage_blocker(stage, conclusion, version)
                if (
                    blocker is None
                    and subtype in {"A1", "A2"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    review = conclusion.fundamental_review
                    required = "paper_tracking" if subtype == "A1" else "research_review"
                    if review is None or review.mode != subtype or review.state != required:
                        blocker = "须关联同类基本面研究假设，并核对其证据。"
                    elif subtype == "A1" and review.method_code not in {
                        "A1-V2",
                        "A1-V3",
                        "A1-V4",
                        "A1-V5",
                        "A1-EXP06",
                        "A1-EXP07",
                    }:
                        blocker = "盈余超预期策略的资格复核须覆盖公告后的右侧确认实验。"
                    elif subtype == "A2" and review.method_code not in {
                        "complete",
                        "A2-EXP04",
                        "A2-EXP05",
                    }:
                        blocker = "产业景气重估策略的资格复核须关联完整策略组。"
                if (
                    blocker is None
                    and subtype in {"B1", "B2"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    rotation = conclusion.rotation_review
                    allowed_versions = (
                        {"B-V2"} if subtype == "B1" else {"B-V5", "B-V6", "B-V7", "B-V8"}
                    )
                    if (
                        rotation is None
                        or rotation.state == "source_unavailable"
                        or rotation.version not in allowed_versions
                    ):
                        blocker = "须关联来源可用且规则匹配的行业 ETF 研究方案。"
                if (
                    blocker is None
                    and subtype in {"C1", "C2", "C3"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    leading = conclusion.leading_review
                    if (
                        leading is None
                        or leading.state == "source_unavailable"
                        or leading.shape != subtype
                        or not leading.model_count
                    ):
                        blocker = "须关联同一趋势形态、来源可用且能够估计残差的研究方案。"
                if (
                    blocker is None
                    and subtype in {"D1", "D2"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    recovery = conclusion.recovery_review
                    if (
                        recovery is None
                        or recovery.state == "source_unavailable"
                        or recovery.scope != subtype
                        or not recovery.confirmed_count
                    ):
                        blocker = "须关联研究范围一致、来源可用且覆盖右侧修复确认阶段的方案。"
                if (
                    blocker is None
                    and assessment is not None
                    and assessment.family == "stock_reversal"
                    and stage == "execution_backtest"
                ):
                    blocker = "个股反转须验证多头组合的成本后优势。当前真实归档回测只核验单证券。"
                if (
                    blocker is None
                    and subtype in {"E1", "E2"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    reversal = conclusion.reversal_review
                    if (
                        reversal is None
                        or reversal.state == "source_unavailable"
                        or reversal.scope != subtype
                        or not reversal.model_count
                        or (subtype == "E2" and not reversal.verified_event_evidence)
                    ):
                        blocker = "须关联来源可用、规则匹配的残差反转研究及事件证据。"
                if (
                    blocker is None
                    and assessment is not None
                    and assessment.family == "sentiment_events"
                    and stage == "execution_backtest"
                ):
                    blocker = "短线情绪须通过分钟成交、排队和隔夜复核，现有日线归档无法核验。"
                if (
                    blocker is None
                    and subtype in {"F1", "F2"}
                    and stage in {"out_of_sample", "forward_validation"}
                ):
                    sentiment = conclusion.sentiment_review
                    if (
                        sentiment is None
                        or sentiment.state == "source_unavailable"
                        or sentiment.scope != subtype
                        or (subtype == "F2" and not sentiment.event_evidence)
                    ):
                        blocker = "须关联同类短线研究和当时可核对的相关证据。"
                if blocker:
                    outcome, blockers = "unavailable", [blocker]
            stages.append(
                StrategyEvidenceStageRead(stage=stage, outcome=outcome, blockers=blockers)
            )
            if check and conclusion:
                findings.append(
                    StrategyEvidenceFinding(
                        check=check,
                        title=conclusion.title,
                        conclusion_version=conclusion.version,
                        evidence_ids=conclusion.evidence_ids,
                    )
                )
        oos = checks.get("out_of_sample")
        forward = checks.get("forward_validation")
        if oos and forward:
            oos_conclusion = read(oos.conclusion_id)
            forward_conclusion = read(forward.conclusion_id)
            oos_plan = oos_conclusion.validation_plan if oos_conclusion else None
            forward_plan = forward_conclusion.validation_plan if forward_conclusion else None
            if oos_plan and forward_plan and oos_plan.end > forward_plan.start:
                for item in stages:
                    if item.stage == "forward_validation" and item.outcome == "passed":
                        item.outcome = "unavailable"
                        item.blockers.append("前向验证期须从样本外验证期结束之后开始。")
        for layer in EDGE_LAYERS:
            edge = edge_checks.get(layer)
            conclusion = read(edge.conclusion_id if edge else None)
            outcome, blockers = _evidence_status(edge.outcome if edge else None, conclusion)
            layers.append(
                StrategyEdgeLayerRead(
                    layer=layer,
                    outcome=outcome,
                    blockers=blockers,
                    conclusion_title=conclusion.title if conclusion else None,
                )
            )
        return VerifiedEvidence(stages, layers, findings, conclusions)

    def verify_for_routing(
        self, version: StrategyVersion, assessment: StrategyEvidenceAssessment
    ) -> VerifiedEvidence:
        return self._verify_evidence(version, assessment)

    def certification(
        self,
        version: StrategyVersion,
        assessment: StrategyEvidenceAssessment | None,
        evidence: VerifiedEvidence,
    ) -> StrategyCertificationRead:
        validation_plans = {}
        if assessment:
            for check in assessment.checks:
                if check.stage not in {"out_of_sample", "forward_validation"}:
                    continue
                conclusion = evidence.conclusions.get(check.conclusion_id)
                if conclusion and conclusion.validation_plan:
                    validation_plans[check.stage] = conclusion.validation_plan
        return self.certifications.view(
            version,
            {item.stage: item.outcome == "passed" for item in evidence.stages},
            project_id=assessment.project_id if assessment else None,
            sub_strategy=assessment.routing_scope.sub_strategy
            if assessment and assessment.routing_scope
            else None,
            manual_decision=bool(assessment and assessment.disposition == "candidate"),
            manual_risk=assessment.certification_risk_conclusion_id if assessment else None,
            candidate_evidence_ready=evidence.candidate_ready,
            validation_plans=validation_plans,
        )

    def get(self, version_id: UUID, before: int | None = None) -> StrategyEvidenceRead:
        version = self.versions.owned(str(version_id))
        row = self._current(version.id)
        current = self._revision(row) if row else None
        if current is not None and current.artifact_id != version.artifact_id:
            raise StrategyVersionConflict("实证复核绑定的策略制品已变化。")
        evidence = self._verify_evidence(version, current.assessment if current else None)
        return self._view(version, current, evidence, before)

    def _view(
        self,
        version: StrategyVersion,
        current: StrategyEvidenceRevision | None,
        evidence: VerifiedEvidence,
        before: int | None = None,
    ) -> StrategyEvidenceRead:
        certification = self.certification(
            version, current.assessment if current else None, evidence
        )
        result = StrategyEvidenceRead(
            certification=certification,
            can_review=self.can_review,
            status="unreviewed",
            stages=evidence.stages,
            edge_layers=evidence.layers,
            revenue_sources_by_family=REVENUE_SOURCES_BY_FAMILY,
            routing_definitions=SUB_STRATEGIES,
            current=current,
            history=[],
            next_before=None,
        )
        if current is None:
            return result
        if current.assessment.disposition == "candidate":
            result.status = "candidate" if certification.level == "L6" else "candidate_blocked"
        else:
            result.status = "observe"
        cutoff = min(before, current.revision) if before is not None else current.revision
        if cutoff > 1:
            model = StrategyEvidenceReview
            history = list(
                self.db.scalars(
                    select(model)
                    .where(model.strategy_version_id == version.id, model.revision < cutoff)
                    .order_by(model.revision.desc())
                    .limit(HISTORY_LIMIT + 1)
                )
            )
            result.history = [self._revision(item) for item in history[:HISTORY_LIMIT]]
            if len(history) > HISTORY_LIMIT:
                result.next_before = result.history[-1].revision
        return result

    def save(self, version_id: UUID, command: StrategyEvidenceCommand) -> StrategyEvidenceRead:
        if not self.can_review:
            raise ExecutionForbiddenError("实证复核需要研究员或管理员权限。")
        version = self.versions.owned(str(version_id), lock=True)
        row = self._current(version.id)
        if row is not None and row.artifact_id != version.artifact_id:
            raise StrategyVersionConflict("实证复核绑定的策略制品已变化。")
        revision = row.revision if row else 0
        assessment = StrategyEvidenceAssessment.model_validate(
            command.model_dump(exclude={"expected_revision"})
        )
        assessment.checks.sort(key=lambda item: STAGES.index(item.stage))
        if assessment.edge_hypothesis:
            assessment.edge_hypothesis.checks.sort(key=lambda item: EDGE_LAYERS.index(item.layer))
        frozen = assessment.model_dump(mode="json")
        if row is not None and row.assessment == frozen:
            return self.get(version_id)
        if revision != command.expected_revision:
            raise StrategyVersionConflict("实证复核已更新，请读取最新版本后重试。")
        project = self.research.projects.require_project(assessment.project_id, lock=True)
        evidence = self._verify_evidence(version, assessment, saving=True)
        if assessment.disposition == "candidate" and not evidence.candidate_ready:
            raise StrategyVersionConflict(
                next(
                    (
                        reason
                        for item in (*evidence.stages, *evidence.layers)
                        for reason in item.blockers
                    ),
                    "四项验证与四层优势均须分别通过人工复核，且结论与来源当前可用。",
                )
            )
        if assessment.disposition == "candidate":
            certification = self.certification(version, assessment, evidence)
            if not certification.l6_ready:
                raise StrategyVersionConflict(certification.blockers[0])
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else pg_insert
        model = StrategyEvidenceReview
        inserted = self.db.scalar(
            insert(model)
            .values(
                strategy_version_id=version.id,
                revision=revision + 1,
                project_id=project.id,
                artifact_id=version.artifact_id,
                project_title=project.title,
                assessment=frozen,
                findings=[item.model_dump(mode="json") for item in evidence.findings],
                recorded_by=self.versions.owner,
                recorded_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(index_elements=[model.strategy_version_id, model.revision])
            .returning(model)
        )
        if inserted is None:
            raise StrategyVersionConflict("实证复核已更新，请读取最新版本后重试。")
        write_audit(
            self.db,
            "strategy_evidence.reviewed",
            "StrategyVersion",
            "已保存策略实证复核。",
            user_id=self.versions.owner,
            entity_id=version.id,
            details={
                "artifact_id": version.artifact_id,
                "revision": inserted.revision,
                "assessment": frozen,
            },
        )
        result = self._view(version, self._revision(inserted), evidence)
        self.db.commit()
        return result
