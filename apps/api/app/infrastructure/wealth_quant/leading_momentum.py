"""把宿主的固定量价资料装配为 WealthQuant 时点研究输入。"""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import TYPE_CHECKING

from app.domain.leading_momentum import (
    FrozenLeadingStudy,
    LeadingAssessmentRead,
    LeadingPlan,
    LeadingPolicyInput,
    LeadingSnapshotInput,
)
from app.domain.leading_momentum_replay import LeadingReplayInput, LeadingReplayRead

if TYPE_CHECKING:
    from wealth_quant.strategy.leading_momentum.contracts import LeadingPolicy, LeadingSnapshot


def native_policy(policy: LeadingPolicyInput) -> LeadingPolicy:
    from wealth_quant.strategy.leading_momentum.contracts import LeadingPolicy

    values = policy.model_dump(exclude_none=True)
    if policy.profile == "c_core":
        values.setdefault("pullback_sessions", 20)
        values.setdefault("extension_limit", 3.0)
    if "extension_limit" in policy.model_fields_set:
        values["extension_limit"] = policy.extension_limit
    return LeadingPolicy(**values)


def native_snapshot(source: LeadingSnapshotInput) -> LeadingSnapshot:
    from wealth_quant.strategy.leading_momentum.contracts import (
        LeadingMarketDay,
        LeadingSector,
        LeadingSectorDay,
        LeadingSnapshot,
        LeadingStock,
        LeadingStockDay,
    )

    return LeadingSnapshot(
        **source.model_dump(exclude={"market", "sectors", "stocks"}),
        market=tuple(LeadingMarketDay(**row.model_dump()) for row in source.market),
        sectors=tuple(
            LeadingSector(
                **item.model_dump(exclude={"bars"}),
                bars=tuple(LeadingSectorDay(**row.model_dump()) for row in item.bars),
            )
            for item in source.sectors
        ),
        stocks=tuple(
            LeadingStock(
                **item.model_dump(exclude={"bars"}),
                bars=tuple(LeadingStockDay(**row.model_dump()) for row in item.bars),
            )
            for item in source.stocks
        ),
    )


def evaluate_leading(plan: LeadingPlan) -> FrozenLeadingStudy:
    from wealth_quant.strategy.leading_momentum import assess_leading_momentum

    policy = native_policy(plan.policy)
    result = assess_leading_momentum(native_snapshot(plan.snapshot), policy)
    return FrozenLeadingStudy(
        plan=plan.model_copy(update={"policy": LeadingPolicyInput.model_validate(asdict(policy))}),
        result=LeadingAssessmentRead.model_validate(asdict(result)),
    )


def replay_leading(
    study: FrozenLeadingStudy, packet: LeadingReplayInput, fingerprint: str
) -> LeadingReplayRead:
    from wealth_quant.features.computation.residual_momentum import ResidualModel, ResidualMomentum
    from wealth_quant.research.studies.trend.leading_momentum import (
        LeadingFollowup,
        run_leading_replay,
    )
    from wealth_quant.research.studies.trend.leading_momentum_execution import (
        ExecutionBar,
        ExecutionCost,
        ExecutionStock,
    )
    from wealth_quant.strategy.leading_momentum.contracts import (
        LeadingAssessment,
        LeadingAttributionPoint,
        LeadingMarketDay,
        LeadingSectorDay,
        LeadingSectorRead,
        LeadingStockDay,
        LeadingStockRead,
        ShapeRead,
    )

    snapshot, policy = native_snapshot(study.plan.snapshot), native_policy(study.plan.policy)
    frozen = study.result
    stocks = []
    for row in frozen.stocks:
        residual = row.residual
        native = (
            ResidualMomentum(
                **residual.model_dump(exclude={"model"}),
                model=ResidualModel(**residual.model.model_dump()),
            )
            if residual
            else None
        )
        stocks.append(
            LeadingStockRead(
                **row.model_dump(exclude={"residual", "shapes", "attribution"}),
                residual=native,
                shapes=tuple(ShapeRead(**shape.model_dump()) for shape in row.shapes),
                attribution=tuple(
                    LeadingAttributionPoint(**point.model_dump()) for point in row.attribution
                ),
            )
        )
    assessment = LeadingAssessment(
        **frozen.model_dump(exclude={"sectors", "stocks"}),
        sectors=tuple(LeadingSectorRead(**row.model_dump()) for row in frozen.sectors),
        stocks=tuple(stocks),
    )
    cost_values = packet.cost.model_dump()
    if policy.profile == "c_core" and "participation" not in packet.cost.model_fields_set:
        cost_values["participation"] = Decimal("1")
    result = run_leading_replay(
        snapshot,
        assessment,
        LeadingFollowup(
            as_of=packet.as_of,
            sessions=packet.sessions,
            market=tuple(LeadingMarketDay(**item.model_dump()) for item in packet.market),
            sectors={
                key: tuple(LeadingSectorDay(**item.model_dump()) for item in items)
                for key, items in packet.sectors.items()
            },
            stocks={
                key: tuple(LeadingStockDay(**item.model_dump()) for item in items)
                for key, items in packet.stocks.items()
            },
            instruments=tuple(ExecutionStock(**row.model_dump()) for row in packet.instruments),
            execution=tuple(ExecutionBar(**row.model_dump()) for row in packet.execution),
            cost=ExecutionCost(**cost_values),
        ),
        policy,
    )
    return LeadingReplayRead.model_validate({**asdict(result), "input_fingerprint": fingerprint})
