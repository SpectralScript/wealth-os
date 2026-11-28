"""组合已确认市场事实和本人策略证据，给出研究路由。"""

from sqlalchemy import and_, func, select

from app.application.strategy_evidence import StrategyEvidenceReviews, VerifiedEvidence
from app.domain.research_synthesis import ResearchConclusionDetail
from app.domain.research_validation import ResearchBacktestTrace
from app.domain.strategy_evidence import EvidenceStage, StrategyEvidenceAssessment
from app.domain.strategy_routing import (
    MARKET_FIT_BY_REGIME,
    SUB_STRATEGIES,
    SUB_STRATEGIES_BY_CODE,
    RouteReason,
    RoutingMarketFacts,
    StrategyResearchRoute,
    StrategyRouteSample,
    StrategyRouteVersion,
    market_blocker,
)
from app.models.strategy_evidence import StrategyEvidenceReview
from app.models.strategy_version import StrategyVersion


def _sample(
    verified: VerifiedEvidence, assessment: StrategyEvidenceAssessment, stage: EvidenceStage
) -> tuple[StrategyRouteSample, ResearchConclusionDetail, ResearchBacktestTrace] | None:
    check = next((item for item in assessment.checks if item.stage == stage), None)
    conclusion = verified.conclusions.get(check.conclusion_id) if check else None
    if conclusion is None:
        return None
    runs = {item.run_id: item.backtest for item in conclusion.validation_results if item.run_id}
    if len(runs) != 1:
        return None
    ((run_id, trace),) = runs.items()
    if trace is None or trace.distribution is None or trace.asset_id is None:
        return None
    return (
        StrategyRouteSample(
            run_id=run_id,
            conclusion_id=conclusion.id,
            asset_id=trace.asset_id,
            start=trace.start,
            end=trace.end,
            distribution=trace.distribution,
        ),
        conclusion,
        trace,
    )


class StrategyResearchRouting:
    def __init__(self, reviews: StrategyEvidenceReviews):
        self.reviews = reviews

    def _rows(self):
        review, version = StrategyEvidenceReview, StrategyVersion
        latest = (
            select(review.strategy_version_id, func.max(review.revision).label("revision"))
            .join(version, version.id == review.strategy_version_id)
            .where(version.owner_user_id == self.reviews.versions.owner)
            .group_by(review.strategy_version_id)
            .subquery()
        )
        return self.reviews.db.execute(
            select(version, review)
            .join(latest, latest.c.strategy_version_id == version.id)
            .join(
                review,
                and_(
                    review.strategy_version_id == version.id, review.revision == latest.c.revision
                ),
            )
            .order_by(version.name, version.version, version.id)
        ).all()

    def _check(
        self,
        entry: StrategyRouteVersion,
        version: StrategyVersion,
        assessment: StrategyEvidenceAssessment,
    ) -> RouteReason:
        if not self.reviews.versions.is_available(version):
            entry.gates["certification"] = "blocked"
            return "version_unavailable"
        if assessment.disposition != "candidate":
            entry.gates["certification"] = "pending"
            return "evidence_pending"
        verified = self.reviews.verify_for_routing(version, assessment)
        if not verified.candidate_ready:
            entry.gates["certification"] = "pending"
            return "evidence_pending"
        if self.reviews.certification(version, assessment, verified).level != "L6":
            entry.gates["certification"] = "pending"
            return "evidence_pending"
        entry.gates["certification"] = "passed"
        oos = _sample(verified, assessment, "out_of_sample")
        forward = _sample(verified, assessment, "forward_validation")
        if oos:
            entry.out_of_sample = oos[0]
        if forward:
            entry.forward = forward[0]
        if not oos or not forward:
            entry.gates["health"] = "pending"
            return "missing_sample"
        if SUB_STRATEGIES_BY_CODE[entry.scope.sub_strategy].product != "stock":
            # 当前可验真的固定归档回测只覆盖股票，ETF 证据须来自对应交易载体。
            entry.gates["certification"] = "pending"
            return "product_scope"
        oos_sample, oos_conclusion, oos_trace = oos
        forward_sample, forward_conclusion, forward_trace = forward
        if (
            oos_trace.parameters_hash != forward_trace.parameters_hash
            or oos_sample.asset_id != forward_sample.asset_id
            or oos_trace.initial_cash is None
            or oos_trace.initial_cash != forward_trace.initial_cash
            or oos_conclusion.validation_plan is None
            or forward_conclusion.validation_plan is None
            or oos_conclusion.validation_plan.benchmark
            != forward_conclusion.validation_plan.benchmark
        ):
            entry.gates["health"] = "pending"
            return "different_inputs"
        original, recent = (
            oos_sample.distribution.mean_net_return,
            forward_sample.distribution.mean_net_return,
        )
        entry.forward_mean_lower = recent < original
        # 短窗口回放提供过程证据。健康度须由同环境的固定历史分布给出。
        entry.gates["health"] = "pending"
        entry.gates["risk"] = "pending"
        return "health_evidence_pending"

    def read(self, snapshot: RoutingMarketFacts) -> StrategyResearchRoute:
        blocker = market_blocker(snapshot)
        market = snapshot.market
        entries = []
        for version, row in self._rows():
            assessment = StrategyEvidenceAssessment.model_validate(row.assessment)
            scope = assessment.routing_scope
            if scope is None:
                continue
            fit = MARKET_FIT_BY_REGIME.get(market, {}).get(assessment.family)
            reason: RouteReason = blocker or "market_mismatch"
            entry = StrategyRouteVersion(
                id=version.id,
                name=version.name,
                title=version.receipt["package"]["title"],
                version=version.version,
                project_id=row.project_id,
                review_revision=row.revision,
                scope=scope,
                reason=reason,
                market_fit=fit,
                gates={
                    "data": "passed"
                    if snapshot.status == "ok" and snapshot.engine_version
                    else "pending",
                    "certification": "skipped",
                    "market": "skipped",
                    "health": "skipped",
                    "risk": "blocked" if blocker == "market_risk" else "skipped",
                },
            )
            if blocker == "market_confirmation":
                entry.gates["market"] = "pending"
            elif blocker is None:
                if fit == "pause":
                    entry.gates["market"], entry.reason = "blocked", "matrix_pause"
                elif market not in scope.markets:
                    entry.gates["market"] = "blocked"
                elif fit == "observe":
                    entry.gates["market"], entry.reason = "observe", "matrix_observe"
                elif fit == "priority":
                    entry.gates["market"] = "passed"
                    if row.artifact_id != version.artifact_id:
                        entry.gates["certification"], entry.reason = (
                            "blocked",
                            "version_unavailable",
                        )
                    else:
                        entry.reason = self._check(entry, version, assessment)
            entries.append(entry)
        return StrategyResearchRoute(
            mode="research"
            if any(item.reason == "research_review" for item in entries)
            else "cash",
            market_status=snapshot.status,
            market=market,
            market_date=snapshot.trade_date,
            engine_version=snapshot.engine_version,
            market_risk=snapshot.risk,
            market_blocker=blocker,
            market_labels=snapshot.labels,
            definitions=SUB_STRATEGIES,
            versions=entries,
        )
