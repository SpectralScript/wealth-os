"""装配原持有样本，使用 WealthQuant 复算退出证据和模拟成交。"""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import TYPE_CHECKING

from app.domain.holding_research import (
    HoldingCohortInput,
    HoldingCreate,
    HoldingReplayInput,
    HoldingReportRead,
)
from app.domain.protection_research import (
    ProtectionPolicy,
    ProtectionPreset,
    ProtectionPreviewRead,
    ProtectionPreviewRequest,
    ProtectionReplay,
    ProtectionReportRead,
)
from app.infrastructure.wealth_quant.holding_research import (
    native_candidates,
    native_holding_packet,
)

if TYPE_CHECKING:
    from wealth_quant.research.studies.opportunities.profit_protection import ExitPolicy


def native_exit_policy(policy: ProtectionPolicy) -> ExitPolicy:
    from wealth_quant.research.studies.opportunities.profit_protection import (
        ExitPolicy,
        TrailPolicy,
    )

    return ExitPolicy(
        **policy.model_dump(exclude={"trails"}),
        trails=tuple(TrailPolicy(**row.model_dump()) for row in policy.trails),
    )


def protection_preset(strategy: str, horizon: int) -> ProtectionPreset:
    from wealth_quant.research.studies.opportunities.profit_protection import (
        PROFILES,
        default_exit_policy,
    )

    group = strategy if strategy.startswith("A") else strategy[0]
    return ProtectionPreset(
        objective=PROFILES[group][2],
        policy=ProtectionPolicy.model_validate(asdict(default_exit_policy(strategy, horizon))),
    )


def preview_profit(command: ProtectionPreviewRequest) -> ProtectionPreviewRead:
    from wealth_quant.research.studies.opportunities.profit_protection import (
        TrailPolicy,
        profit_measures,
        protection_preview,
    )

    return ProtectionPreviewRead.model_validate(
        {
            "profit": asdict(profit_measures(command.entry, command.peak, command.price)),
            "simulation": tuple(
                asdict(row) for row in protection_preview(TrailPolicy(**command.trail.model_dump()))
            ),
        }
    )


def evaluate_protection(
    plan: HoldingCreate,
    cohort: HoldingCohortInput,
    archived: HoldingReplayInput,
    original: HoldingReportRead,
    policy: ProtectionPolicy,
    packet: ProtectionReplay,
) -> ProtectionReportRead:
    from wealth_quant.research.studies.opportunities.holding_feedback import HoldingPolicy
    from wealth_quant.research.studies.opportunities.protection_replay import (
        OriginalEntry,
        ProtectionBar,
        ProtectionEvidence,
        run_protection,
    )
    from wealth_quant.research.studies.trend.stock_event_execution import ExecutionCost

    assert plan.policy is not None
    positions = []
    for case in original.cases:
        fill = case.entry
        if not fill or fill.filled_at is None or fill.price is None or case.confirmed_at is None:
            continue
        review = next(
            (row for row in case.feedback if row.sessions == plan.policy.review_after), None
        )
        positions.append(
            OriginalEntry(
                case.case_id,
                case.confirmed_at,
                fill.filled_at,
                fill.price,
                fill.quantity,
                review.decision_at if review else None,
                review.close_r if review else None,
                review.residual_sum if review else None,
            )
        )
    result = run_protection(
        cohort.calendar,
        native_candidates(cohort),
        tuple(positions),
        native_holding_packet(archived),
        HoldingPolicy(**plan.policy.model_dump()),
        ExecutionCost(**plan.cost.model_dump()),
        native_exit_policy(policy),
        tuple(
            ProtectionBar(
                **row.model_dump(exclude={"high", "low", "close"}),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
            )
            for row in packet.bars
        ),
        tuple(
            ProtectionEvidence(**row.model_dump(exclude={"evidence_id"})) for row in packet.signals
        ),
        packet.as_of,
    )
    payload = asdict(result)
    evidence = {(row.case_id, row.day): row for row in packet.signals}
    for case in payload["cases"]:
        for point in case["trace"]:
            source = evidence.get((case["case_id"], point["day"]))
            if source:
                point["evidence_id"] = source.evidence_id
    return ProtectionReportRead.model_validate(payload)


def reentry_cost(
    sale_price: Decimal,
    purchase_price: Decimal,
    quantity: int,
    fee: Decimal | None,
) -> tuple[Decimal, Decimal | None]:
    from wealth_quant.backtest.engine_helpers import money

    price_difference = money((purchase_price - sale_price) * quantity)
    return price_difference, money(price_difference + fee) if fee is not None else None
