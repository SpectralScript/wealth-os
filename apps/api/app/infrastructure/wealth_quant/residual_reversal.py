"""以 WealthQuant 股票研究公共接口计算冻结截面和原价回放。"""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import TYPE_CHECKING

from app.domain.residual_reversal import (
    FrozenReversalStudy,
    ReversalAssessmentRead,
    ReversalEventInput,
    ReversalPlan,
    ReversalPolicyInput,
)
from app.domain.residual_reversal_replay import ReversalReplayInput, ReversalReplayRead
from app.infrastructure.wealth_quant.leading_momentum import native_snapshot

if TYPE_CHECKING:
    from wealth_quant.strategy.residual_reversal.contracts import (
        ReversalEvent,
        ReversalPolicy,
        ReversalSnapshot,
    )


def reversal_snapshot(plan: ReversalPlan) -> ReversalSnapshot:
    from wealth_quant.strategy.residual_reversal.contracts import ReversalSnapshot

    return ReversalSnapshot(plan.scope, native_snapshot(plan.snapshot), native_events(plan.events))


def native_events(rows: tuple[ReversalEventInput, ...]) -> tuple[ReversalEvent, ...]:
    from wealth_quant.strategy.residual_reversal.contracts import ReversalEvent

    return tuple(
        ReversalEvent(**row.model_dump(exclude={"evidence_id"}), evidence_id=str(row.evidence_id))
        for row in rows
    )


def native_policy(input_policy: ReversalPolicyInput) -> ReversalPolicy:
    from wealth_quant.strategy.residual_reversal.contracts import ReversalPolicy

    values = input_policy.model_dump(exclude_none=True)
    if values.get("minimum_float_value") == 0:
        values["minimum_float_value"] = None
    return ReversalPolicy(**values)


def evaluate_reversal(plan: ReversalPlan) -> FrozenReversalStudy:
    from wealth_quant.strategy.residual_reversal import assess_reversal

    policy = native_policy(plan.policy)
    result = assess_reversal(reversal_snapshot(plan), policy)
    frozen = asdict(policy)
    if policy.minimum_float_value is None:
        frozen["minimum_float_value"] = 0
    return FrozenReversalStudy(
        plan=plan.model_copy(update={"policy": ReversalPolicyInput.model_validate(frozen)}),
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
    from wealth_quant.strategy.stock_research_data import (
        StockResearchDay,
        StockResearchMarketDay,
        StockResearchSectorDay,
    )

    policy = native_policy(study.plan.policy)
    costs = packet.cost.model_dump()
    if policy.profile == "e_core" and "participation" not in packet.cost.model_fields_set:
        costs["participation"] = Decimal(1)
    result = run_reversal_replay(
        reversal_snapshot(study.plan),
        policy,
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
            cost=ExecutionCost(**costs),
        ),
    )
    return ReversalReplayRead.model_validate(
        {
            **asdict(result),
            "input_fingerprint": fingerprint,
            "events": (*study.plan.events, *packet.events),
        }
    )
