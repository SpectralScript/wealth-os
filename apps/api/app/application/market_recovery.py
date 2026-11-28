"""登记市场及行业修复研究，持续核对项目来源与可用权限。"""

from datetime import datetime
from typing import Literal

from app.application.research_projects import ResearchProjects, utc
from app.domain.market_recovery import FrozenRecoveryStudy, RecoveryPlan, RecoveryReview
from app.domain.market_recovery_replay import RecoveryReplayInput, RecoveryReplayRead
from app.domain.research_judgments import CHINA
from app.domain.risk_execution import content_hash
from app.infrastructure.wealth_quant.market_recovery import evaluate_recovery, replay_recovery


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
        return RecoveryReview(
            observed_on=latest.day,
            scope=result.scope,
            index=result.index,
            name=result.name,
            evidence_id=study.plan.evidence_id,
            phase=active.phase if active else None,
            state=state,
            confirmed_count=sum(row.confirmation_on is not None for row in result.episodes),
        )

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
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": study.plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
            }
        )
        return replay_recovery(study, packet, fingerprint)
