"""私有项目内保留情绪研究依据和分钟资料复核权限。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from app.application.research_projects import ResearchProjects, utc
from app.domain.research_judgments import CHINA
from app.domain.risk_execution import content_hash
from app.domain.sentiment_replay import SentimentReplayInput, SentimentReplayRead
from app.domain.sentiment_research import (
    FrozenSentimentStudy,
    SentimentPlan,
    SentimentReview,
    ThemeEventInput,
)
from app.infrastructure.wealth_quant.sentiment_research import evaluate_sentiment, replay_sentiment


class ShortTermSentimentResearch:
    def __init__(self, projects: ResearchProjects) -> None:
        self.projects = projects

    def _sources(
        self, project: str, evidence_id: UUID, cutoff: datetime, events: tuple[ThemeEventInput, ...]
    ) -> None:
        links = self.projects.evidence_sources(
            project,
            (evidence_id, *(row.evidence_id for row in events)),
            verify=True,
        )
        fact, source = links[evidence_id]
        if (
            fact.category != "fact"
            or source.state != "available"
            or utc(source.known_at) > cutoff
            or (fact.effective_on and fact.effective_on > cutoff.astimezone(CHINA).date())
        ):
            raise ValueError("量价及执行资料须关联截止时点已知、当前可用的同项目事实。")
        for row in events:
            fact, source = links[row.evidence_id]
            if (
                source.state != "available"
                or utc(source.known_at) > row.known_at
                or (row.impact != "unverified" and fact.category != "fact")
                or (fact.effective_on and fact.effective_on > row.known_at.astimezone(CHINA).date())
            ):
                raise ValueError("事件判断须关联当时已知、当前可用的原始项目证据。")

    def freeze(self, project: str, plan: SentimentPlan, now: datetime) -> FrozenSentimentStudy:
        if plan.snapshot.as_of > now:
            raise ValueError("冻结截面不能使用当前时点之后的观察。")
        self._sources(project, plan.evidence_id, plan.snapshot.as_of, plan.snapshot.events)
        return evaluate_sentiment(plan)

    @staticmethod
    def summarize(study: FrozenSentimentStudy) -> SentimentReview:
        latest = study.result.latest
        count = sum(row.variants["full"] is True for row in study.result.candidates)
        state: Literal["cash", "observe", "research"] = (
            "cash" if latest.systemic_veto is True else "research" if count else "observe"
        )
        return SentimentReview(
            formed_on=study.result.formed_on,
            scope=study.plan.snapshot.scope,
            evidence_id=study.plan.evidence_id,
            event_evidence=tuple(
                sorted(
                    {
                        row.evidence_id
                        for row in study.plan.snapshot.events
                        if row.impact != "unverified"
                    }
                )
            ),
            state=state,
            phase=latest.phase,
            candidate_count=count,
        )

    def review(
        self, project: str, summary: SentimentReview, *, verify: bool = False
    ) -> SentimentReview:
        refs = self.projects.evidence_sources(
            project,
            (summary.evidence_id, *summary.event_evidence),
            verify=verify,
        )
        if any(source.state != "available" for _, source in refs.values()):
            return summary.model_copy(update={"state": "source_unavailable", "candidate_count": 0})
        return summary

    def replay(
        self, project: str, study: FrozenSentimentStudy, packet: SentimentReplayInput, now: datetime
    ) -> SentimentReplayRead:
        self.projects.require_editor()
        if self.review(project, self.summarize(study), verify=True).state == "source_unavailable":
            raise ValueError("冻结行情或事件的来源当前不可用。")
        if packet.as_of > now:
            raise ValueError("回放截止时间不能晚于当前时间。")
        self._sources(project, packet.evidence_id, packet.as_of, packet.events)
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": study.plan.model_dump(mode="json"),
                "packet": packet.model_dump(mode="json"),
            }
        )
        return replay_sentiment(study, packet, fingerprint)
