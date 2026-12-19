"""登记市场及行业修复研究，持续核对项目来源与可用权限。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, select

from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.market_recovery import (
    FrozenRecoveryStudy,
    RecoveryPlan,
    RecoveryRadar,
    RecoveryRadarItem,
    RecoveryReview,
    RecoveryScope,
)
from app.domain.market_recovery_replay import RecoveryReplayInput, RecoveryReplayRead
from app.domain.research_judgments import CHINA
from app.infrastructure.wealth_quant.market_recovery import evaluate_recovery, replay_recovery
from app.models.research_judgment import ResearchEvidence, ResearchHypothesis
from app.models.research_project import ResearchProject, ResearchReference

RADAR_LIMIT = 100


class MarketRecoveryResearch:
    def __init__(self, projects: ResearchProjects):
        self.projects = projects

    def freeze(self, project_id: str, plan: RecoveryPlan, now: datetime) -> FrozenRecoveryStudy:
        fact, source = self.projects.evidence_source(project_id, plan.evidence_id, verify=True)
        cutoff = plan.snapshot.as_of
        if cutoff > now:
            raise ValueError("截面截止时间不能晚于当前时间。")
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > cutoff
            or (fact.effective_on and fact.effective_on > plan.snapshot.observed_on)
        ):
            raise ValueError("截面须关联同项目内截止时点已知并当前可用的事实。")
        return evaluate_recovery(plan)

    @staticmethod
    def summarize(study: FrozenRecoveryStudy) -> RecoveryReview:
        result, latest = study.result, study.result.latest
        case = result.episodes[-1] if result.episodes else None
        active = case if case and case.state not in {"failed", "expired", "completed"} else None
        state: Literal["cash", "observe", "research"] = "cash"
        if latest.gates["risk"] is not False and (active or latest.gates["drawdown"] is None):
            state = "observe"
        if active and active.confirmation_on == latest.day and latest.gates["risk"] is True:
            if any(row.variant == "full_confirmation" and row.symbol for row in active.signals):
                state = "research"
        full = (
            next(
                (signal for signal in active.signals if signal.variant == "full_confirmation"), None
            )
            if active
            else None
        )
        return RecoveryReview(
            observed_on=latest.day,
            scope=result.scope,
            index=result.index,
            name=result.name,
            evidence_id=study.plan.evidence_id,
            phase=active.phase if active else None,
            state=state,
            engine_version=result.engine_version,
            signed_drawdown60=-latest.drawdown60 if latest.drawdown60 is not None else None,
            breadth_change5=latest.breadth_change5,
            residual3=active.residual3 if active else None,
            reward_risk=full.geometry.reward_risk if full and full.geometry else None,
            confirmed_count=sum(row.confirmation_on is not None for row in result.episodes),
        )

    def radar(self, scope: RecoveryScope, now: datetime) -> RecoveryRadar:
        hypothesis, project = ResearchHypothesis, ResearchProject
        fact, source = ResearchEvidence, ResearchReference
        summary = hypothesis.recovery_summary
        rows = self.projects.db.execute(
            select(hypothesis.project_id, hypothesis.id, summary, source)
            .join(project, project.id == hypothesis.project_id)
            .join(
                fact,
                and_(
                    fact.project_id == hypothesis.project_id,
                    fact.id == summary["evidence_id"].as_string(),
                ),
            )
            .join(
                source, and_(source.project_id == fact.project_id, source.id == fact.reference_id)
            )
            .where(
                project.owner_user_id == self.projects.owner,
                project.strategy_code == scope,
                summary["scope"].as_string() == scope,
                hypothesis.disposition.is_(None),
                hypothesis.expires_at > now,
            )
            .order_by(
                summary["observed_on"].as_string().desc(),
                hypothesis.created_at.desc(),
                hypothesis.id.desc(),
            )
            .limit(RADAR_LIMIT + 1)
        ).all()
        items: dict[str, RecoveryRadarItem] = {}
        for project_id, version_id, data, reference in rows[:RADAR_LIMIT]:
            review = RecoveryReview.model_validate(data)
            if review.index in items:
                continue
            if self.projects.read_reference(reference).state != "available":
                review = review.model_copy(update={"state": "source_unavailable"})
            items[review.index] = RecoveryRadarItem(
                project_id=UUID(project_id),
                version_id=UUID(version_id),
                review=review,
            )
        return RecoveryRadar(items=tuple(items.values()), truncated=len(rows) > RADAR_LIMIT)

    def review(
        self, project_id: str, summary: RecoveryReview, *, verify: bool = False
    ) -> RecoveryReview:
        _, source = self.projects.evidence_source(project_id, summary.evidence_id, verify=verify)
        return (
            summary
            if source.state == "available"
            else summary.model_copy(update={"state": "source_unavailable"})
        )

    def replay(
        self,
        project_id: str,
        study: FrozenRecoveryStudy,
        packet: RecoveryReplayInput,
        now: datetime,
    ) -> RecoveryReplayRead:
        self.projects.require_editor()
        if (
            self.review(project_id, self.summarize(study), verify=True).state
            == "source_unavailable"
        ):
            raise ValueError("冻结截面的来源当前不可用。")
        fact, source = self.projects.evidence_source(project_id, packet.evidence_id, verify=True)
        if packet.as_of > now or (
            fact.effective_on and fact.effective_on > packet.as_of.astimezone(CHINA).date()
        ):
            raise ValueError("回放须落在当前已知范围内。")
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > packet.as_of
        ):
            raise ValueError("回放须关联截止时点已知并当前可用的同项目事实。")
        plan_json = study.plan.model_dump(mode="json")
        packet_json = packet.model_dump(mode="json")
        packet_json["cost"]["participation"] = packet.effective_participation(
            study.plan.policy.profile
        )
        if study.result.engine_version == "market-recovery-v1":
            # 历史回放指纹只包含旧版使用的字段。
            for key in ("profile", "minimum_reward_risk", "minimum_etf_amount20"):
                plan_json["policy"].pop(key, None)
            for bar in (*plan_json["snapshot"]["bars"], *packet_json["bars"]):
                for key in ("market", "etfs", "open"):
                    bar.pop(key, None)
        fingerprint = content_hash(
            {"engine": study.result.engine_version, "plan": plan_json, "packet": packet_json}
        )
        return replay_recovery(study, packet, fingerprint)
