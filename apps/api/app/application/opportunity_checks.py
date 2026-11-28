"""汇总独立审核事实，并绑定同一主策略下的纸面成交和反馈。"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from app.application.advantage_research import AdvantageResearch
from app.application.holding_research import HoldingResearch
from app.application.portfolio_opening import OpeningConflict, OpeningForbidden, OpeningNotFound
from app.application.portfolio_risk import PortfolioRisks
from app.application.program_runs import ExecutionNotFoundError
from app.application.protection_research import ProtectionResearch
from app.application.quant_gateway import QuantGatewayError
from app.application.research_judgments import ResearchJudgments
from app.application.research_projects import utc
from app.application.strategy_evidence import StrategyEvidenceReviews
from app.application.strategy_versions import StrategyVersionConflict
from app.domain.research_judgments import CHINA
from app.domain.research_opportunities import (
    PAPER_CHECKS,
    DailyMarket,
    OpportunityCheck,
    OpportunityEdgeRead,
    OpportunityHoldingLink,
    OpportunityLinks,
    OpportunityOriginal,
    OpportunityPaperResult,
    OpportunityProof,
)
from app.domain.research_projects import ResearchReferenceRead
from app.domain.research_synthesis import ResearchConclusionDetail
from app.domain.strategy_routing import MARKET_FIT_BY_REGIME, SUB_STRATEGIES_BY_CODE
from app.domain.strategy_versions import StrategyPackageError
from app.models.research_judgment import ResearchEvidence


@dataclass(frozen=True)
class OpportunityAssessment:
    checks: tuple[OpportunityCheck, ...]
    paper_result: OpportunityPaperResult | None
    attribution_ready: bool
    actual_portfolio_pass: bool
    edge: OpportunityEdgeRead | None
    proofs: tuple[OpportunityProof, ...] = ()

    @property
    def paper_allowed(self) -> bool:
        return (
            self.edge is None or self.edge.health not in {"pause", "review"}
        ) and PAPER_CHECKS <= {item.code for item in self.checks if item.status == "passed"}

    @property
    def quantitative_ready(self) -> bool:
        return (
            self.paper_allowed
            and self.actual_portfolio_pass
            and all(item.status == "passed" for item in self.checks)
            and (
                self.edge is None
                or self.edge.net_expectancy is not None
                and self.edge.net_expectancy > 0
            )
        )


def _check(code, result: bool | None, passed: str, pending: str, blocked: str) -> OpportunityCheck:
    status: Literal["passed", "pending", "blocked"] = (
        "passed" if result is True else "blocked" if result is False else "pending"
    )
    return OpportunityCheck(
        code=code,
        status=status,
        reason=passed if result is True else blocked if result is False else pending,
    )


class OpportunityChecks:
    def __init__(self, reviews: StrategyEvidenceReviews, risks: PortfolioRisks) -> None:
        self.reviews, self.risks = reviews, risks
        self.research, self.projects = reviews.research, reviews.research.projects

    def _facts(self, project: UUID, links: OpportunityLinks):
        ids = set(links.facts)
        ids.update(
            item
            for item in (links.confirmation_id, links.execution_id, links.attribution_evidence_id)
            if item
        )
        if not ids:
            return {}
        try:
            return self.projects.evidence_sources(str(project), tuple(sorted(ids)), verify=True)
        except ExecutionNotFoundError:
            return {}

    def _conclusion(
        self,
        original: OpportunityOriginal,
        item: UUID | None,
        now: datetime,
    ) -> ResearchConclusionDetail | None:
        if item is None:
            return None
        try:
            result = self.research.get_conclusion(original.project_id, item, verify_results=True)
        except ExecutionNotFoundError:
            return None
        if (
            result.hypothesis_id != original.hypothesis_id
            or result.status != "approved"
            or result.review_blockers
            or result.review is None
            or result.review.reviewed_at > now
        ):
            return None
        return result

    def _strategy(self, original: OpportunityOriginal, strategy: UUID | None) -> bool | None:
        if not strategy:
            return None
        try:
            report = self.reviews.get(strategy)
        except (ExecutionNotFoundError, StrategyPackageError, StrategyVersionConflict):
            return False
        current = report.current
        return bool(
            report.certification.level == "L6"
            and current
            and current.assessment.project_id == original.project_id
            and current.assessment.routing_scope
            and current.assessment.routing_scope.sub_strategy == original.primary
        )

    def _portfolio(self, market: DailyMarket, links: OpportunityLinks) -> bool | None:
        if links.risk is None:
            return None
        scope = links.risk
        try:
            view = self.risks.get(
                str(scope.portfolio_id), str(scope.account_id), str(scope.assessment_id)
            )
        except (OpeningNotFound, OpeningForbidden, OpeningConflict, QuantGatewayError):
            return False
        return (
            view.decision == "within_limits"
            and view.is_current
            and view.technical is not None
            and view.valued_at.astimezone(CHINA).date() == market.trade_date
        )

    def edge(
        self,
        original: OpportunityOriginal,
        links: OpportunityLinks,
        market: DailyMarket,
        now: datetime,
    ) -> OpportunityEdgeRead | None:
        if links.edge_study_id is None:
            return None
        try:
            study = AdvantageResearch(self.projects, lambda: now).get(
                original.project_id, links.edge_study_id
            )
        except ExecutionNotFoundError:
            return None
        if (
            study.report is None
            or study.report.edge is None
            or study.origin != "project_evidence"
            or not study.source_available
            or study.plan.kind != "edge"
            or study.plan.strategy != original.primary
            or study.plan.regime not in {None, market.environment}
            or study.evaluated_at is None
            or study.evaluated_at > now
        ):
            return None
        point = study.report.edge.validation
        return OpportunityEdgeRead(
            study_id=study.id,
            title=study.title,
            sample_count=point.known_outcomes,
            effective_samples=point.clusters.effective_count,
            net_expectancy=point.net_expectancy,
            tail_loss=point.tail_loss,
            health=study.report.health.state if study.report.health else None,
        )

    def paper_result(
        self,
        original: OpportunityOriginal,
        holding: OpportunityHoldingLink | None,
        confirmation_id: UUID | None,
        now: datetime,
    ) -> OpportunityPaperResult | None:
        if holding is None:
            return None
        unavailable = OpportunityPaperResult(status="unavailable")
        try:
            base = HoldingResearch(self.projects, lambda: now).get(
                original.project_id, holding.study_id
            )
        except (ExecutionNotFoundError, ValueError):
            return unavailable
        if (
            base.origin != "project_evidence"
            or not base.source_available
            or base.report is None
            or base.design != "prospective"
            or base.created_at < original.observed_at
            or base.hypothesis_id != original.hypothesis_id
            or base.strategy != original.primary
            or base.confirmation_rule != original.confirmation_rule
            or base.policy.review_after != original.feedback_sessions
        ):
            return unavailable
        case = next((row for row in base.report.cases if row.case_id == holding.case_id), None)
        if (
            case is None
            or case.symbol != original.symbol
            or case.risk_price != original.risk_price
            or case.discovered_at < original.observed_at
            or case.confirmation is None
            or case.confirmation.evidence_id != confirmation_id
            or case.entry is None
            or not case.entry.identity
            or not case.entry.filled_at
            or case.entry.filled_at > now
            or case.entry.quantity <= 0
        ):
            return unavailable
        execution = next(
            (
                item.execution
                for item in case.variants
                if item.variant == "baseline" and item.horizon == original.holding_sessions
            ),
            None,
        )
        if execution is None:
            return unavailable
        feedback = next(
            (item for item in case.feedback if item.sessions == original.feedback_sessions), None
        )
        if original.planned_protection_arm and holding.protection_id is None:
            return OpportunityPaperResult(
                status="entry",
                filled_at=case.entry.filled_at,
                entry_identity=case.entry.identity,
                quantity=case.entry.quantity,
                remaining=case.entry.quantity,
                feedback=feedback,
            )
        if holding.protection_id is not None:
            if holding.protection_arm != original.planned_protection_arm:
                return unavailable
            try:
                protection = ProtectionResearch(self.projects, lambda: now).get(
                    original.project_id, holding.study_id, holding.protection_id
                )
            except (ExecutionNotFoundError, ValueError):
                return unavailable
            if protection.report is not None:
                if protection.origin != "project_evidence" or not protection.source_available:
                    return unavailable
                exit_case = next(
                    (row for row in protection.report.cases if row.case_id == holding.case_id), None
                )
                outcome = (
                    next(
                        (item for item in exit_case.outcomes if item.arm == holding.protection_arm),
                        None,
                    )
                    if exit_case
                    else None
                )
                if outcome is None or outcome.execution.entry.identity != case.entry.identity:
                    return unavailable
                if outcome.execution.exit_at and protection.created_at >= outcome.execution.exit_at:
                    return unavailable
                execution = outcome.execution
            else:
                return OpportunityPaperResult(
                    status="entry",
                    filled_at=case.entry.filled_at,
                    entry_identity=case.entry.identity,
                    quantity=case.entry.quantity,
                    remaining=case.entry.quantity,
                    feedback=feedback,
                )
        closed = bool(
            execution.remaining == 0
            and execution.sold == case.entry.quantity
            and execution.exit_at
            and execution.exit_at <= now
            and execution.net_return is not None
        )
        return OpportunityPaperResult(
            status="closed" if closed else "entry",
            filled_at=case.entry.filled_at,
            entry_identity=case.entry.identity,
            quantity=case.entry.quantity,
            remaining=execution.remaining,
            exited_at=execution.exit_at if closed else None,
            net_return=str(execution.net_return) if closed else None,
            feedback=feedback,
        )

    def evaluate(
        self,
        original: OpportunityOriginal,
        links: OpportunityLinks,
        market: DailyMarket,
        now: datetime,
        *,
        certified: bool | None = None,
    ) -> OpportunityAssessment:
        facts = self._facts(original.project_id, links)

        def fact(key: UUID | None, *, fresh: bool = False) -> bool | None:
            if key is None:
                return None
            source: tuple[ResearchEvidence, ResearchReferenceRead] | None = facts.get(key)
            if source is None:
                return False
            item, ref = source
            return (
                ref.state == "available"
                and item.category == "fact"
                and utc(item.created_at) <= now
                and utc(ref.known_at) <= now
                and (item.effective_on is None or item.effective_on <= now.astimezone(CHINA).date())
                and (
                    not fresh
                    or (
                        item.direction == "support"
                        and utc(ref.known_at) >= original.observed_at
                        and (
                            item.effective_on is None
                            or item.effective_on >= original.observed_at.astimezone(CHINA).date()
                        )
                    )
                )
            )

        active = (
            ResearchJudgments(self.projects, lambda: now)
            .get_hypothesis(original.project_id, original.hypothesis_id)
            .status
            == "active"
        )
        family = SUB_STRATEGIES_BY_CODE[original.primary].family
        fit = MARKET_FIT_BY_REGIME.get(market.environment, {}).get(family)
        market_pass = (
            False
            if market.blocker == "market_risk" or fit == "pause"
            else (None if market.blocker or fit is None else True)
        )
        recorded_facts = [fact(key) for key in links.facts]
        material = (
            None
            if not recorded_facts
            else bool(
                all(recorded_facts)
                and any(facts[key][0].direction == "support" for key in links.facts)
            )
        )
        edge = self.edge(original, links, market, now)
        historical = self._conclusion(original, links.return_conclusion_id, now)
        historical_pass = (
            None
            if not links.return_conclusion_id
            else bool(
                historical
                and historical.evidence_level in {"strategy_backtest", "out_of_sample_forward"}
                and any(
                    item.backtest and item.backtest.distribution and item.direction == "support"
                    for item in historical.evidence
                )
            )
        )
        if links.edge_study_id:
            historical_pass = bool(
                edge and edge.net_expectancy is not None and edge.tail_loss is not None
            )
        if edge and edge.health in {"pause", "review"}:
            risk_health = False
        else:
            risk_health = None
        portfolio_pass = self._portfolio(market, links)
        human = self._conclusion(original, links.human_risk_conclusion_id, now)
        human_fresh = bool(
            human
            and human.review
            and human.review.reviewed_at >= original.observed_at
            and any(
                item.category == "fact" and item.direction == "support" for item in human.evidence
            )
        )
        risk_pass = (
            False
            if portfolio_pass is False
            else None
            if portfolio_pass is None or not links.human_risk_conclusion_id
            else human_fresh
        )
        result = self.paper_result(original, links.holding, links.confirmation_id, now)
        attribution = self._conclusion(original, links.attribution_conclusion_id, now)
        attributed = bool(
            attribution
            and attribution.review
            and attribution.review.reviewed_at >= original.observed_at
            and (
                not result
                or not result.exited_at
                or attribution.review.reviewed_at >= result.exited_at
            )
        )
        if links.attribution_evidence_id and fact(links.attribution_evidence_id):
            _, written = facts[links.attribution_evidence_id]
            attributed |= utc(written.known_at) >= (
                result.exited_at if result and result.exited_at else original.observed_at
            )
        checks = (
            _check(
                "market_fit",
                market_pass,
                "当前可核对的市场状态允许该策略继续研究。",
                "待核对当期市场状态及适配矩阵。",
                "当前市场状态或系统性风险已暂停新机会。",
            ),
            _check(
                "certified_edge",
                self._strategy(original, links.strategy_version_id)
                if certified is None
                else certified,
                "同项目同子策略的固定版本已达到 L6。",
                "待关联已认证的固定策略版本。",
                "策略资格、子策略或项目来源未通过复核。",
            ),
            _check(
                "profit_driver",
                active,
                "唯一主策略及其盈利假设已固定。",
                "待核对假设。",
                "原盈利假设已失效或被取代。",
            ),
            _check(
                "right_confirmation",
                fact(links.confirmation_id, fresh=True),
                "原始方案登记后已有可用的确认事实。",
                "待关联登记后出现的右侧确认事实。",
                "确认事实不可用，或其时点早于原始登记。",
            ),
            _check(
                "verified_facts",
                material,
                "已核对选入的事实及支持来源。",
                "待关联支持事实和反方材料。",
                "选入材料缺少支持事实或存在不可用来源。",
            ),
            _check(
                "historical_risk",
                risk_health if risk_health is not None else historical_pass,
                "已有经核对的归档回测收益分布。",
                "待关联已获批的历史收益及尾部风险结论。",
                "条件优势健康度提示暂停或复核。"
                if risk_health is False
                else "原结论缺少可验真的历史收益分布。",
            ),
            _check("failure_condition", True, "初始风险价及证伪条件已随假设快照固定。", "", ""),
            _check("holding_exit", True, "反馈窗口、持有窗口和退出规则已登记。", "", ""),
            _check(
                "execution_feasibility",
                fact(links.execution_id, fresh=True),
                "已关联本机会登记后的可执行性事实。",
                "待核对交易单位、限价、停牌及结算条件。",
                "执行事实不可用，或时点早于原始登记。",
            ),
            _check(
                "portfolio_human",
                risk_pass,
                "当期固定组合风险及独立人工复核已通过。",
                "待关联同一交易日的固定风险评估和本假设的独立人工风险结论。",
                "组合超限、过期或人工风险结论不可用。",
            ),
        )
        proofs = tuple(
            OpportunityProof(
                id=identifier,
                title=item.title,
                statement=item.statement,
                direction=item.direction,
                category=item.category,
                known_at=utc(ref.known_at),
                source_state=ref.state,
            )
            for identifier, (item, ref) in facts.items()
        )
        return OpportunityAssessment(
            checks, result, attributed, portfolio_pass is True, edge, proofs
        )
