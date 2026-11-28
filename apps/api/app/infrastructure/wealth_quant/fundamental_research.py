"""把冻结的研究资料投影到 WealthQuant 基本面计算。"""

from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from app.domain.fundamental_research import (
    A1EPSInput,
    A1ResearchPlan,
    EarningsEventRead,
    FrozenFundamentalResearch,
    OperatingQualityRead,
)


def freeze_earnings_plan(
    plan: A1ResearchPlan, known_times: dict[UUID, datetime]
) -> FrozenFundamentalResearch:
    from wealth_quant.features.targets.fundamental_repricing import (
        EarningsDisclosure,
        EPSObservation,
        EventSession,
        ForecastSnapshot,
        assess_earnings_event,
        operating_quality,
        top_sue_quintile,
    )

    def prediction(row: A1EPSInput) -> ForecastSnapshot:
        return ForecastSnapshot(
            row.period, row.value, max(row.known_at, known_times[row.evidence_id]), row.basis
        )

    disclosures = tuple(
        EarningsDisclosure(
            row.disclosure_id,
            plan.period,
            row.published_at,
            max(row.known_at, known_times[row.evidence_id]),
            row.kind,
            row.material,
            row.eps,
            row.basis,
            row.form,
        )
        for row in plan.disclosures
    )
    history = tuple(
        EPSObservation(
            row.period, row.value, max(row.known_at, known_times[row.evidence_id]), row.basis
        )
        for row in plan.quarters
    )
    sessions = []
    for row in plan.sessions:
        evidence_id = row.evidence_id or plan.market_evidence_id
        has_data = any(
            value is not None
            for value in (
                row.stock_return,
                row.industry_return,
                row.stock_overnight,
                row.industry_overnight,
            )
        )
        if has_data and (row.price_known_at is None or evidence_id is None):
            raise ValueError("填写行情收益时须关联同项目事实并注明收益可知时间。")
        known = (
            max(row.price_known_at, known_times[evidence_id])
            if row.price_known_at and evidence_id
            else row.price_known_at
        )
        if known is not None and known > plan.as_of:
            raise ValueError("实际收益的可知时间不能超过研究截止时间。")
        sessions.append(
            EventSession(
                row.open_at,
                row.close_at,
                known,
                row.stock_return,
                row.industry_return,
                row.stock_overnight,
                row.industry_overnight,
            )
        )
    revision = None
    if plan.annual_forecasts is not None:
        previous, current = plan.annual_forecasts
        revision = (prediction(previous), prediction(current))
    expected = prediction(plan.expected_quarter) if plan.expected_quarter else None
    if any(
        row.known_at > plan.as_of
        for row in (*disclosures, *history, *(revision or ()), *((expected,) if expected else ()))
    ):
        raise ValueError("实际披露、季度盈利和预期快照须在研究截止时间前可知。")
    cohort = plan.cohort
    if cohort and plan.symbol in cohort.peer_scores:
        raise ValueError("SUE 对照股票池应排除当前研究证券，其 SUE 由已冻结财务资料计算。")
    admission_ids = (
        plan.governance_evidence_id,
        plan.liquidity_evidence_id,
        plan.quality.evidence_id if plan.quality else None,
        cohort.evidence_id if cohort else None,
    )
    admission_times = [known_times[identifier] for identifier in admission_ids if identifier]
    if cohort:
        admission_times.append(cohort.known_at)
    result = assess_earnings_event(
        disclosures,
        history,
        sessions,
        as_of=plan.as_of,
        expected_quarter=expected,
        alternate_scale=plan.alternate_scale,
        annual_revision=revision,
        admission_known_at=max(admission_times, default=None),
    )
    ranking = None
    if cohort and result.sue is not None:
        ranking = plan.symbol in top_sue_quintile({**cohort.peer_scores, plan.symbol: result.sue})
    quality = None
    if plan.quality:
        values = plan.quality.model_dump(exclude={"evidence_id"})
        quality = OperatingQualityRead.model_validate(asdict(operating_quality(**values)))
    return FrozenFundamentalResearch(
        plan=plan,
        earnings=EarningsEventRead.model_validate(
            {
                **asdict(result),
                "cohort_size": len(cohort.peer_scores) + 1 if cohort else None,
                "top_sue_quintile": ranking,
            }
        ),
        quality=quality,
        event_key=f"{plan.symbol}:{plan.period.isoformat()}",
    )
