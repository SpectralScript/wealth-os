"""通过 WealthQuant 的公共研究入口装配候选、时点行情和成交资料。"""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from app.domain.holding_research import (
    HoldingCohortInput,
    HoldingCreate,
    HoldingPolicyInput,
    HoldingReplayInput,
    HoldingReportRead,
)

if TYPE_CHECKING:
    from wealth_quant.research.studies.opportunities.holding_replay import (
        HoldingCandidate,
        HoldingPacket,
    )


def policy_presets() -> dict[str, HoldingPolicyInput]:
    from wealth_quant.research.studies.opportunities.holding_feedback import holding_policy_presets

    return {
        key: HoldingPolicyInput.model_validate(asdict(policy))
        for key, policy in holding_policy_presets().items()
    }


def freeze_policy(command: HoldingCreate) -> HoldingCreate:
    from wealth_quant.research.studies.opportunities.holding_feedback import HoldingPolicy

    preset = command.strategy if command.strategy.startswith("A") else command.strategy[0]
    selected = command.policy or policy_presets()[preset]
    HoldingPolicy(**selected.model_dump())
    return command.model_copy(update={"policy": selected})


def native_candidates(cohort: HoldingCohortInput) -> tuple[HoldingCandidate, ...]:
    from wealth_quant.research.studies.opportunities.holding_replay import HoldingCandidate

    return tuple(HoldingCandidate(**row.model_dump()) for row in cohort.candidates)


def native_holding_packet(packet: HoldingReplayInput) -> HoldingPacket:
    from wealth_quant.research.studies.execution.sentiment_order_replay import (
        DailyMark,
        MinuteQuote,
        QueueObservation,
    )
    from wealth_quant.research.studies.opportunities.holding_feedback import FeedbackSlice
    from wealth_quant.research.studies.opportunities.holding_replay import (
        HoldingConfirmation,
        HoldingPacket,
    )
    from wealth_quant.research.studies.trend.stock_event_execution import (
        ExecutionBar,
        ExecutionStock,
    )

    return HoldingPacket(
        as_of=packet.as_of,
        confirmations=tuple(
            HoldingConfirmation(**row.model_dump(exclude={"evidence_id", "reason"}))
            for row in packet.confirmations
        ),
        feedback=tuple(FeedbackSlice(**row.model_dump()) for row in packet.feedback),
        instruments=tuple(ExecutionStock(**row.model_dump()) for row in packet.instruments),
        daily=tuple(ExecutionBar(**row.model_dump()) for row in packet.daily),
        quotes=tuple(MinuteQuote(**row.model_dump()) for row in packet.quotes),
        marks=tuple(DailyMark(**row.model_dump()) for row in packet.marks),
        queues=tuple(QueueObservation(**row.model_dump()) for row in packet.queues),
    )


def evaluate_holding(
    command: HoldingCreate, cohort: HoldingCohortInput, packet: HoldingReplayInput
) -> HoldingReportRead:
    from wealth_quant.research.studies.opportunities.holding_feedback import HoldingPolicy
    from wealth_quant.research.studies.opportunities.holding_replay import compare_holding_rules
    from wealth_quant.research.studies.trend.stock_event_execution import ExecutionCost

    assert command.policy is not None
    report = compare_holding_rules(
        cohort.calendar,
        native_candidates(cohort),
        HoldingPolicy(**command.policy.model_dump()),
        native_holding_packet(packet),
        ExecutionCost(**command.cost.model_dump()),
    )
    values = asdict(report)
    sources = {row.case_id: row for row in packet.confirmations}
    for row in values["cases"]:
        row["confirmation"] = sources.get(row["case_id"])
    return HoldingReportRead.model_validate(values)
