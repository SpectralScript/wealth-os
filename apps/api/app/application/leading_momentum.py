"""私有项目内冻结主线龙头研究及回读来源状态。"""

from datetime import datetime

from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.leading_momentum import FrozenLeadingStudy, LeadingPlan, LeadingReview
from app.domain.leading_momentum_replay import LeadingReplayInput, LeadingReplayRead
from app.domain.research_judgments import CHINA
from app.infrastructure.wealth_quant.leading_momentum import evaluate_leading, replay_leading


class LeadingMomentumResearch:
    def __init__(self, projects: ResearchProjects):
        self.projects = projects

    def freeze(self, project_id: str, plan: LeadingPlan, now: datetime) -> FrozenLeadingStudy:
        fact, source = self.projects.evidence_source(project_id, plan.evidence_id, verify=True)
        cutoff = plan.snapshot.as_of
        if cutoff > now:
            raise ValueError("信号形成截止时间不能晚于当前时间。")
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > cutoff
            or (fact.effective_on and fact.effective_on > plan.snapshot.formed_on)
        ):
            raise ValueError("形成时须关联同项目内当时可用的事实。")
        return evaluate_leading(plan)

    @staticmethod
    def summarize(study: FrozenLeadingStudy) -> LeadingReview:
        marks = [
            shape
            for stock in study.result.stocks
            for shape in stock.shapes
            if shape.shape == study.plan.primary_shape
        ]
        candidates = sum(item.state == "candidate" for item in marks)
        market_veto = study.result.market_veto is True
        return LeadingReview(
            formed_on=study.result.formed_on,
            shape=study.plan.primary_shape,
            evidence_id=study.plan.evidence_id,
            state="cash"
            if market_veto
            else "research"
            if candidates
            else "observe"
            if any(item.state in {"pending", "insufficient"} for item in marks)
            else "cash",
            candidate_count=candidates,
            model_count=sum(row.residual is not None for row in study.result.stocks),
            profile=study.plan.policy.profile,
        )

    def review(
        self, project_id: str, summary: LeadingReview, *, verify: bool = False
    ) -> LeadingReview:
        _, source = self.projects.evidence_source(project_id, summary.evidence_id, verify=verify)
        return (
            summary
            if source.state == "available"
            else summary.model_copy(update={"state": "source_unavailable", "candidate_count": 0})
        )

    def replay(
        self, project_id: str, study: FrozenLeadingStudy, packet: LeadingReplayInput, now: datetime
    ) -> LeadingReplayRead:
        self.projects.require_editor()
        if (
            self.review(project_id, self.summarize(study), verify=True).state
            == "source_unavailable"
        ):
            raise ValueError("冻结截面来源当前不可用。")
        fact, source = self.projects.evidence_source(project_id, packet.evidence_id, verify=True)
        if packet.as_of > now or (
            fact.effective_on and fact.effective_on > packet.as_of.astimezone(CHINA).date()
        ):
            raise ValueError("后续反馈时点须在当前已知范围内。")
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > packet.as_of
        ):
            raise ValueError("后续资料须关联截止时间前已知的本项目事实。")
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": study.plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
                **(
                    {"participation_explicit": "participation" in packet.cost.model_fields_set}
                    if study.plan.policy.profile == "c_core"
                    else {}
                ),
            }
        )
        return replay_leading(study, packet, fingerprint)
