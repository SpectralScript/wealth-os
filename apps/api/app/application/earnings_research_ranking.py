"""汇总本人 A1 项目的有效冻结事件并按同一报告期展示。"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from app.application.fundamental_research import fundamental_evidence_ids
from app.application.research_projects import ResearchProjects
from app.domain.fundamental_research import (
    A1RankedEvent,
    A1ResearchPlan,
    A1ResearchRanking,
    FrozenFundamentalResearch,
)
from app.models.research_judgment import ResearchHypothesis
from app.models.research_project import ResearchProject

SCAN_LIMIT = 100
RANK_LIMIT = 10


@dataclass(frozen=True)
class AvailableEvent:
    hypothesis: ResearchHypothesis
    frozen: FrozenFundamentalResearch
    plan: A1ResearchPlan


def earnings_research_ranking(projects: ResearchProjects, *, now: datetime) -> A1ResearchRanking:
    rows = projects.db.scalars(
        select(ResearchHypothesis)
        .join(ResearchProject, ResearchProject.id == ResearchHypothesis.project_id)
        .where(
            ResearchProject.owner_user_id == projects.owner,
            ResearchProject.strategy_code == "A1",
            ResearchHypothesis.fundamental_research["plan"]["mode"].as_string() == "A1",
            ResearchHypothesis.disposition.is_(None),
            ResearchHypothesis.expires_at > now,
        )
        .order_by(ResearchHypothesis.created_at.desc(), ResearchHypothesis.id.desc())
        .limit(SCAN_LIMIT + 1)
    ).all()
    items: dict[tuple[str, date], AvailableEvent] = {}
    for row in rows[:SCAN_LIMIT]:
        frozen = FrozenFundamentalResearch.model_validate(row.fundamental_research)
        plan = frozen.plan
        if (
            isinstance(plan, A1ResearchPlan)
            and frozen.earnings
            and frozen.earnings.disclosure_status == "selected"
        ):
            items.setdefault((plan.symbol, plan.period), AvailableEvent(row, frozen, plan))
    period = max((key[1] for key in items), default=None)
    current = {
        symbol: item for (symbol, report_period), item in items.items() if report_period == period
    }
    excluded = 0
    scores: dict[str, dict[str, Decimal]] = {"es": {}, "sue": {}}
    for symbol, item in current.items():
        facts = projects.evidence_sources(
            item.hypothesis.project_id, tuple(fundamental_evidence_ids(item.plan))
        )
        if any(reference.state != "available" for _, reference in facts.values()):
            excluded += 1
            continue
        earnings = item.frozen.earnings
        if earnings and earnings.surprise is not None and earnings.surprise_basis == "expected_eps":
            scores["es"][symbol] = earnings.surprise
        if earnings and earnings.sue is not None:
            scores["sue"][symbol] = earnings.sue
    return A1ResearchRanking(
        report_period=period,
        truncated=len(rows) > SCAN_LIMIT,
        events=len(current),
        excluded_unavailable=excluded,
        es_coverage=len(scores["es"]),
        sue_coverage=len(scores["sue"]),
        es=_rank(current, scores["es"]),
        sue=_rank(current, scores["sue"]),
    )


def _rank(events: dict[str, AvailableEvent], scores: dict[str, Decimal]) -> list[A1RankedEvent]:
    from wealth_quant.features.targets.fundamental_repricing import rank_frozen_earnings

    rows = []
    for symbol in rank_frozen_earnings(scores, limit=RANK_LIMIT):
        event = events[symbol]
        earnings = event.frozen.earnings
        if earnings and earnings.first_disclosure_id and earnings.event_available_at:
            rows.append(
                A1RankedEvent(
                    project_id=UUID(event.hypothesis.project_id),
                    hypothesis_id=UUID(event.hypothesis.id),
                    symbol=symbol,
                    disclosure_id=earnings.first_disclosure_id,
                    event_available_at=earnings.event_available_at,
                    value=scores[symbol],
                )
            )
    return rows
