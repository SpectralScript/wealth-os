"""私有项目内保留情绪研究依据和分钟资料复核权限。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.research_judgments import CHINA
from app.domain.sentiment_replay import SentimentReplayInput, SentimentReplayRead
from app.domain.sentiment_research import (
    FrozenSentimentStudy,
    SentimentBoardItem,
    SentimentBoardRead,
    SentimentModule,
    SentimentPlan,
    SentimentReview,
    SentimentScope,
    ThemeEventInput,
    ThemeLinkInput,
)
from app.infrastructure.wealth_quant.sentiment_research import evaluate_sentiment, replay_sentiment
from app.models.research_judgment import ResearchHypothesis
from app.models.research_project import ResearchProject

BOARD_LIMIT = 24


class ShortTermSentimentResearch:
    def __init__(self, projects: ResearchProjects) -> None:
        self.projects = projects

    def _sources(
        self,
        project: str,
        evidence_id: UUID,
        cutoff: datetime,
        events: tuple[ThemeEventInput, ...],
        themes: tuple[ThemeLinkInput, ...],
    ) -> None:
        theme_ids = tuple(row.evidence_id for row in themes if row.evidence_id is not None)
        links = self.projects.evidence_sources(
            project,
            (evidence_id, *(row.evidence_id for row in events), *theme_ids),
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
        for theme in themes:
            if theme.evidence_id is None:
                if theme.role is not None:
                    raise ValueError("标注题材角色须关联同项目的原始事实。")
                continue
            fact, source = links[theme.evidence_id]
            if (
                fact.category != "fact"
                or source.state != "available"
                or utc(source.known_at) > theme.known_at
                or (
                    fact.effective_on
                    and fact.effective_on > theme.known_at.astimezone(CHINA).date()
                )
            ):
                raise ValueError("题材关系须使用标注时已经可知、当前可用的项目事实。")

    def freeze(self, project: str, plan: SentimentPlan, now: datetime) -> FrozenSentimentStudy:
        if plan.snapshot.as_of > now:
            raise ValueError("冻结截面不能使用当前时点之后的观察。")
        self._sources(
            project,
            plan.evidence_id,
            plan.snapshot.as_of,
            plan.snapshot.events,
            plan.snapshot.themes,
        )
        return evaluate_sentiment(plan)

    @staticmethod
    def summarize(study: FrozenSentimentStudy) -> SentimentReview:
        latest = study.result.latest
        modules: tuple[SentimentModule, ...] = (
            ("F1A", "F1B") if study.result.scope == "F1" else ("F2A", "F2B")
        )
        keys = modules if latest.cycle else ("full",)
        count = sum(
            any(row.variants.get(key) is True for key in keys) for row in study.result.candidates
        )
        state: Literal["cash", "observe", "research"] = (
            "cash"
            if latest.systemic_veto is True or latest.portfolio_veto is True
            else "research"
            if count
            else "observe"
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
                    | {
                        row.evidence_id
                        for row in study.plan.snapshot.themes
                        if row.evidence_id is not None
                    }
                )
            ),
            state=state,
            phase=latest.phase,
            candidate_count=count,
            cycle_state=latest.cycle.state if latest.cycle else None,
            cycle_score=latest.cycle.score if latest.cycle else None,
            module_counts={
                key: sum(row.variants.get(key) is True for row in study.result.candidates)
                for key in modules
            }
            if latest.cycle
            else None,
            engine_version=study.result.engine_version,
            segment=study.result.segment,
            coverage=latest.coverage,
            verified_events=sum(
                row.event_score is not None
                and row.event_score >= 75
                and row.state in {"observing", "spreading"}
                for row in study.result.events
            )
            if latest.cycle and study.result.scope == "F2"
            else None,
        )

    def board(self, scope: SentimentScope, now: datetime) -> SentimentBoardRead:
        version, project = ResearchHypothesis, ResearchProject
        summary = version.sentiment_summary
        rows = self.projects.db.execute(
            select(version.project_id, version.id, version.title, summary)
            .join(project, project.id == version.project_id)
            .where(
                project.owner_user_id == self.projects.owner,
                project.strategy_code == scope,
                summary["scope"].as_string() == scope,
                version.disposition.is_(None),
                version.expires_at > now,
            )
            .order_by(
                summary["formed_on"].as_string().desc(),
                version.created_at.desc(),
                version.id.desc(),
            )
            .limit(BOARD_LIMIT + 1)
        ).all()
        return SentimentBoardRead(
            items=tuple(
                SentimentBoardItem(
                    project_id=UUID(project_id),
                    version_id=UUID(version_id),
                    title=title,
                    review=self.review(project_id, SentimentReview.model_validate(data)),
                )
                for project_id, version_id, title, data in rows[:BOARD_LIMIT]
            ),
            truncated=len(rows) > BOARD_LIMIT,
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
            return summary.model_copy(
                update={
                    "state": "source_unavailable",
                    "candidate_count": 0,
                    "module_counts": None,
                    "verified_events": None,
                }
            )
        return summary

    def replay(
        self, project: str, study: FrozenSentimentStudy, packet: SentimentReplayInput, now: datetime
    ) -> SentimentReplayRead:
        self.projects.require_editor()
        if self.review(project, self.summarize(study), verify=True).state == "source_unavailable":
            raise ValueError("冻结行情或事件的来源当前不可用。")
        if packet.as_of > now:
            raise ValueError("回放截止时间不能晚于当前时间。")
        self._sources(project, packet.evidence_id, packet.as_of, packet.events, packet.themes)
        plan_data = study.plan.model_dump(mode="json")
        packet_data = packet.model_dump(mode="json")
        if study.plan.policy.profile == "legacy":
            for key in ("profile", "confirmation_time", "submodule"):
                plan_data["policy"].pop(key, None)
            packet_data.pop("confirmations", None)
            for quote in packet_data["quotes"]:
                quote.pop("buy_ceiling", None)
                quote.pop("sell_floor", None)
                quote.pop("corporate_action", None)
            for payload in (plan_data["snapshot"], packet_data):
                for row in payload["observations"]:
                    row.pop("benchmark_return", None)
                    row.pop("portfolio_veto", None)
                    for bar in row["bars"]:
                        bar.pop("risk_veto", None)
                for row in payload["themes"]:
                    row.pop("role", None)
                    row.pop("evidence_id", None)
                for row in payload["events"]:
                    row.pop("score", None)
                    row.pop("cluster_id", None)
        fingerprint = content_hash(
            {
                "engine": study.result.engine_version,
                "plan": plan_data,
                "packet": packet_data,
            }
        )
        return replay_sentiment(study, packet, fingerprint)
