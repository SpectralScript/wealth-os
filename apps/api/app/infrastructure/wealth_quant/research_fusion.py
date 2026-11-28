"""核对封存结果时间线并调用 WealthQuant 的纸面对照入口。"""

from dataclasses import asdict
from datetime import datetime, time

from app.domain.research_fusion import (
    FusionCaseInput,
    FusionCreate,
    FusionJudgment,
    FusionReplay,
    FusionReportRead,
)
from app.domain.research_judgments import CHINA


def evaluate_fusion(
    plan: FusionCreate,
    packet: FusionReplay,
    cases: list[tuple[FusionCaseInput, FusionJudgment | None]],
) -> FusionReportRead:
    from wealth_quant.research.studies.opportunities.discretionary_comparison import (
        FusionLedgerDay,
        FusionOpportunity,
        compare_research_arms,
    )

    if packet.as_of < datetime.combine(plan.calendar[-1], time(15), CHINA):
        raise ValueError("冻结日历中的最后一日收盘后方可复算。")
    outcomes = {item.case_id: item for item in packet.outcomes}
    positions = {day: i for i, day in enumerate(plan.calendar)}
    if len(outcomes) != len(packet.outcomes) or not outcomes.keys() <= {
        case.case_id for case, _ in cases
    }:
        raise ValueError("收益只能关联已冻结的唯一观察。")
    opportunities = []
    for case, judgment in cases:
        formed_on = case.formed_at.astimezone(CHINA).date()
        i = positions[formed_on]
        entry = datetime.combine(plan.calendar[i + 1], time(9, 30), CHINA)
        settle = datetime.combine(plan.calendar[i + plan.horizon], time(15), CHINA)
        outcome = outcomes.get(case.case_id)
        if outcome:
            earliest = settle if outcome.if_selected_net_return is not None else entry
            if (
                outcome.known_at is not None
                and not earliest <= outcome.known_at <= packet.as_of
                or outcome.known_at is None
                and (
                    outcome.if_selected_net_return is not None or outcome.attempted_arms is not None
                )
            ):
                raise ValueError("模拟尝试和收益须在可成交或结算后、复算截止前可知。")
        opportunities.append(
            FusionOpportunity(
                case.case_id,
                formed_on,
                case.quant_selected,
                judgment.decision if judgment else None,
                case.risk_veto,
                judgment.minutes if judgment else 0,
                outcome.if_selected_net_return if outcome else None,
                outcome.attempted_arms if outcome else None,
            )
        )
    ledger = []
    for row in packet.ledger:
        if not datetime.combine(row.day, time(15), CHINA) <= row.known_at <= packet.as_of:
            raise ValueError("账户日收益须在该日收盘后、复算截止前可知。")
        ledger.append(FusionLedgerDay(row.day, {"q": row.q, "qh": row.qh, "h": row.h}))
    report = compare_research_arms(tuple(opportunities), plan.calendar, plan.horizon, tuple(ledger))
    return FusionReportRead.model_validate(asdict(report))
