"""将同一市场快照、策略路由与本人日常研究记录投影到工作台。"""

from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, tuple_

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_projects import utc
from app.application.strategy_evidence import StrategyEvidenceReviews
from app.application.strategy_routing import StrategyResearchRouting
from app.core.canonical import stable_hash
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import CHINA
from app.domain.research_opportunities import (
    ROUTINE_PHASES,
    DailyFamilyRoute,
    DailyMarket,
    DailyMarketSnapshot,
    DailyRoutine,
    DailyRoutineCreate,
    DailyRoutinePage,
    DailyRoutineRead,
    ResearchDesk,
    RoutinePhase,
)
from app.domain.strategy_evidence import REVENUE_SOURCES_BY_FAMILY
from app.domain.strategy_routing import (
    MARKET_FIT_BY_REGIME,
    SUB_STRATEGIES,
    SUB_STRATEGIES_BY_CODE,
    StrategyResearchRoute,
)
from app.models.research_opportunity import ResearchOpportunity, ResearchRoutineEntry
from app.services.auth import write_audit

PAGE_SIZE = 20


def period_start(phase: RoutinePhase, on: date) -> date:
    if phase == "weekly":
        return on - timedelta(days=on.weekday())
    if phase == "monthly":
        return on.replace(day=1)
    if phase == "quarterly":
        return on.replace(month=(on.month - 1) // 3 * 3 + 1, day=1)
    return on


class ResearchDeskService:
    def __init__(self, reviews: StrategyEvidenceReviews) -> None:
        self.reviews = reviews
        self.projects = reviews.research.projects
        self.db, self.owner = self.projects.db, self.projects.owner

    def read(
        self,
        snapshot: DailyMarketSnapshot,
        now: datetime,
        qualifies: Callable[[DailyMarket, StrategyResearchRoute], bool] | None = None,
    ) -> ResearchDesk:
        market = snapshot.summary
        route = StrategyResearchRouting(self.reviews).read(snapshot.routing)
        opportunity = ResearchOpportunity
        buckets = self.db.execute(
            select(opportunity.primary, opportunity.state, func.count())
            .where(opportunity.owner_user_id == self.owner)
            .group_by(opportunity.primary, opportunity.state)
        ).all()
        counts: Counter = Counter()
        paper: Counter = Counter()
        for code, state, count in buckets:
            counts[state] += count
            if state in {"paper", "monitoring"}:
                paper[SUB_STRATEGIES_BY_CODE[code].family] += count
        versions = Counter(
            SUB_STRATEGIES_BY_CODE[row.scope.sub_strategy].family for row in route.versions
        )
        open_families = {
            SUB_STRATEGIES_BY_CODE[row.scope.sub_strategy].family
            for row in route.versions
            if row.reason == "research_review"
        }
        families = []
        matrix = MARKET_FIT_BY_REGIME.get(market.environment, {})
        for family in REVENUE_SOURCES_BY_FAMILY:
            fit = matrix.get(family)
            if market.blocker == "market_risk" or fit == "pause":
                state = "paused"
            elif family in open_families:
                state = "review"
            elif paper[family]:
                state = "paper"
            elif family in {"stock_reversal", "sentiment_events"}:
                state = "experiment"
            elif fit == "observe":
                state = "observe"
            else:
                state = "needs_evidence"
            families.append(
                DailyFamilyRoute(
                    family=family,
                    status=state,
                    market_fit=fit,
                    version_count=versions[family],
                    active_paper_count=paper[family],
                )
            )
        qualified = bool(route.mode == "research" and qualifies and qualifies(market, route))
        reason = ("qualified_research" if qualified else market.blocker) or (
            "case_review_required" if route.mode == "research" else "no_qualified_edge"
        )
        return ResearchDesk(
            as_of=now,
            decision="research" if qualified else "cash",
            reason=reason,
            market=market,
            families=tuple(families),
            routine=self._routine(now.astimezone(CHINA).date()),
            counts=dict(counts),
            can_manage=self.projects.can_manage,
            definitions=SUB_STRATEGIES,
            revenue_sources_by_family=REVENUE_SOURCES_BY_FAMILY,
        )

    def _routine(self, day: date) -> tuple[DailyRoutine, ...]:
        entry = ResearchRoutineEntry
        periods = {phase: period_start(phase, day) for phase in ROUTINE_PHASES}
        indexed = (
            select(
                entry.id,
                func.row_number()
                .over(
                    partition_by=entry.phase, order_by=(entry.recorded_at.desc(), entry.id.desc())
                )
                .label("rank"),
            )
            .where(
                entry.owner_user_id == self.owner,
                or_(
                    *(
                        and_(entry.phase == phase, entry.period_start == start)
                        for phase, start in periods.items()
                    )
                ),
            )
            .subquery()
        )
        rows = self.db.scalars(
            select(entry).join(indexed, indexed.c.id == entry.id).where(indexed.c.rank == 1)
        ).all()
        latest = {row.phase: DailyRoutineRead.model_validate(row.payload) for row in rows}
        return tuple(
            DailyRoutine(phase=phase, period_start=start, last_entry=latest.get(phase))
            for phase, start in periods.items()
        )

    def log(
        self,
        command: DailyRoutineCreate,
        snapshot: DailyMarketSnapshot,
        now: datetime,
        key: str,
        qualifies: Callable[[DailyMarket, StrategyResearchRoute], bool] | None = None,
    ) -> DailyRoutineRead:
        self.projects.require_editor()
        model = ResearchRoutineEntry
        digest = str(stable_hash(command.model_dump()))
        query = select(model).filter_by(owner_user_id=self.owner, request_key=key)
        existing = self.db.scalar(query)
        if existing is None:
            desk = self.read(snapshot, now, qualifies)
            start = period_start(command.phase, now.astimezone(CHINA).date())
            payload = DailyRoutineRead(
                **command.model_dump(),
                id=uuid4(),
                period_start=start,
                recorded_at=now,
                decision=desk.decision,
                reason=desk.reason,
                market=desk.market,
                families=desk.families,
                snapshot_hash=str(
                    stable_hash(
                        {
                            "market": desk.market.model_dump(mode="json"),
                            "decision": desk.decision,
                            "reason": desk.reason,
                            "families": [row.model_dump(mode="json") for row in desk.families],
                        }
                    )
                ),
            )
            saved = self.db.scalar(
                self.projects.insert(model)
                .values(
                    id=str(payload.id),
                    owner_user_id=self.owner,
                    phase=command.phase,
                    request_key=key,
                    request_hash=digest,
                    period_start=start,
                    recorded_at=utc(now),
                    payload=payload.model_dump(mode="json"),
                )
                .on_conflict_do_nothing(index_elements=["owner_user_id", "request_key"])
                .returning(model.id)
            )
            existing = self.db.scalars(query).one()
            if saved:
                write_audit(
                    self.db,
                    "research_desk.routine_recorded",
                    "ResearchRoutine",
                    "保存日常研究与当时的路由结论。",
                    self.owner,
                    saved,
                    {"phase": command.phase, "snapshot_hash": payload.snapshot_hash},
                )
        if existing.request_hash != digest:
            raise IdempotencyConflictError("同一请求已用于另一条日常研究记录。")
        result = DailyRoutineRead.model_validate(existing.payload)
        self.db.commit()
        return result

    def history(self, phase: RoutinePhase, cursor: UUID | None) -> DailyRoutinePage:
        entry = ResearchRoutineEntry
        query = select(entry).filter_by(owner_user_id=self.owner, phase=phase)
        if cursor:
            edge = self.db.scalar(query.where(entry.id == str(cursor)))
            if edge is None:
                raise ExecutionNotFoundError("未找到此阶段的日常研究记录。")
            query = query.where(
                tuple_(entry.recorded_at, entry.id) < (utc(edge.recorded_at), edge.id)
            )
        rows = self.db.scalars(
            query.order_by(entry.recorded_at.desc(), entry.id.desc()).limit(PAGE_SIZE + 1)
        ).all()
        items = tuple(DailyRoutineRead.model_validate(row.payload) for row in rows[:PAGE_SIZE])
        return DailyRoutinePage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )
