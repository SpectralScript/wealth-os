"""业务机会状态、原始证据绑定和纸面归因。"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select, tuple_, update
from sqlalchemy.exc import IntegrityError

from app.application.advantage_research import AdvantageResearch
from app.application.opportunity_checks import OpportunityAssessment, OpportunityChecks
from app.application.portfolio_risk import PortfolioRisks
from app.application.program_runs import ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments
from app.application.research_projects import utc
from app.application.strategy_evidence import StrategyEvidenceReviews
from app.application.strategy_routing import StrategyResearchRouting
from app.core.canonical import stable_hash
from app.domain.financial_objects import study_product_matches
from app.domain.program_run import IdempotencyConflictError
from app.domain.research_judgments import CHINA
from app.domain.research_opportunities import (
    PAPER_CHECKS,
    TRANSITIONS,
    DailyMarket,
    DailyMarketSnapshot,
    OpportunityCreate,
    OpportunityDisposition,
    OpportunityEvent,
    OpportunityLinks,
    OpportunityOriginal,
    OpportunityPage,
    OpportunityRead,
    OpportunityState,
    OpportunitySummary,
)
from app.domain.strategy_routing import SUB_STRATEGIES_BY_CODE, StrategyResearchRoute
from app.models.research_opportunity import ResearchOpportunity, ResearchOpportunityEvent
from app.services.auth import write_audit
from app.services.market import get_instrument_by_market_symbol

PAGE_SIZE = 20
HISTORY_SIZE = 12
EXCHANGES = {"SH": {"SSE", "SH"}, "SZ": {"SZSE", "SZ"}, "BJ": {"BSE", "BJ"}}


class ResearchOpportunities:
    def __init__(self, reviews: StrategyEvidenceReviews, risks: PortfolioRisks) -> None:
        self.reviews, self.projects = reviews, reviews.research.projects
        self.checks = OpportunityChecks(reviews, risks)
        self.db, self.owner = self.projects.db, self.projects.owner

    def _mine(self):
        return select(ResearchOpportunity).filter_by(owner_user_id=self.owner)

    def _row(self, identifier: UUID, *, lock: bool = False) -> ResearchOpportunity:
        query = self._mine().where(ResearchOpportunity.id == str(identifier))
        selected = self.db.scalar(query.with_for_update() if lock else query)
        if selected is None:
            raise ExecutionNotFoundError("未找到本人的研究机会。")
        return selected

    @staticmethod
    def _original(row: ResearchOpportunity) -> OpportunityOriginal:
        return OpportunityOriginal.model_validate(row.original)

    @staticmethod
    def _summary(row: ResearchOpportunity) -> OpportunitySummary:
        return OpportunitySummary.model_validate(
            {
                "id": row.id,
                "project_id": row.project_id,
                "headline": row.headline,
                "symbol": row.symbol,
                "primary": row.primary,
                "state": row.state,
                "holds_paper_slot": row.holds_paper_slot,
                "revision": row.revision,
                "updated_at": utc(row.updated_at),
            }
        )

    def list(
        self, project: UUID | None, state: OpportunityState | None, cursor: UUID | None
    ) -> OpportunityPage:
        query = self._mine()
        if project:
            self.projects.require_project(project)
            query = query.where(ResearchOpportunity.project_id == str(project))
        if state:
            query = query.where(ResearchOpportunity.state == state)
        if cursor:
            edge = self.db.scalar(query.where(ResearchOpportunity.id == str(cursor)))
            if edge is None:
                raise ExecutionNotFoundError("未找到该筛选范围内的研究机会。")
            query = query.where(
                tuple_(ResearchOpportunity.updated_at, ResearchOpportunity.id)
                < (edge.updated_at, edge.id)
            )
        rows = self.db.scalars(
            query.order_by(
                ResearchOpportunity.updated_at.desc(), ResearchOpportunity.id.desc()
            ).limit(PAGE_SIZE + 1)
        ).all()
        items = tuple(self._summary(row) for row in rows[:PAGE_SIZE])
        return OpportunityPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def qualifies(self, market: DailyMarket, route: StrategyResearchRoute, now: datetime) -> bool:
        available = {
            str(item.id): item for item in route.versions if item.reason == "research_review"
        }
        if not available:
            return False
        model = ResearchOpportunity
        rows = self.db.scalars(
            self._mine().where(
                model.state == "review",
                model.links["strategy_version_id"].as_string().in_(available),
            )
        ).all()
        for row in rows:
            links = OpportunityLinks.model_validate(row.links)
            entry = available[str(links.strategy_version_id)]
            if entry.project_id == UUID(row.project_id) and entry.scope.sub_strategy == row.primary:
                if self.checks.evaluate(
                    self._original(row), links, market, now, certified=True
                ).quantitative_ready:
                    return True
        return False

    def get(
        self,
        identifier: UUID,
        snapshot: DailyMarketSnapshot,
        now: datetime,
        before: int | None = None,
    ) -> OpportunityRead:
        row = self._row(identifier)
        original = self._original(row)
        links = OpportunityLinks.model_validate(row.links)
        assessment = self.checks.evaluate(original, links, snapshot.summary, now)
        ready = (
            row.state == "review"
            and links.strategy_version_id is not None
            and assessment.quantitative_ready
            and any(
                item.id == links.strategy_version_id
                and item.project_id == original.project_id
                and item.scope.sub_strategy == original.primary
                and item.reason == "research_review"
                for item in StrategyResearchRouting(self.reviews).read(snapshot.routing).versions
            )
        )
        return self._view(row, original, links, assessment, before=before, ready=ready)

    def _view(
        self,
        row: ResearchOpportunity,
        original: OpportunityOriginal,
        links: OpportunityLinks,
        assessment: OpportunityAssessment,
        *,
        before: int | None = None,
        ready: bool = False,
    ) -> OpportunityRead:
        event = ResearchOpportunityEvent
        query = select(event).filter_by(opportunity_id=row.id)
        if before is not None:
            query = query.where(event.revision < before)
        rows = self.db.scalars(query.order_by(event.revision.desc()).limit(HISTORY_SIZE + 1)).all()
        history = tuple(
            OpportunityEvent.model_validate(item.payload) for item in rows[:HISTORY_SIZE]
        )
        state = self._summary(row)
        return OpportunityRead(
            **state.model_dump(),
            original=original,
            links=links,
            history=history,
            next_before=history[-1].revision if len(rows) > HISTORY_SIZE else None,
            checks=assessment.checks,
            paper_result=assessment.paper_result,
            edge=assessment.edge,
            proofs=assessment.proofs,
            transitions=TRANSITIONS[state.state],
            paper_allowed=assessment.paper_allowed,
            qualified_for_research=ready,
            can_manage=self.projects.can_manage,
        )

    def create(
        self,
        command: OpportunityCreate,
        snapshot: DailyMarketSnapshot,
        now: datetime,
        key: str,
    ) -> OpportunityRead:
        self.projects.require_editor()
        project = self.projects.require_project(command.project_id, lock=True)
        digest = str(stable_hash(command.model_dump(mode="json")))
        existing = self.db.scalar(self._mine().filter_by(project_id=project.id, request_key=key))
        if existing is not None:
            if existing.request_hash != digest:
                raise IdempotencyConflictError("该请求已用于另一张机会证据卡。")
            return self.get(UUID(existing.id), snapshot, now)
        hypothesis = ResearchJudgments(self.projects, lambda: now).get_hypothesis(
            command.project_id, command.hypothesis_id
        )
        if hypothesis.status != "active":
            raise IdempotencyConflictError("请关联当前有效的研究假设版本。")
        code, suffix = command.symbol.split(".")
        day = now.astimezone(CHINA).date()
        instrument = (
            get_instrument_by_market_symbol(
                self.db, "CN", command.symbol, as_of=day, known_at_lte=now
            )
            or get_instrument_by_market_symbol(self.db, "CN", command.symbol, known_at_lte=now)
            or get_instrument_by_market_symbol(self.db, "CN", code, known_at_lte=now)
        )
        if (
            instrument is None
            or instrument.exchange.code.upper() not in EXCHANGES[suffix]
            or (instrument.listed_on is not None and instrument.listed_on > day)
            or (instrument.delisted_on is not None and instrument.delisted_on <= day)
        ):
            raise ExecutionNotFoundError("未找到当前时点可查的 A 股证券，请先核对证券主数据。")
        product = SUB_STRATEGIES_BY_CODE[command.primary].product
        if not study_product_matches(instrument.instrument_type, product):
            raise ValueError("所选证券类型与主策略研究载体不一致。")
        prior = self.db.scalar(
            self._mine()
            .where(
                ResearchOpportunity.project_id == project.id,
                ResearchOpportunity.instrument_id == instrument.id,
                ResearchOpportunity.state.in_(("invalidated", "closed", "reviewed")),
            )
            .order_by(ResearchOpportunity.updated_at.desc(), ResearchOpportunity.id.desc())
            .limit(1)
        )
        market = snapshot.summary
        original = OpportunityOriginal(
            **command.model_dump(),
            instrument_id=UUID(instrument.id),
            instrument_name=instrument.name,
            hypothesis_title=hypothesis.title,
            hypothesis_version=hypothesis.version,
            thesis=hypothesis.statement,
            falsification=hypothesis.falsification,
            predecessor_id=UUID(prior.id) if prior else None,
            observed_market=market,
            observed_at=now,
        )
        links = OpportunityLinks()
        assessment = self.checks.evaluate(original, links, market, now)
        saved = self.db.scalar(
            self.projects.insert(ResearchOpportunity)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                project_id=project.id,
                hypothesis_id=str(command.hypothesis_id),
                instrument_id=instrument.id,
                request_key=key,
                request_hash=digest,
                original=original.model_dump(mode="json"),
                headline=command.headline,
                symbol=command.symbol,
                primary=command.primary,
                state="observed",
                revision=1,
                holds_paper_slot=False,
                links=links.model_dump(mode="json"),
                updated_at=utc(now),
            )
            .on_conflict_do_nothing()
            .returning(ResearchOpportunity.id)
        )
        if not saved:
            earlier = self.db.scalar(self._mine().filter_by(project_id=project.id, request_key=key))
            if earlier and earlier.request_hash == digest:
                return self.get(UUID(earlier.id), snapshot, now)
            raise IdempotencyConflictError("该假设下已有同一证券的证据卡。")
        row = self._row(UUID(saved))
        event = OpportunityEvent(
            revision=1,
            previous=None,
            target="observed",
            recorded_at=now,
            reason="记录机会及其原始假设。",
            links=links,
            market=market,
            checks=assessment.checks,
        )
        self._record(row, event, f"create:{key}"[:128], digest)
        result = self._view(row, original, links, assessment)
        self.db.commit()
        return result

    def _proof_ownership(self, original: OpportunityOriginal, links: OpportunityLinks) -> None:
        ids = {*links.facts}
        ids.update(
            item
            for item in (links.confirmation_id, links.execution_id, links.attribution_evidence_id)
            if item
        )
        self.projects.evidence_sources(str(original.project_id), tuple(ids))
        for item in (
            links.return_conclusion_id,
            links.human_risk_conclusion_id,
            links.attribution_conclusion_id,
        ):
            if item:
                conclusion = self.reviews.research.get_conclusion(original.project_id, item)
                if conclusion.hypothesis_id != original.hypothesis_id:
                    raise IdempotencyConflictError("复核结论须关联证据卡的原始假设。")
        if links.edge_study_id:
            study = AdvantageResearch(self.projects).get(original.project_id, links.edge_study_id)
            if study.plan.kind != "edge" or study.plan.strategy != original.primary:
                raise IdempotencyConflictError("条件优势研究须匹配证据卡的主策略。")
        if links.strategy_version_id:
            self.reviews.versions.owned(str(links.strategy_version_id))

    @staticmethod
    def _validate_lock(
        row: ResearchOpportunity,
        original: OpportunityOriginal,
        command: OpportunityDisposition,
        links: OpportunityLinks,
    ) -> None:
        if row.state == "reviewed" or (
            command.target != row.state and command.target not in TRANSITIONS[row.state]
        ):
            raise IdempotencyConflictError("当前状态无法执行此处置。")
        if links.holding and command.target not in {
            "monitoring",
            "closed",
            "invalidated",
            "reviewed",
        }:
            raise IdempotencyConflictError("持有回放在进入持有监测时绑定。")
        previous = OpportunityLinks.model_validate(row.links)
        if links.holding and not previous.holding and command.target != "monitoring":
            raise IdempotencyConflictError("首次绑定持有案例须从纸面跟踪进入持有监测。")
        if (row.holds_paper_slot or row.paper_entry_identity) and (
            links.strategy_version_id != previous.strategy_version_id
            or links.confirmation_id != previous.confirmation_id
        ):
            raise IdempotencyConflictError("进入纸面跟踪后，原策略版本与确认事实须随当前机会保留。")
        if previous.holding:
            current = links.holding
            if (
                current is None
                or current.study_id != previous.holding.study_id
                or current.case_id != previous.holding.case_id
                or previous.holding.protection_id is not None
                and current != previous.holding
            ):
                raise IdempotencyConflictError("已登记的入场案例及退出研究须保留。")
        if (
            links.holding
            and links.holding.protection_arm
            and (links.holding.protection_arm != original.planned_protection_arm)
        ):
            raise IdempotencyConflictError("退出分支须使用原始证据卡登记的保护方案。")

    def _paper_since(self, identifier: str) -> datetime | None:
        event = ResearchOpportunityEvent
        row = self.db.scalar(
            select(event)
            .where(
                event.opportunity_id == identifier,
                event.payload["target"].as_string() == "paper",
                event.payload["previous"].as_string() == "review",
            )
            .order_by(event.revision.desc())
            .limit(1)
        )
        return OpportunityEvent.model_validate(row.payload).recorded_at if row else None

    def transition(
        self,
        identifier: UUID,
        command: OpportunityDisposition,
        snapshot: DailyMarketSnapshot,
        now: datetime,
        key: str,
    ) -> OpportunityRead:
        self.projects.require_editor()
        row = self._row(identifier, lock=True)
        model = ResearchOpportunityEvent
        digest = str(stable_hash(command.model_dump(mode="json")))
        prior = self.db.scalar(select(model).filter_by(opportunity_id=row.id, request_key=key))
        if prior:
            if prior.request_hash != digest:
                raise IdempotencyConflictError("该处置请求已用于另一项变更。")
            return self.get(identifier, snapshot, now)
        if row.revision != command.expected_revision:
            raise IdempotencyConflictError("证据卡已有新处置，请刷新后继续。")
        original, links = self._original(row), command.links
        self.projects.require_project(original.project_id, lock=True)
        self._validate_lock(row, original, command, links)
        self._proof_ownership(original, links)
        market = snapshot.summary
        assessment = self.checks.evaluate(original, links, market, now)
        if command.target == "paper" and row.state != "paper" and not assessment.paper_allowed:
            blocker = next(
                (
                    item.reason
                    for item in assessment.checks
                    if item.code in PAPER_CHECKS and item.status != "passed"
                ),
                "条件优势状态需要暂停或复核。",
            )
            raise IdempotencyConflictError(blocker)
        fill = self._next_fill(row, command, assessment)
        reserved = command.target in {"paper", "monitoring"} or (
            command.target == "invalidated"
            and fill is not None
            and (assessment.paper_result is None or assessment.paper_result.status != "closed")
        )
        event = OpportunityEvent(
            revision=row.revision + 1,
            previous=row.state,
            target=command.target,
            recorded_at=now,
            reason=command.reason,
            links=links,
            market=market,
            checks=assessment.checks,
            paper_result=assessment.paper_result,
            edge=assessment.edge,
            proofs=assessment.proofs,
        )
        try:
            updated = self.db.scalar(
                update(ResearchOpportunity)
                .where(
                    ResearchOpportunity.id == row.id,
                    ResearchOpportunity.revision == command.expected_revision,
                )
                .values(
                    state=command.target,
                    revision=event.revision,
                    holds_paper_slot=reserved,
                    paper_entry_identity=fill,
                    links=links.model_dump(mode="json"),
                    updated_at=utc(now),
                )
                .returning(ResearchOpportunity.id)
            )
            if updated is None:
                raise IdempotencyConflictError("证据卡已有新处置，请刷新后继续。")
            self._record(row, event, key, digest)
            self.db.commit()
        except IntegrityError as error:
            self.db.rollback()
            raise IdempotencyConflictError(
                "该证券已有纸面持仓，或该笔模拟入场已归属于另一张证据卡。"
            ) from error
        return self.get(identifier, snapshot, now)

    def _next_fill(
        self,
        row: ResearchOpportunity,
        command: OpportunityDisposition,
        assessment: OpportunityAssessment,
    ) -> str | None:
        fill = row.paper_entry_identity
        outcome = assessment.paper_result
        if command.target == "monitoring":
            entered_after = self._paper_since(row.id)
            if (
                outcome is None
                or outcome.entry_identity is None
                or not outcome.filled_at
                or entered_after is None
                or outcome.filled_at < entered_after
            ):
                raise IdempotencyConflictError("先关联纸面跟踪登记之后的同证券、同规则模拟成交。")
            if fill is not None and fill != outcome.entry_identity:
                raise IdempotencyConflictError("已有模拟入场不得更换成交身份。")
            fill = outcome.entry_identity
        if (
            command.target in {"closed", "reviewed"}
            and fill is not None
            and (outcome is None or outcome.status != "closed" or outcome.entry_identity != fill)
        ):
            raise IdempotencyConflictError("原模拟入场须有可核查的完整退出，才能结案或复盘。")
        if command.target == "reviewed" and not assessment.attribution_ready:
            raise IdempotencyConflictError("请关联本机会的复盘事实或经批准的独立归因结论。")
        return fill

    def _record(
        self,
        row: ResearchOpportunity,
        event: OpportunityEvent,
        key: str,
        digest: str,
    ) -> None:
        self.db.add(
            ResearchOpportunityEvent(
                opportunity_id=row.id,
                revision=event.revision,
                request_key=key,
                request_hash=digest,
                payload=event.model_dump(mode="json"),
            )
        )
        write_audit(
            self.db,
            "research_opportunity.recorded",
            "ResearchOpportunity",
            "保存机会处置和当时的证据审核。",
            self.owner,
            row.id,
            {
                "project_id": row.project_id,
                "revision": event.revision,
                "from": event.previous,
                "to": event.target,
            },
        )
