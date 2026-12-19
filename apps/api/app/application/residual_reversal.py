"""在私有研究项目保留 E1、E2 的原始证据及每次事前判断。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app.application.research_projects import ResearchProjects, utc
from app.domain.execution_identity import content_hash
from app.domain.research_judgments import CHINA
from app.domain.residual_reversal import (
    FrozenReversalStudy,
    ReversalEventInput,
    ReversalPlan,
    ReversalRadar,
    ReversalRadarItem,
    ReversalRadarStock,
    ReversalReview,
)
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.infrastructure.wealth_quant.residual_reversal import evaluate_reversal, replay_reversal
from app.models.research_judgment import ResearchHypothesis
from app.models.research_project import ResearchProject

RADAR_LIMIT = 30
RADAR_STOCKS = 25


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
        radar = [
            ReversalRadarStock(
                symbol=row.symbol,
                name=row.name,
                phase=row.trace.phase,
                z10=row.trace.z10,
                recovery=row.trace.geometry.recovery if row.trace.geometry else None,
                event_grade=row.trace.event_grade,
                event_tag=row.trace.event_tag,
                state=row.state,
            )
            for row in study.result.stocks
            if row.trace and row.trace.z10 is not None and row.trace.z10 < 0
        ]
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
            radar_stocks=tuple(
                sorted(radar, key=lambda item: (item.z10, item.symbol))[:RADAR_STOCKS]
            ),
        )

    def radar(self, now: datetime) -> ReversalRadar:
        hypothesis, project = ResearchHypothesis, ResearchProject
        summary = hypothesis.reversal_summary
        rows = self.projects.db.execute(
            select(hypothesis.project_id, hypothesis.id, summary)
            .join(project, project.id == hypothesis.project_id)
            .where(
                project.owner_user_id == self.projects.owner,
                project.strategy_code == "E1",
                summary["scope"].as_string() == "E1",
                summary["radar_stocks"][0]["symbol"].as_string().is_not(None),
                hypothesis.disposition.is_(None),
                hypothesis.expires_at > now,
            )
            .order_by(
                summary["formed_on"].as_string().desc(),
                hypothesis.created_at.desc(),
                hypothesis.id.desc(),
            )
            .limit(RADAR_LIMIT + 1)
        ).all()
        items: dict[str, ReversalRadarItem] = {}
        for project_id, version_id, data in rows[:RADAR_LIMIT]:
            row = self.review(project_id, ReversalReview.model_validate(data))
            for stock in row.radar_stocks:
                if stock.symbol not in items:
                    items[stock.symbol] = ReversalRadarItem(
                        **stock.model_dump(exclude={"state"}),
                        state="source_unavailable"
                        if row.state == "source_unavailable"
                        else stock.state,
                        project_id=UUID(project_id),
                        version_id=UUID(version_id),
                        observed_on=row.formed_on,
                    )
        ordered = sorted(
            items.values(), key=lambda item: (-item.observed_on.toordinal(), item.z10, item.symbol)
        )
        return ReversalRadar(
            items=tuple(ordered[:RADAR_STOCKS]),
            truncated=len(rows) > RADAR_LIMIT or len(ordered) > RADAR_STOCKS,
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
        plan_json = study.plan.model_dump(mode="json")
        packet_json = packet.model_dump(mode="json")
        if study.plan.policy.profile == "legacy":
            # 既有回放保持原字段顺序无关的内容指纹。
            legacy_fields = {
                "estimation",
                "minimum_universe",
                "tail_fraction",
                "sector_floor5",
                "sector_floor20",
                "confirmation_sessions",
                "maximum_impact_sessions",
                "convergence_fraction",
                "leave_one_out",
                "style_count",
            }
            plan_json["policy"] = {
                key: value for key, value in plan_json["policy"].items() if key in legacy_fields
            }
            for rows in (
                *(stock["bars"] for stock in plan_json["snapshot"]["stocks"]),
                *packet_json["stocks"].values(),
            ):
                for row in rows:
                    for key in ("amount_yuan", "float_market_value", "sell_pressure_locked"):
                        row.pop(key, None)
        elif "participation" not in packet.cost.model_fields_set:
            packet_json["cost"]["participation"] = "1"
        fingerprint = content_hash(
            {"engine": study.result.engine_version, "plan": plan_json, "packet": packet_json}
        )
        return replay_reversal(study, packet, fingerprint)
