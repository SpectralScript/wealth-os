"""研究项目内固定行业轮动数据，并检查来源的当前可用性。"""

from datetime import datetime

from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.sector_rotation import FrozenRotationStudy, RotationPlan, RotationReview
from app.domain.sector_rotation_replay import RotationReplayInput, RotationReplayRead
from app.infrastructure.wealth_quant.sector_rotation import evaluate_rotation, replay_rotation


class SectorRotationResearch:
    def __init__(self, projects: ResearchProjects):
        self.projects = projects

    def freeze(self, project_id: str, plan: RotationPlan, now: datetime) -> FrozenRotationStudy:
        fact, source = self.projects.evidence_source(project_id, plan.evidence_id, verify=True)
        if fact.category != "fact" or source.state != "available":
            raise ValueError("行业轮动截面须关联本项目内当前可用的事实。")
        if plan.snapshot.as_of > now:
            raise ValueError("截面截止时间不能晚于当前时间。")
        if utc(source.known_at) > plan.snapshot.as_of or (
            fact.effective_on and fact.effective_on > plan.snapshot.trade_date
        ):
            raise ValueError("截面形成时尚不可使用已关联的事实。")
        return evaluate_rotation(plan)

    @staticmethod
    def summarize(study: FrozenRotationStudy) -> RotationReview:
        plan, result = study.plan, study.result
        version = next(row for row in result.versions if row.version == plan.primary_version)
        return RotationReview(
            trade_date=result.trade_date,
            scope=result.scope,
            version=version.version,
            evidence_id=plan.evidence_id,
            state=version.state,
            candidate_count=len(version.targets),
            holding_count=len(version.holdings),
            profile=plan.policy.profile,
        )

    def review(
        self, project_id: str, summary: RotationReview, *, verify: bool = False
    ) -> RotationReview:
        _, source = self.projects.evidence_source(project_id, summary.evidence_id, verify=verify)
        if source.state == "available":
            return summary
        return summary.model_copy(update={"state": "source_unavailable", "candidate_count": 0})

    def replay(
        self,
        project_id: str,
        study: FrozenRotationStudy,
        packet: RotationReplayInput,
        now: datetime,
    ) -> RotationReplayRead:
        self.projects.require_editor()
        if (
            self.review(project_id, self.summarize(study), verify=True).state
            == "source_unavailable"
        ):
            raise ValueError("冻结策略的截面来源当前不可用。")
        fact, source = self.projects.evidence_source(project_id, packet.evidence_id, verify=True)
        cutoff = max(item.as_of for item in packet.snapshots)
        end = max(packet.sessions)
        if cutoff > now or any(row.available_at > now for row in packet.quotes):
            raise ValueError("回放截面和已观察报价不得晚于当前时间。")
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > cutoff
            or (fact.effective_on and fact.effective_on > end)
        ):
            raise ValueError("回放须关联截止时间前已知的项目事实。")
        anchor = study.plan.snapshot.model_copy(update={"held": ()})
        reference = next(
            (row for row in packet.snapshots if row.trade_date == anchor.trade_date), None
        )
        if reference != anchor:
            raise ValueError("回放须包含与当前假设一致的冻结截面，已有头寸由实际撮合生成。")
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": study.plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
                **(
                    {"slippage_explicit": "slippage_bps" in packet.cost.model_fields_set}
                    if study.plan.policy.profile == "b_core"
                    else {}
                ),
            }
        )
        return replay_rotation(study, packet, fingerprint)
