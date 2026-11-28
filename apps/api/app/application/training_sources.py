"""从已冻结的项目回放生成盲测材料与单独存放的结果。"""

import re
from datetime import datetime
from decimal import Decimal

from app.application.research_projects import utc
from app.domain.holding_research import HoldingInputs, HoldingStudyDetail
from app.domain.research_judgments import CHINA
from app.domain.research_projects import ResearchReferenceRead
from app.domain.research_training import (
    CaseOutcome,
    TrainingContext,
    TrainingOutcomeRead,
    TrainingPreview,
    TrainingPrice,
    TrainingStudySource,
)
from app.domain.strategy_routing import SubStrategyCode
from app.models.research_judgment import ResearchEvidence

IDENTIFIERS = re.compile(
    r"\d{6}\.(?:SH|SZ|BJ)|\b(?:19|20)\d\d[-/.年]\d{1,2}|(?:https?|zotero)://", re.I
)


def relative_prices(
    points: list[tuple[int, Decimal]], pivot: int, basis: Decimal
) -> tuple[TrainingPrice, ...]:
    return tuple(
        TrainingPrice(session=session - pivot, index=round(float(price / basis * 100), 4))
        for session, price in points
    )


def anonymous_context(
    context: TrainingContext,
    source: tuple[ResearchEvidence, ResearchReferenceRead],
    formed_at: datetime,
) -> str:
    evidence, reference = source
    if (
        evidence.category != "fact"
        or reference.state != "available"
        or utc(reference.known_at) > formed_at
        or evidence.effective_on is not None
        and evidence.effective_on > formed_at.astimezone(CHINA).date()
        or IDENTIFIERS.search(context.anonymous_excerpt)
    ):
        raise ValueError("请为候选使用当时可得、当前可核验的事实，并去除原日期、证券代码及链接。")
    return context.anonymous_excerpt


def historical_cases(
    source: TrainingStudySource,
    study: HoldingStudyDetail,
    inputs: HoldingInputs,
    contexts: dict[str, str],
):
    assert study.report is not None and inputs.replay is not None
    calendar, packet = inputs.cohort.calendar, inputs.replay
    sessions = {day: index for index, day in enumerate(calendar)}
    prices: dict[str, dict[int, tuple[datetime, Decimal]]] = {}
    for row in packet.daily:
        prices.setdefault(row.symbol, {})[sessions[row.day]] = row.close_known_at, row.close
    for row in packet.marks:
        prices.setdefault(row.symbol, {})[sessions[row.day]] = row.known_at, row.close
    horizon = study.policy.holding_windows[-1]
    for case in study.report.cases:
        pivot = sessions[case.discovered_at.astimezone(CHINA).date()]
        observations = sorted(prices.get(case.symbol, {}).items())
        past = [
            (session, close)
            for session, (known_at, close) in observations
            if pivot - 30 <= session <= pivot and known_at <= case.discovered_at
        ]
        bound = pivot + study.policy.confirmation_limit + horizon + 1
        future = [
            (session, close)
            for session, (known_at, close) in observations
            if pivot <= session <= bound and case.discovered_at < known_at <= packet.as_of
        ]
        basis = next((price for _, price in past or future), Decimal(1))

        execution = next(
            (
                item.execution
                for item in case.variants
                if item.variant == "baseline" and item.horizon == horizon
            ),
            None,
        )
        classification: CaseOutcome = "unresolved"
        if execution and execution.status == "entry_blocked":
            classification = "no_fill"
        elif (
            execution
            and execution.entry.quantity > 0
            and execution.net_return is not None
            and execution.remaining == 0
        ):
            classification = (
                "gain"
                if execution.net_return > 0
                else "loss"
                if execution.net_return < 0
                else "flat"
            )
        yield (
            case.case_id,
            TrainingPreview(
                prices=relative_prices(past, pivot, basis), context=contexts.get(case.case_id)
            ),
            TrainingOutcomeRead(
                classification=classification,
                formed_at=case.discovered_at,
                symbol=case.symbol,
                source=source,
                evidence_id=study.result_evidence_id,
                benchmark="冻结的固定持有对照",
                horizon=horizon,
                prices=relative_prices(future, pivot, basis),
                execution=execution,
                confirmation_state=case.confirmation_state,
                feedback=case.feedback,
            ),
        )


DEMO_OUTCOMES = (
    (
        "gain",
        (104, 107, 109, 107, 111),
        0.0633,
        0.004,
        "退出时收益为正。复盘原确认条件和风险承担是否足以支持当时的决定。",
    ),
    (
        "loss",
        (104, 99, 96, 97, 95),
        -0.0905,
        0.004,
        "出现负向结果。结合事前条件区分正常波动、结构失效与规则本身的问题。",
    ),
    (
        "no_fill",
        (106, 110, 109, 104, 102),
        None,
        None,
        "模拟入场未成交。后续价格路径仅用于研究机会成本。",
    ),
)

DEMO_CONTEXT = {
    "A": "披露的主营业务收入改善，新增订单交付仍待观察。一次性损益尚需核实。",
    "B": "两个行业同时跑赢基准，领先方向广度改善，排名仍在发生变化。",
    "C": "所属行业相对市场走强，个股出现残差强度改善，前高附近成交活跃。",
    "D": "共同抛售后创新低数量下降，价格仍在中期回撤区间，广度略有回升。",
    "E": "行业基本企稳，个股出现异常负残差，短期扰动对长期盈利的影响仍待证实。",
    "F": "活跃证券隔夜反馈改善，题材正在扩散。涨停队列和次日流动性仍有不确定性。",
}


def demo_cases(strategy: SubStrategyCode):
    prior = (100, 98, 99, 102, 101)
    for index, (classification, series, net, fees, note) in enumerate(DEMO_OUTCOMES):
        yield (
            str(index),
            TrainingPreview(
                prices=tuple(
                    TrainingPrice(session=i - 4, index=price) for i, price in enumerate(prior)
                ),
                context=DEMO_CONTEXT[strategy[0]],
            ),
            TrainingOutcomeRead(
                classification=classification,
                benchmark="合成对照",
                horizon=len(series),
                prices=tuple(
                    TrainingPrice(session=i + 1, index=price) for i, price in enumerate(series)
                ),
                example_net_return=net,
                example_fees=fees,
                notes=note,
            ),
        )
