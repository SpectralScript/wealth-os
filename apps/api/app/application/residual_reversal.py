"""在私有研究项目保留 E1、E2 的原始证据及每次事前判断。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from app.application.research_projects import ResearchProjects, utc
from app.domain.research_judgments import CHINA
from app.domain.residual_reversal import (
    FrozenReversalStudy,
    ReversalEventInput,
    ReversalPlan,
    ReversalReview,
)
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.domain.risk_execution import content_hash
from app.infrastructure.wealth_quant.residual_reversal import evaluate_reversal, replay_reversal


class ResidualReversalResearch:
    def __init__(self, projects: ResearchProjects) -> None:
        self.projects = projects

    def _sources(
        self,
        project_id: str,
        identifier: UUID,
        cutoff: datetime,
        events: tuple[ReversalEventInput, ...],
    ) -> None:
        checks = self.projects.evidence_sources(
            project_id, (identifier, *(row.evidence_id for row in events)), verify=True
        )
        fact, source = checks[identifier]
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > cutoff
            or (fact.effective_on and fact.effective_on > cutoff.astimezone(CHINA).date())
        ):
            raise ValueError("量价资料须绑定截止时点已知且当前可用的本项目事实。")
        for row in events:
            fact, source = checks[row.evidence_id]
            if (
                source.state != "available"
                or utc(source.known_at) > row.known_at
                or (row.verified and fact.category != "fact")
                or (fact.effective_on and fact.effective_on > row.known_at.astimezone(CHINA).date())
            ):
                raise ValueError("事件判断须使用当时已知、当前可用且与核实状态相符的项目证据。")

    def freeze(self, project_id: str, plan: ReversalPlan, now: datetime) -> FrozenReversalStudy:
        if plan.snapshot.as_of > now:
            raise ValueError("形成截止时间不能晚于当前时间。")
        self._sources(project_id, plan.evidence_id, plan.snapshot.as_of, plan.events)
        return evaluate_reversal(plan)

    @staticmethod
    def summarize(study: FrozenReversalStudy) -> ReversalReview:
        candidates = sum(row.state == "candidate" for row in study.result.stocks)
        state: Literal["research", "cash", "observe"] = (
            "research"
            if candidates
            else (
                "observe"
                if any(row.state in {"pending", "insufficient"} for row in study.result.stocks)
                else "cash"
            )
        )
        return ReversalReview(
            formed_on=study.result.formed_on,
            scope=study.plan.scope,
            evidence_id=study.plan.evidence_id,
            verified_event_evidence=tuple(
                sorted({row.evidence_id for row in study.plan.events if row.verified})
            ),
            state=state,
            candidate_count=candidates,
            model_count=sum(row.model is not None for row in study.result.stocks),
        )

    def review(
        self, project_id: str, summary: ReversalReview, *, verify: bool = False
    ) -> ReversalReview:
        evidence = self.projects.evidence_sources(
            project_id,
            (summary.evidence_id, *summary.verified_event_evidence),
            verify=verify,
        )
        if any(source.state != "available" for _, source in evidence.values()):
            return summary.model_copy(update={"state": "source_unavailable", "candidate_count": 0})
        return summary

    def replay(
        self,
        project_id: str,
        study: FrozenReversalStudy,
        packet: ReversalReplayInput,
        now: datetime,
    ) -> ReversalReplayRead:
        self.projects.require_editor()
        if (
            self.review(project_id, self.summarize(study), verify=True).state
            == "source_unavailable"
        ):
            raise ValueError("冻结的量价或已核实事件来源当前不可用。")
        if packet.as_of > now:
            raise ValueError("回放截止时间不能晚于当前时间。")
        self._sources(project_id, packet.evidence_id, packet.as_of, packet.events)
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": study.plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
            }
        )
        return replay_reversal(study, packet, fingerprint)
