"""以 WealthQuant 股票研究公共接口计算冻结截面和原价回放。"""

from dataclasses import asdict

from app.domain.residual_reversal import (
    FrozenReversalStudy,
    ReversalAssessmentRead,
    ReversalEventInput,
    ReversalPlan,
    ReversalPolicyInput,
)
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.infrastructure.wealth_quant.leading_momentum import native_snapshot


def reversal_snapshot(plan: ReversalPlan):
    from wealth_quant.strategy.residual_reversal.contracts import ReversalSnapshot

    return ReversalSnapshot(plan.scope, native_snapshot(plan.snapshot), native_events(plan.events))


def native_events(rows: tuple[ReversalEventInput, ...]):
    from wealth_quant.strategy.residual_reversal.contracts import ReversalEvent

    return tuple(
        ReversalEvent(**row.model_dump(exclude={"evidence_id"}), evidence_id=str(row.evidence_id))
        for row in rows
    )


def evaluate_reversal(plan: ReversalPlan) -> FrozenReversalStudy:
    from wealth_quant.strategy.residual_reversal import assess_reversal
    from wealth_quant.strategy.residual_reversal.contracts import ReversalPolicy

    policy = ReversalPolicy(**plan.policy.model_dump(exclude_none=True))
    result = assess_reversal(reversal_snapshot(plan), policy)
    return FrozenReversalStudy(
        plan=plan.model_copy(update={"policy": ReversalPolicyInput.model_validate(asdict(policy))}),
        result=ReversalAssessmentRead.model_validate(asdict(result)),
    )


def replay_reversal(
    study: FrozenReversalStudy, packet: ReversalReplayInput, fingerprint: str
) -> ReversalReplayRead:
    from wealth_quant.research.studies.trend.residual_reversal import (
        ReversalFollowup,
        run_reversal_replay,
    )
    from wealth_quant.research.studies.trend.stock_event_execution import (
        ExecutionBar,
        ExecutionCost,
        ExecutionStock,
    )
    from wealth_quant.strategy.residual_reversal.contracts import ReversalPolicy
    from wealth_quant.strategy.stock_research_data import (
        StockResearchDay,
        StockResearchMarketDay,
        StockResearchSectorDay,
    )

    result = run_reversal_replay(
        reversal_snapshot(study.plan),
        ReversalPolicy(**study.plan.policy.model_dump(exclude_none=True)),
        study.result.engine_version,
        ReversalFollowup(
            as_of=packet.as_of,
            sessions=packet.sessions,
            market=tuple(StockResearchMarketDay(**row.model_dump()) for row in packet.market),
            sectors={
                code: tuple(StockResearchSectorDay(**row.model_dump()) for row in rows)
                for code, rows in packet.sectors.items()
            },
            stocks={
                symbol: tuple(StockResearchDay(**row.model_dump()) for row in rows)
                for symbol, rows in packet.stocks.items()
            },
            events=native_events(packet.events),
            instruments=tuple(ExecutionStock(**row.model_dump()) for row in packet.instruments),
            execution=tuple(ExecutionBar(**row.model_dump()) for row in packet.execution),
            cost=ExecutionCost(**packet.cost.model_dump()),
        ),
    )
    return ReversalReplayRead.model_validate(
        {
            **asdict(result),
            "input_fingerprint": fingerprint,
            "events": (*study.plan.events, *packet.events),
        }
    )
