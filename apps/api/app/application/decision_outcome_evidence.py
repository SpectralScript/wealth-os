"""复用账本与量化公共结果，装配一次只读核验证据。"""

from decimal import Decimal

from pydantic import ValidationError

from app.application.investment_decisions import InvestmentDecisions
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.portfolio_performance import PortfolioPerformance
from app.application.portfolio_valuation import ValuationRejected
from app.application.quant_gateway import QuantGatewayError
from app.core.time import ensure_china_timezone, now_china
from app.domain.decision_outcomes import (
    OutcomeEvidence,
    OutcomePreview,
    OutcomeSources,
    ReviewAttribution,
    ReviewTradeEvidence,
    ReviewValuationEvidence,
    ReviewWeight,
)
from app.domain.execution_identity import content_hash
from app.domain.external_facts import FactImportDetail
from app.domain.investment_decisions import DecisionRead, DecisionSummary
from app.domain.portfolio_performance import PerformanceQuery, PerformanceTrade
from app.domain.portfolio_risk import CASH_ASSET


class DecisionOutcomeEvidence:
    def __init__(self, decisions: InvestmentDecisions, performance: PortfolioPerformance) -> None:
        self.decisions = decisions
        self.performance = performance
        self.valuations = performance.valuations

    def preview(self, sources: OutcomeSources) -> OutcomePreview:
        decision = self.decisions.get(sources.portfolio_id, sources.account_id, sources.decision_id)
        if decision.evidence_hash != sources.decision_evidence_hash:
            raise OpeningConflict("决定证据摘要不匹配，请重新读取原决定。")
        if sources.trades and decision.outcome != "approved":
            raise OpeningConflict("只有曾接受方案的决定可以核验对应成交。")
        trades = self._trades(sources, decision)
        actual = (
            self._actual_valuation(sources, decision, trades)
            if sources.actual_valuation_id
            else None
        )
        proposal = decision.evidence.proposal
        evidence = OutcomeEvidence(
            portfolio_id=sources.portfolio_id,
            account_id=sources.account_id,
            decision=DecisionSummary.model_validate(
                decision.model_dump(include=set(DecisionSummary.model_fields))
            ),
            opportunity=decision.evidence.opportunity,
            decision_evidence_hash=decision.evidence_hash,
            decision_retired_at=decision.retired_at,
            decision_valuation_id=proposal.valuation_id,
            decision_valuation_hash=proposal.evidence.valuation_hash,
            decision_risk_id=proposal.risk_id,
            trades=trades,
            actual_valuation=actual,
            attribution=self._attribution(sources, proposal.valuation_id),
        )
        return OutcomePreview(
            evidence=evidence,
            evidence_hash="sha256:" + content_hash(evidence.model_dump(mode="json")),
        )

    def _trades(self, sources: OutcomeSources, decision: DecisionRead) -> list[ReviewTradeEvidence]:
        now = now_china()
        batches: dict[str, FactImportDetail] = {}
        result = []
        for ref in sorted(sources.trades, key=lambda row: (row.batch_id, row.row_number)):
            if ref.batch_id not in batches:
                batches[ref.batch_id] = self.valuations.facts.get(
                    sources.portfolio_id, sources.account_id, ref.batch_id
                )
            batch = batches[ref.batch_id]
            posting = next(
                (
                    item
                    for item in batch.postings
                    if item.id == ref.posting_id and item.action == "confirm"
                ),
                None,
            )
            if batch.status != "confirmed" or posting is None:
                raise OpeningConflict("请选择仍有效的原账单确认回执。")
            row = next((item for item in batch.rows if item.row_number == ref.row_number), None)
            if row is None or row.record_type != "trade":
                raise OpeningConflict("请选择所选账单中的具体成交行。")
            try:
                trade = PerformanceTrade.from_fact(row)
            except ValidationError as error:
                raise OpeningConflict("确认账单缺少可核验的成交字段。") from error
            if not decision.confirmed_at <= trade.traded_at <= now:
                raise OpeningConflict("关联成交须已发生且不早于原人工确认时间。")
            result.append(
                ReviewTradeEvidence(
                    **ref.model_dump(),
                    statement_sha256=batch.source_sha256,
                    source_file_name=batch.source_file_name,
                    confirmed_at=ensure_china_timezone(posting.recorded_at),
                    external_id=str(row.normalized_data["external_id"]),
                    trade=trade,
                )
            )
        return result

    def _actual_valuation(
        self, sources: OutcomeSources, decision: DecisionRead, trades: list[ReviewTradeEvidence]
    ) -> ReviewValuationEvidence:
        assert sources.actual_valuation_id is not None
        actual = self.valuations.get(
            sources.portfolio_id, sources.account_id, sources.actual_valuation_id
        )
        if (
            not trades
            or actual.valued_at > now_china()
            or actual.checkpoint_id not in {row.posting_id for row in trades}
            or any(row.trade.traded_at > actual.valued_at for row in trades)
        ):
            raise OpeningConflict("对照估值须取自所选成交的确认回执，且已覆盖全部所选成交时点。")
        proposal = decision.evidence.proposal
        target = (
            next(
                (
                    row.native.weights
                    for row in proposal.result.alternatives
                    if row.scenario == decision.scenario and row.native is not None
                ),
                {},
            )
            if proposal.result
            else {}
        )
        names = {row.instrument_id: row.symbol for row in proposal.evidence.exposures}
        names.update((row.instrument_id, row.symbol) for row in actual.business_input.price.prices)
        names[CASH_ASSET] = "现金"
        actual_weights = actual.valuation.weights
        return ReviewValuationEvidence(
            id=actual.id,
            valuation_hash=actual.valuation_hash,
            checkpoint_id=actual.checkpoint_id,
            valued_at=actual.valued_at,
            weights=[
                ReviewWeight(
                    instrument_id=asset,
                    symbol=names.get(asset, asset),
                    target_weight=target.get(asset),
                    actual_weight=Decimal(actual_weights.get(asset, "0")),
                )
                for asset in sorted(set(actual_weights) | set(target))
            ],
        )

    def _attribution(self, sources: OutcomeSources, start: str) -> ReviewAttribution | None:
        if sources.benchmark is None or sources.actual_valuation_id is None:
            return None
        try:
            value = self.performance.evaluate(
                PerformanceQuery(
                    portfolio_id=sources.portfolio_id,
                    account_id=sources.account_id,
                    start_valuation_id=start,
                    end_valuation_id=sources.actual_valuation_id,
                    benchmark_reference_id=sources.benchmark.reference_id,
                    benchmark_symbol=sources.benchmark.symbol,
                )
            )
        except (OpeningConflict, OpeningNotFound, ValuationRejected):
            return ReviewAttribution(
                state="unavailable", reason="区间、连续确认账单或固定价格基准未满足归因条件。"
            )
        except QuantGatewayError:
            return ReviewAttribution(
                state="unavailable", reason="固定数据或量化公共能力当前不可用，仍可保存人工复盘。"
            )
        return ReviewAttribution(
            state="ready",
            benchmark=value.benchmark,
            source_identity=value.source_identity,
            result=value.result,
        )
