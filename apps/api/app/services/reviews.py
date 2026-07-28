import hashlib
import json
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.performance_data import (
    PerformanceDailyBarLike,
    PerformanceDatasetReferenceError,
    PerformanceInstrumentReference,
    freeze_performance_reference_data_evidence,
    load_performance_daily_bars_from_snapshot,
    performance_price_bars_hash,
    resolve_performance_dataset_reference,
    select_performance_price_bars,
)
from app.core.config import Settings, get_settings
from app.core.time import CHINA_TZ, now_china
from app.models import (
    AccountLedgerSnapshot,
    CashMovement,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    CorporateActionLotAllocation,
    DailyBarRecord,
    DailyReview,
    FxRateLedgerSnapshot,
    Instrument,
    InvestmentPolicy,
    MistakeReview,
    MonthlyReview,
    PerformanceDaily,
    Portfolio,
    PortfolioLedgerSnapshot,
    PositionLedgerSnapshot,
    PositionLotLedgerSnapshot,
    Trade,
    TradeLotAllocation,
    TradeReview,
)
from app.risk.budget import DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME
from app.services.auth import write_audit
from app.services.brinson_attribution import build_brinson_attribution
from app.services.factor_performance_attribution import (
    build_factor_performance_attribution,
)
from app.services.instrument_classifications import (
    get_instrument_classification_as_of,
)
from app.services.ledger_snapshots import (
    LedgerSnapshotError,
    capture_portfolio_ledger_snapshot,
    get_latest_portfolio_ledger_snapshot,
)
from app.services.portfolio import get_portfolio
from app.services.xirr import TimedCashFlow, solve_xirr


def list_daily_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DailyReview]:
    query = select(DailyReview).where(DailyReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(DailyReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(query.order_by(DailyReview.review_date.desc()).offset(offset).limit(limit))
    )


def list_trade_reviews(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TradeReview]:
    query = select(TradeReview).where(TradeReview.user_id == user_id)
    if trade_id is not None:
        query = query.where(TradeReview.trade_id == trade_id)
    return list(
        db.scalars(query.order_by(TradeReview.review_date.desc()).offset(offset).limit(limit))
    )


def list_performance_daily(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date | None = None,
    end: date | None = None,
    attribution_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[PerformanceDaily]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    query = select(PerformanceDaily).where(PerformanceDaily.portfolio_id == portfolio_id)
    if start is not None:
        query = query.where(PerformanceDaily.performance_date >= start)
    if end is not None:
        query = query.where(PerformanceDaily.performance_date <= end)
    if attribution_type is not None:
        query = query.where(PerformanceDaily.attribution_type == attribution_type)
    return list(
        db.scalars(
            query.order_by(PerformanceDaily.performance_date.desc()).offset(offset).limit(limit)
        )
    )


def list_mistake_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[MistakeReview]:
    query = select(MistakeReview).where(MistakeReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(MistakeReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            query.order_by(MistakeReview.occurred_on.desc(), MistakeReview.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_monthly_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[MonthlyReview]:
    query = select(MonthlyReview).where(MonthlyReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(MonthlyReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            query.order_by(MonthlyReview.year.desc(), MonthlyReview.month.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def create_or_update_daily_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    review_date: date,
    market_summary: str | None = None,
    discipline_score: int | None = None,
    mood_score: int | None = None,
    key_decisions: list[str] | None = None,
    action_items: list[str] | None = None,
) -> DailyReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    review = db.scalar(
        select(DailyReview).where(
            DailyReview.user_id == user_id,
            DailyReview.portfolio_id == portfolio_id,
            DailyReview.review_date == review_date,
        )
    )
    created = review is None
    if review is None:
        review = DailyReview(
            user_id=user_id,
            portfolio=portfolio,
            review_date=review_date,
            market_summary="",
            discipline_score=None,
            mood_score=None,
            key_decisions=[],
            action_items=[],
        )
        db.add(review)

    review.market_summary = market_summary if market_summary is not None else review.market_summary
    review.discipline_score = discipline_score
    review.mood_score = mood_score
    review.key_decisions = key_decisions if key_decisions is not None else review.key_decisions
    review.action_items = action_items if action_items is not None else review.action_items
    db.flush()
    write_audit(
        db,
        action="reviews.daily_create" if created else "reviews.daily_update",
        entity_type="daily_review",
        entity_id=review.id,
        user_id=user_id,
        message="每日复盘已创建。" if created else "每日复盘已更新。",
        details={
            "portfolio_id": portfolio_id,
            "review_date": review_date.isoformat(),
        },
    )
    db.flush()
    db.refresh(review)
    return review


def create_or_update_trade_review(
    db: Session,
    *,
    user_id: str,
    trade_id: str,
    review_date: date,
    thesis: str | None = None,
    execution_notes: str | None = None,
    outcome: str,
    lessons: list[str] | None = None,
) -> TradeReview:
    trade = db.scalar(select(Trade).where(Trade.id == trade_id, Trade.user_id == user_id))
    if trade is None:
        raise ValueError("未找到成交。")

    review = db.scalar(select(TradeReview).where(TradeReview.trade_id == trade_id))
    created = review is None
    if review is None:
        review = TradeReview(
            user_id=user_id,
            portfolio_id=trade.portfolio_id,
            trade=trade,
            review_date=review_date,
            thesis="",
            execution_notes="",
            outcome=outcome,
            lessons=[],
        )
        db.add(review)

    review.review_date = review_date
    review.thesis = thesis if thesis is not None else review.thesis
    review.execution_notes = (
        execution_notes if execution_notes is not None else review.execution_notes
    )
    review.outcome = outcome
    review.lessons = lessons if lessons is not None else review.lessons
    db.flush()
    write_audit(
        db,
        action="reviews.trade_create" if created else "reviews.trade_update",
        entity_type="trade_review",
        entity_id=review.id,
        user_id=user_id,
        message="交易复盘已创建。" if created else "交易复盘已更新。",
        details={
            "portfolio_id": trade.portfolio_id,
            "trade_id": trade_id,
            "review_date": review_date.isoformat(),
        },
    )
    db.flush()
    db.refresh(review)
    return review


def create_mistake_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    trade_review_id: str | None,
    mistake_type: str,
    severity: str,
    description: str,
    root_cause: str | None,
    prevention: str | None,
    occurred_on: date,
) -> MistakeReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    trade_review = None
    if trade_review_id is not None:
        trade_review = db.scalar(
            select(TradeReview).where(
                TradeReview.id == trade_review_id,
                TradeReview.user_id == user_id,
                TradeReview.portfolio_id == portfolio_id,
            )
        )
        if trade_review is None:
            raise ValueError("未找到交易复盘。")

    mistake = MistakeReview(
        user_id=user_id,
        portfolio=portfolio,
        trade_review=trade_review,
        mistake_type=mistake_type,
        severity=severity,
        description=description,
        root_cause=root_cause,
        prevention=prevention,
        occurred_on=occurred_on,
    )
    db.add(mistake)
    db.flush()
    write_audit(
        db,
        action="reviews.mistake_create",
        entity_type="mistake_review",
        entity_id=mistake.id,
        user_id=user_id,
        message="错误沉淀已创建。",
        details={
            "portfolio_id": portfolio_id,
            "trade_review_id": trade_review_id,
            "mistake_type": mistake_type,
            "occurred_on": occurred_on.isoformat(),
        },
    )
    db.flush()
    db.refresh(mistake)
    return mistake


RETURN_RATE_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")
PERFORMANCE_MODEL_VERSION = "close-to-close-lot-ledger-v8"
PERFORMANCE_ANALYTICS_MODEL_VERSION = "performance-review-v7"
MONEY_WEIGHTED_METHOD = "modified-dietz-date-midpoint-v1"
XIRR_MODEL_VERSION = "xirr-intraday-cash-flow-v1"
EXTERNAL_CASH_MOVEMENT_TYPES = {
    "deposit",
    "withdrawal",
    "historical_deposit",
    "historical_withdrawal",
}
ANNUAL_TRADING_DAYS = Decimal("252")
MIN_ANNUALIZED_OBSERVATIONS = 20


class PerformanceRebuildError(ValueError):
    """当前账本或行情不足以生成可对账的日度绩效。"""


@dataclass
class _DimensionAttributionAccumulator:
    net_pnl: Decimal = ZERO
    fee: Decimal = ZERO
    gross_pnl: Decimal = ZERO
    observation_dates: set[date] = field(default_factory=set)
    instrument_ids: set[str] = field(default_factory=set)


def build_performance_analytics(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date,
    end: date,
) -> dict[str, object]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    if start > end:
        raise ValueError("绩效区间开始日期不能晚于结束日期。")

    all_items = list(
        db.scalars(
            select(PerformanceDaily)
            .where(
                PerformanceDaily.portfolio_id == portfolio_id,
                PerformanceDaily.attribution_type == "total",
                PerformanceDaily.performance_date >= start,
                PerformanceDaily.performance_date <= end,
            )
            .order_by(PerformanceDaily.performance_date.asc())
        )
    )
    performance_items = [item for item in all_items if item.status == "ready"]
    excluded_count = len(all_items) - len(performance_items)
    findings: list[str] = []
    if excluded_count:
        findings.append(f"{excluded_count} 条未对账或历史绩效未纳入正式曲线。")
    if not performance_items:
        return _empty_performance_analytics(
            portfolio_id=portfolio_id,
            start=start,
            end=end,
            excluded_count=excluded_count,
            findings=findings or ["所选区间没有已对账的日度绩效。"],
        )

    continuity_breaks = sum(
        1
        for previous, current in zip(
            performance_items,
            performance_items[1:],
            strict=False,
        )
        if abs(previous.ending_equity - current.beginning_equity) > Decimal("0.01")
    )
    if continuity_breaks:
        findings.append(f"{continuity_breaks} 个相邻交易日的期末与下一期期初权益不连续。")

    market_attribution, market_missing_days, _ = _build_dimension_attribution(
        performance_items,
        dimension="market",
    )
    industry_attribution, industry_missing_days, unclassified_industry_rows = (
        _build_dimension_attribution(
            performance_items,
            dimension="industry",
        )
    )
    currency_attribution, currency_missing_days, _ = _build_dimension_attribution(
        performance_items,
        dimension="currency",
        source_key="by_currency",
    )
    if market_missing_days:
        findings.append(f"{market_missing_days} 个交易日缺少逐证券盈亏明细，市场归因不完整。")
    if industry_missing_days:
        findings.append(f"{industry_missing_days} 个交易日缺少逐证券盈亏明细，行业归因不完整。")
    if unclassified_industry_rows:
        findings.append(
            f"{unclassified_industry_rows} 个证券日缺少冻结行业分类，已归入“未分类”；"
            "可补齐持仓行业并重建对应日期绩效。"
        )
    if currency_missing_days:
        findings.append(
            f"{currency_missing_days} 个交易日缺少币种盈亏明细，币种归因不完整；"
            "可重建对应日期绩效以启用正式汇兑归因。"
        )
    factor_attribution = build_factor_performance_attribution(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        performance_items=performance_items,
    )
    if factor_attribution["status"] in {"partial", "insufficient"}:
        factor_findings = factor_attribution.get("findings")
        if isinstance(factor_findings, list):
            findings.extend(
                f"因子归因：{finding}" for finding in factor_findings if isinstance(finding, str)
            )

    policy = db.scalar(
        select(InvestmentPolicy)
        .where(
            InvestmentPolicy.user_id == user_id,
            InvestmentPolicy.portfolio_id == portfolio_id,
            InvestmentPolicy.effective_from <= end,
        )
        .order_by(
            InvestmentPolicy.effective_from.desc(),
            InvestmentPolicy.version.desc(),
        )
    )
    benchmark_closes = _load_benchmark_closes(
        db,
        instrument_id=(policy.benchmark_instrument_id if policy is not None else None),
        start=performance_items[0].performance_date,
        end=performance_items[-1].performance_date,
    )
    if policy is None or policy.benchmark_instrument_id is None:
        findings.append("当前投资政策未配置绩效基准，超额收益和相对风险暂不可用。")

    wealth = Decimal("1")
    peak_wealth = Decimal("1")
    peak_date: date | None = performance_items[0].performance_date
    maximum_drawdown = ZERO
    maximum_drawdown_peak_date: date | None = None
    maximum_drawdown_trough_date: date | None = None
    maximum_drawdown_peak_wealth = Decimal("1")
    current_drawdown = ZERO
    benchmark_wealth = Decimal("1")
    benchmark_daily_returns: dict[date, Decimal] = {}
    previous_benchmark_close: Decimal | None = None
    for benchmark_date in sorted(benchmark_closes):
        current_benchmark_close = benchmark_closes[benchmark_date]
        if previous_benchmark_close is not None:
            benchmark_daily_returns[benchmark_date] = (
                current_benchmark_close / previous_benchmark_close - Decimal("1")
            )
        previous_benchmark_close = current_benchmark_close
    benchmark_return_count = 0
    daily_returns: list[Decimal] = []
    active_returns: list[Decimal] = []
    points: list[dict[str, object]] = []
    wealth_series: list[tuple[date, Decimal]] = []
    monthly_values: dict[tuple[int, int], dict[str, Decimal | int]] = {}

    for item in performance_items:
        daily_return = item.return_rate
        daily_returns.append(daily_return)
        wealth *= Decimal("1") + daily_return
        wealth_series.append((item.performance_date, wealth))
        if wealth > peak_wealth:
            peak_wealth = wealth
            peak_date = item.performance_date
        drawdown = (wealth / peak_wealth) - Decimal("1") if peak_wealth > ZERO else ZERO
        drawdown_magnitude = -drawdown
        if drawdown_magnitude > maximum_drawdown:
            maximum_drawdown = drawdown_magnitude
            maximum_drawdown_peak_date = peak_date
            maximum_drawdown_trough_date = item.performance_date
            maximum_drawdown_peak_wealth = peak_wealth
        current_drawdown = drawdown_magnitude

        benchmark_close = benchmark_closes.get(item.performance_date)
        benchmark_daily_return = benchmark_daily_returns.get(item.performance_date)
        if benchmark_daily_return is not None:
            benchmark_wealth *= Decimal("1") + benchmark_daily_return
            benchmark_return_count += 1
            active_returns.append(daily_return - benchmark_daily_return)

        benchmark_cumulative_return = (
            benchmark_wealth - Decimal("1") if benchmark_return_count > 0 else None
        )
        cumulative_return = wealth - Decimal("1")
        excess_cumulative_return = (
            wealth / benchmark_wealth - Decimal("1")
            if benchmark_cumulative_return is not None and benchmark_wealth > ZERO
            else None
        )
        net_pnl = item.ending_equity - item.beginning_equity - item.cash_flow
        month_key = (item.performance_date.year, item.performance_date.month)
        month_value = monthly_values.setdefault(
            month_key,
            {
                "wealth": Decimal("1"),
                "observation_count": 0,
                "net_pnl": ZERO,
                "cash_flow": ZERO,
            },
        )
        month_value["wealth"] = Decimal(str(month_value["wealth"])) * (Decimal("1") + daily_return)
        month_value["observation_count"] = int(month_value["observation_count"]) + 1
        month_value["net_pnl"] = Decimal(str(month_value["net_pnl"])) + net_pnl
        month_value["cash_flow"] = Decimal(str(month_value["cash_flow"])) + item.cash_flow
        points.append(
            {
                "performance_date": item.performance_date,
                "ending_equity": item.ending_equity,
                "cash_flow": item.cash_flow,
                "net_pnl": net_pnl,
                "daily_return": _quantize_rate(daily_return),
                "cumulative_return": _quantize_rate(cumulative_return),
                "drawdown": _quantize_rate(drawdown),
                "benchmark_close": benchmark_close,
                "benchmark_daily_return": (
                    _quantize_rate(benchmark_daily_return)
                    if benchmark_daily_return is not None
                    else None
                ),
                "benchmark_cumulative_return": (
                    _quantize_rate(benchmark_cumulative_return)
                    if benchmark_cumulative_return is not None
                    else None
                ),
                "excess_cumulative_return": (
                    _quantize_rate(excess_cumulative_return)
                    if excess_cumulative_return is not None
                    else None
                ),
            }
        )

    if policy is not None and policy.benchmark_instrument_id is not None:
        missing_benchmark_count = len(performance_items) - sum(
            1 for item in performance_items if item.performance_date in benchmark_closes
        )
        if missing_benchmark_count:
            findings.append(
                f"基准在 {missing_benchmark_count} 个组合绩效日缺少正式收盘价；"
                "相对指标仅使用重叠样本。"
            )
        if benchmark_return_count == 0:
            findings.append("基准至少需要两个有效收盘价才能计算区间收益。")

    twr_return = wealth - Decimal("1")
    benchmark_return = benchmark_wealth - Decimal("1") if benchmark_return_count > 0 else None
    excess_return = (
        wealth / benchmark_wealth - Decimal("1")
        if benchmark_return is not None and benchmark_wealth > ZERO
        else None
    )
    drawdown_recovery_date = _drawdown_recovery_date(
        wealth_series,
        trough_date=maximum_drawdown_trough_date,
        peak_wealth=maximum_drawdown_peak_wealth,
    )
    drawdown_recovery_days = (
        (drawdown_recovery_date - maximum_drawdown_peak_date).days
        if drawdown_recovery_date is not None and maximum_drawdown_peak_date is not None
        else None
    )
    latest_peak_date = peak_date or performance_items[0].performance_date
    current_drawdown_duration_days = (
        (performance_items[-1].performance_date - latest_peak_date).days
        if current_drawdown > ZERO
        else 0
    )
    positive_returns = [item for item in daily_returns if item > ZERO]
    positive_return_total = sum(positive_returns, ZERO)
    xirr = _build_xirr_analysis(
        db,
        portfolio=portfolio,
        performance_items=performance_items,
    )
    monthly_returns = [
        {
            "year": year,
            "month": month,
            "observation_count": int(value["observation_count"]),
            "return_rate": _quantize_rate(Decimal(str(value["wealth"])) - Decimal("1")),
            "net_pnl": Decimal(str(value["net_pnl"])),
            "cash_flow": Decimal(str(value["cash_flow"])),
        }
        for (year, month), value in sorted(monthly_values.items())
    ]
    brinson_attribution = build_brinson_attribution(
        db,
        performance_items=performance_items,
        benchmark_symbol=(policy.benchmark_symbol if policy is not None else None),
        benchmark_daily_returns=benchmark_daily_returns,
    )
    return {
        "portfolio_id": portfolio_id,
        "start": start,
        "end": end,
        "status": "ready" if not findings else "partial",
        "findings": findings,
        "model_version": PERFORMANCE_ANALYTICS_MODEL_VERSION,
        "observation_count": len(performance_items),
        "excluded_observation_count": excluded_count,
        "twr_return": _quantize_rate(twr_return),
        "annualized_return": _annualized_return(twr_return, len(daily_returns)),
        "annualized_volatility": _annualized_volatility(daily_returns),
        "maximum_drawdown": _quantize_rate(maximum_drawdown),
        "current_drawdown": _quantize_rate(current_drawdown),
        "drawdown_peak_date": maximum_drawdown_peak_date,
        "drawdown_trough_date": maximum_drawdown_trough_date,
        "drawdown_recovery_date": drawdown_recovery_date,
        "drawdown_recovery_days": drawdown_recovery_days,
        "current_drawdown_duration_days": current_drawdown_duration_days,
        "money_weighted_return": _modified_dietz_return(performance_items),
        "money_weighted_method": MONEY_WEIGHTED_METHOD,
        "net_external_cash_flow": sum(
            (item.cash_flow for item in performance_items),
            ZERO,
        ),
        "xirr": xirr,
        "best_day_return": (_quantize_rate(max(daily_returns)) if daily_returns else None),
        "worst_day_return": (_quantize_rate(min(daily_returns)) if daily_returns else None),
        "positive_day_ratio": (
            _quantize_rate(Decimal(len(positive_returns)) / Decimal(len(daily_returns)))
            if daily_returns
            else None
        ),
        "top_5_positive_return_concentration": (
            _quantize_rate(
                sum(sorted(positive_returns, reverse=True)[:5], ZERO) / positive_return_total
            )
            if positive_return_total > ZERO
            else None
        ),
        "benchmark_policy_id": policy.id if policy is not None else None,
        "benchmark_policy_version": policy.version if policy is not None else None,
        "benchmark_instrument_id": (policy.benchmark_instrument_id if policy is not None else None),
        "benchmark_market": policy.benchmark_market if policy is not None else None,
        "benchmark_symbol": policy.benchmark_symbol if policy is not None else None,
        "benchmark_return": (
            _quantize_rate(benchmark_return) if benchmark_return is not None else None
        ),
        "excess_return": (_quantize_rate(excess_return) if excess_return is not None else None),
        "tracking_error": _annualized_volatility(active_returns),
        "information_ratio": _information_ratio(active_returns),
        "benchmark_observation_count": benchmark_return_count,
        "monthly_returns": monthly_returns,
        "market_attribution": market_attribution,
        "industry_attribution": industry_attribution,
        "currency_attribution": currency_attribution,
        "brinson_attribution": brinson_attribution,
        "factor_attribution": factor_attribution,
        "points": points,
    }


def _empty_performance_analytics(
    *,
    portfolio_id: str,
    start: date,
    end: date,
    excluded_count: int,
    findings: list[str],
) -> dict[str, object]:
    return {
        "portfolio_id": portfolio_id,
        "start": start,
        "end": end,
        "status": "empty",
        "findings": findings,
        "model_version": PERFORMANCE_ANALYTICS_MODEL_VERSION,
        "observation_count": 0,
        "excluded_observation_count": excluded_count,
        "twr_return": ZERO,
        "annualized_return": None,
        "annualized_volatility": None,
        "maximum_drawdown": ZERO,
        "current_drawdown": ZERO,
        "drawdown_peak_date": None,
        "drawdown_trough_date": None,
        "drawdown_recovery_date": None,
        "drawdown_recovery_days": None,
        "current_drawdown_duration_days": 0,
        "money_weighted_return": None,
        "money_weighted_method": MONEY_WEIGHTED_METHOD,
        "net_external_cash_flow": ZERO,
        "xirr": {
            "status": "empty",
            "findings": ["所选区间没有已对账绩效，不能计算 XIRR。"],
            "model_version": XIRR_MODEL_VERSION,
            "annualized_return": None,
            "root_count": 0,
            "start_at": None,
            "end_at": None,
            "period_days": ZERO,
            "external_cash_flow_count": 0,
            "precise_time_count": 0,
            "assumed_time_count": 0,
            "closing_fx_estimate_count": 0,
            "timing_coverage_ratio": None,
            "cash_flows": [],
        },
        "best_day_return": None,
        "worst_day_return": None,
        "positive_day_ratio": None,
        "top_5_positive_return_concentration": None,
        "benchmark_policy_id": None,
        "benchmark_policy_version": None,
        "benchmark_instrument_id": None,
        "benchmark_market": None,
        "benchmark_symbol": None,
        "benchmark_return": None,
        "excess_return": None,
        "tracking_error": None,
        "information_ratio": None,
        "benchmark_observation_count": 0,
        "monthly_returns": [],
        "market_attribution": [],
        "industry_attribution": [],
        "currency_attribution": [],
        "brinson_attribution": {
            "status": "empty",
            "findings": ["所选区间没有已对账绩效。"],
            "model_version": "brinson-fachler-carino-linked-v1",
            "methodology": (
                "Brinson-Fachler 日度行业配置、选择和交互效应，"
                "以 Carino 主动收益链接严格对账区间主动收益。"
            ),
            "classification_scheme": DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
            "benchmark_symbol": None,
            "observation_count": 0,
            "covered_observation_count": 0,
            "coverage_ratio": ZERO,
            "portfolio_return": None,
            "benchmark_return": None,
            "active_return": None,
            "allocation_effect": None,
            "selection_effect": None,
            "interaction_effect": None,
            "residual_effect": None,
            "reconciliation_difference": None,
            "industry_contributions": [],
            "daily_points": [],
            "data_lineage": {},
        },
        "factor_attribution": {
            "status": "empty",
            "findings": ["所选区间没有可用于因子归因的已对账日度绩效。"],
            "model_version": "carino-linked-factor-attribution-v2",
            "attribution_mode": "retrospective_frozen_release",
            "methodology": ("使用每日期初实际证券市值权重和发布版因子收益执行 Carino 几何链接。"),
            "observation_count": 0,
            "configured_observation_count": 0,
            "covered_observation_count": 0,
            "uncovered_observation_count": 0,
            "coverage_ratio": ZERO,
            "average_instrument_coverage_ratio": None,
            "model_releases": [],
            "factor_contributions": [],
            "industry_contributions": [],
            "categorical_control_contributions": [],
            "intercept_contribution": None,
            "residual_contribution": None,
            "total_linked_return": None,
            "reconciliation_difference": None,
            "daily_points": [],
        },
        "points": [],
    }


def _build_dimension_attribution(
    performance_items: list[PerformanceDaily],
    *,
    dimension: str,
    source_key: str = "by_instrument",
) -> tuple[list[dict[str, object]], int, int]:
    accumulators: dict[str, _DimensionAttributionAccumulator] = {}
    missing_days = 0
    unclassified_rows = 0
    for item in performance_items:
        rows = item.attribution.get(source_key)
        if not isinstance(rows, list):
            missing_days += 1
            continue
        has_valid_row = False
        for row in rows:
            if not isinstance(row, dict):
                continue
            net_pnl = _decimal_from_attribution(row.get("net_pnl"))
            if net_pnl is None:
                continue
            fee = _decimal_from_attribution(row.get("fee")) or ZERO
            raw_key = row.get(dimension)
            key = str(raw_key).strip() if raw_key is not None else ""
            if not key:
                key = "未分类"
                if dimension == "industry":
                    unclassified_rows += 1
            accumulator = accumulators.setdefault(
                key,
                _DimensionAttributionAccumulator(),
            )
            accumulator.net_pnl += net_pnl
            accumulator.fee += fee
            accumulator.gross_pnl += abs(net_pnl)
            accumulator.observation_dates.add(item.performance_date)
            raw_instrument_ids = row.get("instrument_ids")
            if isinstance(raw_instrument_ids, list):
                accumulator.instrument_ids.update(
                    str(instrument_id) for instrument_id in raw_instrument_ids if instrument_id
                )
            else:
                accumulator.instrument_ids.add(
                    str(row.get("instrument_id") or row.get("symbol") or "unknown")
                )
            has_valid_row = True
        if not has_valid_row:
            missing_days += 1

    total_gross_pnl = sum(
        (item.gross_pnl for item in accumulators.values()),
        ZERO,
    )
    output_rows: list[dict[str, object]] = [
        {
            "key": key,
            "net_pnl": accumulator.net_pnl,
            "fee": accumulator.fee,
            "gross_pnl": accumulator.gross_pnl,
            "gross_pnl_share": (
                _quantize_rate(accumulator.gross_pnl / total_gross_pnl)
                if total_gross_pnl > ZERO
                else None
            ),
            "observation_count": len(accumulator.observation_dates),
            "instrument_count": len(accumulator.instrument_ids),
        }
        for key, accumulator in accumulators.items()
    ]
    output_rows.sort(
        key=lambda row: (
            -Decimal(str(row["gross_pnl"])),
            str(row["key"]),
        )
    )
    return output_rows, missing_days, unclassified_rows


def _decimal_from_attribution(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None


def _build_xirr_analysis(
    db: Session,
    *,
    portfolio: Portfolio,
    performance_items: list[PerformanceDaily],
) -> dict[str, object]:
    if not performance_items:
        raise ValueError("XIRR 至少需要一条已对账绩效。")

    start_at = datetime.combine(
        performance_items[0].performance_date,
        time.min,
        tzinfo=CHINA_TZ,
    )
    end_at = datetime.combine(
        performance_items[-1].performance_date,
        time.max,
        tzinfo=CHINA_TZ,
    )
    period_days = Decimal(str((end_at - start_at).total_seconds() / (24 * 60 * 60))).quantize(
        Decimal("0.000001")
    )
    findings: list[str] = []
    if period_days < Decimal("90"):
        findings.append("区间不足 90 天，年化 XIRR 对少量盈亏和现金流时点会非常敏感。")

    performance_dates = {item.performance_date for item in performance_items}
    snapshot_ids_by_date: dict[date, str] = {}
    for item in performance_items:
        ledger_snapshot_id = item.data_lineage.get("ledger_snapshot_id")
        if isinstance(ledger_snapshot_id, str) and ledger_snapshot_id:
            snapshot_ids_by_date[item.performance_date] = ledger_snapshot_id

    account_fx_by_date: dict[
        tuple[date, str],
        tuple[Decimal, str | None],
    ] = {}
    if snapshot_ids_by_date:
        date_by_snapshot_id = {
            snapshot_id: snapshot_date
            for snapshot_date, snapshot_id in snapshot_ids_by_date.items()
        }
        account_snapshots = list(
            db.scalars(
                select(AccountLedgerSnapshot)
                .where(AccountLedgerSnapshot.ledger_snapshot_id.in_(date_by_snapshot_id))
                .order_by(
                    AccountLedgerSnapshot.ledger_snapshot_id,
                    AccountLedgerSnapshot.source_account_id,
                )
            )
        )
        for account_snapshot in account_snapshots:
            snapshot_date = date_by_snapshot_id[account_snapshot.ledger_snapshot_id]
            account_fx_by_date[(snapshot_date, account_snapshot.source_account_id)] = (
                account_snapshot.fx_rate,
                account_snapshot.fx_rate_record_id,
            )

    account_ids = sorted(account.id for account in portfolio.accounts)
    non_trade_movements = (
        list(
            db.scalars(
                select(CashMovement)
                .where(
                    CashMovement.account_id.in_(account_ids),
                    CashMovement.movement_date >= performance_items[0].performance_date,
                    CashMovement.movement_date <= performance_items[-1].performance_date,
                    CashMovement.movement_type != "trade",
                )
                .order_by(
                    CashMovement.movement_date,
                    CashMovement.occurred_at,
                    CashMovement.id,
                )
            )
        )
        if account_ids
        else []
    )
    movements = [
        movement
        for movement in non_trade_movements
        if movement.movement_type in EXTERNAL_CASH_MOVEMENT_TYPES
    ]

    cash_flow_evidence: list[dict[str, object]] = [
        {
            "event_type": "opening_valuation",
            "occurred_at": start_at,
            "amount_base": -performance_items[0].beginning_equity,
            "movement_id": None,
            "movement_type": None,
            "currency": portfolio.base_currency,
            "original_amount": None,
            "timing_source": "valuation_boundary",
            "fx_rate": Decimal("1"),
            "fx_rate_record_id": None,
        }
    ]
    timed_cash_flows = [
        TimedCashFlow(
            occurred_at=start_at,
            amount=-performance_items[0].beginning_equity,
        )
    ]
    precise_time_count = 0
    assumed_time_count = 0
    closing_fx_estimate_count = 0
    incomplete = False
    fx_by_movement_id: dict[str, tuple[Decimal, str | None]] = {}
    source_cash_flow_total = ZERO
    for movement in non_trade_movements:
        if movement.movement_date not in performance_dates:
            findings.append(
                f"现金流水 {movement.id} 所在日期没有纳入已对账绩效，XIRR 不能安全计算。"
            )
            incomplete = True
            continue
        movement_fx_evidence: tuple[Decimal, str | None] | None = (
            (Decimal("1"), None)
            if movement.currency == portfolio.base_currency
            else account_fx_by_date.get((movement.movement_date, movement.account_id))
        )
        if movement_fx_evidence is None:
            findings.append(f"现金流水 {movement.id} 缺少当日冻结本位币汇率，XIRR 已停止计算。")
            incomplete = True
            continue
        fx_by_movement_id[movement.id] = movement_fx_evidence
        source_cash_flow_total += movement.amount * movement_fx_evidence[0]

    recorded_cash_flow_total = sum(
        (item.cash_flow for item in performance_items),
        ZERO,
    )
    if abs(source_cash_flow_total - recorded_cash_flow_total) > Decimal("0.01"):
        findings.append(
            "区间日度绩效现金流与底层非成交现金流水不一致，不能用不完整事件序列计算 XIRR。"
        )
        incomplete = True

    for movement in movements:
        xirr_fx_evidence = fx_by_movement_id.get(movement.id)
        if xirr_fx_evidence is None:
            continue
        if movement.occurred_at is None:
            occurred_at = datetime.combine(
                movement.movement_date,
                time(hour=12),
                tzinfo=CHINA_TZ,
            )
            timing_source = "date_midpoint_assumption"
            assumed_time_count += 1
        else:
            occurred_at = movement.occurred_at
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=CHINA_TZ)
            else:
                occurred_at = occurred_at.astimezone(CHINA_TZ)
            timing_source = "occurred_at"
            precise_time_count += 1
        if occurred_at.date() != movement.movement_date:
            findings.append(f"现金流水 {movement.id} 的发生时间与账本日期不一致，XIRR 已停止计算。")
            incomplete = True
            continue

        fx_rate, fx_rate_record_id = xirr_fx_evidence
        if movement.currency != portfolio.base_currency:
            closing_fx_estimate_count += 1

        amount_base = -(movement.amount * fx_rate).quantize(Decimal("0.0001"))
        timed_cash_flows.append(
            TimedCashFlow(
                occurred_at=occurred_at,
                amount=amount_base,
            )
        )
        cash_flow_evidence.append(
            {
                "event_type": "external_cash_flow",
                "occurred_at": occurred_at,
                "amount_base": amount_base,
                "movement_id": movement.id,
                "movement_type": movement.movement_type,
                "currency": movement.currency,
                "original_amount": movement.amount,
                "timing_source": timing_source,
                "fx_rate": fx_rate,
                "fx_rate_record_id": fx_rate_record_id,
            }
        )

    timed_cash_flows.append(
        TimedCashFlow(
            occurred_at=end_at,
            amount=performance_items[-1].ending_equity,
        )
    )
    cash_flow_evidence.append(
        {
            "event_type": "closing_valuation",
            "occurred_at": end_at,
            "amount_base": performance_items[-1].ending_equity,
            "movement_id": None,
            "movement_type": None,
            "currency": portfolio.base_currency,
            "original_amount": None,
            "timing_source": "valuation_boundary",
            "fx_rate": Decimal("1"),
            "fx_rate_record_id": None,
        }
    )
    cash_flow_evidence.sort(
        key=lambda item: (
            str(item["occurred_at"]),
            str(item["event_type"]),
            str(item["movement_id"]),
        )
    )

    solution = solve_xirr(timed_cash_flows) if not incomplete else None
    if incomplete:
        status = "insufficient"
        annualized_return = None
        root_count = 0
    elif solution is None:
        status = "insufficient"
        annualized_return = None
        root_count = 0
    elif solution.root_count > 1:
        status = "multiple_solutions"
        annualized_return = None
        root_count = solution.root_count
        findings.append(f"现金流符号变化产生 {solution.root_count} 个数学解，系统不选择任一 XIRR。")
    elif solution.rate is None:
        status = "no_solution"
        annualized_return = None
        root_count = solution.root_count
        findings.append("现金流没有可用的唯一 XIRR 解。")
    else:
        annualized_return = solution.rate
        root_count = solution.root_count
        if assumed_time_count or closing_fx_estimate_count:
            status = "estimated"
            if assumed_time_count:
                findings.append(
                    f"{assumed_time_count} 笔旧现金流水缺少真实时间，按账本日期中午估计。"
                )
            if closing_fx_estimate_count:
                findings.append(
                    f"{closing_fx_estimate_count} 笔外币现金流使用当日冻结收盘 FX，"
                    "未冒充盘中成交汇率。"
                )
        else:
            status = "ready"

    event_count = len(movements)
    timing_coverage_ratio = (
        _quantize_rate(Decimal(precise_time_count) / Decimal(event_count)) if event_count else None
    )
    return {
        "status": status,
        "findings": findings,
        "model_version": XIRR_MODEL_VERSION,
        "annualized_return": annualized_return,
        "root_count": root_count,
        "start_at": start_at,
        "end_at": end_at,
        "period_days": period_days,
        "external_cash_flow_count": event_count,
        "precise_time_count": precise_time_count,
        "assumed_time_count": assumed_time_count,
        "closing_fx_estimate_count": closing_fx_estimate_count,
        "timing_coverage_ratio": timing_coverage_ratio,
        "cash_flows": cash_flow_evidence,
    }


def _modified_dietz_return(
    performance_items: list[PerformanceDaily],
) -> Decimal | None:
    if not performance_items:
        return None
    beginning_equity = performance_items[0].beginning_equity
    ending_equity = performance_items[-1].ending_equity
    start_date = performance_items[0].performance_date
    end_date = performance_items[-1].performance_date
    period_days = Decimal((end_date - start_date).days + 1)
    total_cash_flow = sum((item.cash_flow for item in performance_items), ZERO)
    weighted_cash_flow = ZERO
    for item in performance_items:
        elapsed_days = Decimal((item.performance_date - start_date).days) + Decimal("0.5")
        weight = (period_days - elapsed_days) / period_days
        weighted_cash_flow += weight * item.cash_flow
    denominator = beginning_equity + weighted_cash_flow
    if denominator <= ZERO:
        return None
    numerator = ending_equity - beginning_equity - total_cash_flow
    return _quantize_rate(numerator / denominator)


def _drawdown_recovery_date(
    wealth_series: list[tuple[date, Decimal]],
    *,
    trough_date: date | None,
    peak_wealth: Decimal,
) -> date | None:
    if trough_date is None:
        return None
    for point_date, wealth in wealth_series:
        if point_date > trough_date and wealth >= peak_wealth:
            return point_date
    return None


def _load_benchmark_closes(
    db: Session,
    *,
    instrument_id: str | None,
    start: date,
    end: date,
) -> dict[date, Decimal]:
    if instrument_id is None:
        return {}
    previous = db.scalar(
        select(DailyBarRecord)
        .where(
            DailyBarRecord.instrument_id == instrument_id,
            DailyBarRecord.trade_date < start,
        )
        .order_by(
            DailyBarRecord.trade_date.desc(),
            DailyBarRecord.created_at.desc(),
        )
        .limit(1)
    )
    rows = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.instrument_id == instrument_id,
                DailyBarRecord.trade_date >= start,
                DailyBarRecord.trade_date <= end,
            )
            .order_by(
                DailyBarRecord.trade_date.asc(),
                DailyBarRecord.created_at.asc(),
            )
        )
    )
    closes: dict[date, Decimal] = {}
    if previous is not None:
        closes[previous.trade_date] = previous.close
    for row in rows:
        closes[row.trade_date] = row.close
    return closes


def _quantize_rate(value: Decimal) -> Decimal:
    return value.quantize(RETURN_RATE_QUANT)


def _annualized_return(total_return: Decimal, observation_count: int) -> Decimal | None:
    if observation_count < MIN_ANNUALIZED_OBSERVATIONS or total_return <= Decimal("-1"):
        return None
    try:
        annualized = (1.0 + float(total_return)) ** (252.0 / observation_count) - 1.0
    except (OverflowError, ValueError):
        return None
    return _quantize_rate(Decimal(str(annualized)))


def _annualized_volatility(returns: list[Decimal]) -> Decimal | None:
    if len(returns) < MIN_ANNUALIZED_OBSERVATIONS:
        return None
    mean = sum(returns, ZERO) / Decimal(len(returns))
    variance = sum(((item - mean) ** 2 for item in returns), ZERO) / Decimal(len(returns) - 1)
    return _quantize_rate(variance.sqrt() * ANNUAL_TRADING_DAYS.sqrt())


def _information_ratio(active_returns: list[Decimal]) -> Decimal | None:
    if len(active_returns) < MIN_ANNUALIZED_OBSERVATIONS:
        return None
    tracking_error = _annualized_volatility(active_returns)
    if tracking_error is None or tracking_error == ZERO:
        return None
    annualized_active_return = (
        sum(active_returns, ZERO) / Decimal(len(active_returns)) * ANNUAL_TRADING_DAYS
    )
    return _quantize_rate(annualized_active_return / tracking_error)


def record_daily_performance(
    db: Session,
    *,
    portfolio_id: str,
    performance_date: date,
    attribution_type: str,
    beginning_equity: Decimal,
    ending_equity: Decimal,
    cash_flow: Decimal,
    realized_pnl: Decimal,
    unrealized_pnl: Decimal,
    fee: Decimal,
    attribution: dict[str, object],
) -> PerformanceDaily:
    portfolio = db.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    performance = db.scalar(
        select(PerformanceDaily).where(
            PerformanceDaily.portfolio_id == portfolio_id,
            PerformanceDaily.performance_date == performance_date,
            PerformanceDaily.attribution_type == attribution_type,
        )
    )
    if performance is None:
        performance = PerformanceDaily(
            portfolio_id=portfolio_id,
            performance_date=performance_date,
            attribution_type=attribution_type,
            beginning_equity=beginning_equity,
            ending_equity=ending_equity,
            cash_flow=cash_flow,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            fee=fee,
            return_rate=ZERO,
            attribution={},
        )
        db.add(performance)

    performance.beginning_equity = beginning_equity
    performance.ending_equity = ending_equity
    performance.cash_flow = cash_flow
    performance.realized_pnl = realized_pnl
    performance.unrealized_pnl = unrealized_pnl
    performance.fee = fee
    performance.return_rate = calculate_return_rate(
        beginning_equity=beginning_equity,
        ending_equity=ending_equity,
        cash_flow=cash_flow,
    )
    performance.attribution = attribution
    db.flush()
    db.refresh(performance)
    return performance


def rebuild_daily_performance(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    performance_date: date,
    dataset_snapshot_id: str | None = None,
    settings: Settings | None = None,
) -> PerformanceDaily:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise PerformanceRebuildError("未找到组合。")
    ledger_snapshot: PortfolioLedgerSnapshot | None
    try:
        if performance_date == now_china().date():
            ledger_snapshot = capture_portfolio_ledger_snapshot(
                db,
                user_id=user_id,
                portfolio_id=portfolio.id,
                snapshot_date=performance_date,
            )
        else:
            ledger_snapshot = get_latest_portfolio_ledger_snapshot(
                db,
                user_id=user_id,
                portfolio_id=portfolio.id,
                snapshot_date=performance_date,
            )
    except LedgerSnapshotError as exc:
        raise PerformanceRebuildError(str(exc)) from exc
    if ledger_snapshot is None:
        raise PerformanceRebuildError("该日期没有可用的每日账本快照，不能安全重建历史绩效。")
    accounts = list(
        db.scalars(
            select(AccountLedgerSnapshot)
            .where(AccountLedgerSnapshot.ledger_snapshot_id == ledger_snapshot.id)
            .order_by(AccountLedgerSnapshot.source_account_id)
        )
    )
    accounts_by_id = {account.source_account_id: account for account in accounts}
    account_ids = [account.source_account_id for account in accounts]
    positions = list(
        db.scalars(
            select(PositionLedgerSnapshot)
            .where(PositionLedgerSnapshot.ledger_snapshot_id == ledger_snapshot.id)
            .order_by(
                PositionLedgerSnapshot.instrument_id,
                PositionLedgerSnapshot.source_position_id,
            )
        )
    )
    fx_rate_snapshots = list(
        db.scalars(
            select(FxRateLedgerSnapshot)
            .where(FxRateLedgerSnapshot.ledger_snapshot_id == ledger_snapshot.id)
            .order_by(FxRateLedgerSnapshot.currency)
        )
    )
    position_lots = list(
        db.scalars(
            select(PositionLotLedgerSnapshot)
            .where(PositionLotLedgerSnapshot.ledger_snapshot_id == ledger_snapshot.id)
            .order_by(
                PositionLotLedgerSnapshot.opened_at,
                PositionLotLedgerSnapshot.source_position_lot_id,
            )
        )
    )
    day_start = datetime.combine(performance_date, time.min, tzinfo=CHINA_TZ)
    day_end = datetime.combine(performance_date, time.max, tzinfo=CHINA_TZ)
    trades = list(
        db.scalars(
            select(Trade)
            .where(
                Trade.portfolio_id == portfolio.id,
                Trade.traded_at >= day_start,
                Trade.traded_at <= day_end,
            )
            .order_by(Trade.traded_at, Trade.id)
        )
    )
    if any(trade.instrument_id is None for trade in trades):
        raise PerformanceRebuildError("当日成交缺少永久证券标识，不能生成正式绩效。")
    movements = list(
        db.scalars(
            select(CashMovement)
            .where(
                CashMovement.account_id.in_(account_ids),
                CashMovement.movement_date == performance_date,
            )
            .order_by(CashMovement.id)
        )
    )
    movements_by_account: dict[str, list[CashMovement]] = defaultdict(list)
    trades_by_account: dict[str, list[Trade]] = defaultdict(list)
    for movement in movements:
        movements_by_account[movement.account_id].append(movement)
    for trade in trades:
        trades_by_account[trade.account_id].append(trade)
    corporate_action_events = list(
        db.scalars(
            select(CorporateActionLedgerEvent)
            .options(selectinload(CorporateActionLedgerEvent.entitlement))
            .join(CorporateActionEntitlement)
            .where(
                CorporateActionEntitlement.portfolio_id == portfolio.id,
                CorporateActionLedgerEvent.effective_date == performance_date,
                CorporateActionLedgerEvent.event_type.in_(
                    [
                        "cash_payment",
                        "share_delivery",
                        "terminal_cash_settlement",
                        "broker_cash_settlement",
                        "broker_share_settlement",
                    ]
                ),
                CorporateActionLedgerEvent.applied_at.is_not(None),
            )
            .order_by(CorporateActionLedgerEvent.id)
        )
    )
    corporate_cash_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    corporate_share_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    terminal_cash_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    terminal_share_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    corporate_currency_by_instrument: dict[str, set[str]] = defaultdict(set)
    corporate_account_by_instrument: dict[str, str] = {}
    for event in corporate_action_events:
        entitlement = event.entitlement
        corporate_account_by_instrument.setdefault(
            entitlement.instrument_id,
            entitlement.account_id,
        )
        corporate_currency_by_instrument[entitlement.instrument_id].add(entitlement.currency)
        if event.cash_delta != ZERO:
            corporate_cash_by_instrument[entitlement.instrument_id] += event.cash_delta
        if event.quantity_delta != ZERO:
            corporate_share_by_instrument[entitlement.instrument_id] += event.quantity_delta
        if entitlement.action_type == "terminal_cash_settlement":
            terminal_cash_by_instrument[entitlement.instrument_id] += event.cash_delta
            terminal_share_by_instrument[entitlement.instrument_id] += event.quantity_delta
    corporate_lot_allocations = list(
        db.scalars(
            select(CorporateActionLotAllocation)
            .join(CorporateActionLedgerEvent)
            .join(CorporateActionEntitlement)
            .where(
                CorporateActionEntitlement.portfolio_id == portfolio.id,
                CorporateActionLedgerEvent.effective_date == performance_date,
                CorporateActionLedgerEvent.event_type.in_(
                    ["share_delivery", "terminal_cash_settlement"]
                ),
                CorporateActionLedgerEvent.applied_at.is_not(None),
            )
            .order_by(CorporateActionLotAllocation.id)
        )
    )
    corporate_quantity_by_lot: dict[str, Decimal] = defaultdict(lambda: ZERO)
    corporate_proceeds_by_lot: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for corporate_allocation in corporate_lot_allocations:
        corporate_quantity_by_lot[corporate_allocation.position_lot_id] += (
            corporate_allocation.quantity_delta
        )
        corporate_proceeds_by_lot[corporate_allocation.position_lot_id] += (
            corporate_allocation.cash_proceeds
        )

    trade_cash = ZERO
    trade_net_cash = ZERO
    external_cash_flow = ZERO
    ending_cash = ZERO
    beginning_cash = ZERO
    cash_fx_pnl_by_currency: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for account in accounts:
        account_movements = movements_by_account.get(account.source_account_id, [])
        account_trades = trades_by_account.get(account.source_account_id, [])
        if any(movement.currency != account.currency for movement in account_movements):
            raise PerformanceRebuildError("现金流水币种与冻结账户币种不一致。")
        if any(trade.currency != account.currency for trade in account_trades):
            raise PerformanceRebuildError("成交币种与冻结账户币种不一致。")
        local_trade_cash = sum(
            (
                movement.amount
                for movement in account_movements
                if movement.movement_type == "trade"
            ),
            ZERO,
        )
        local_trade_net_cash = sum(
            (trade.net_cash_effect for trade in account_trades),
            ZERO,
        )
        if local_trade_cash != local_trade_net_cash:
            raise PerformanceRebuildError(
                f"{account.name} 的成交净现金与现金流水不一致，请先完成对账。"
            )
        local_non_trade_cash = sum(
            (
                movement.amount
                for movement in account_movements
                if movement.movement_type != "trade"
            ),
            ZERO,
        )
        local_external_cash_flow = sum(
            (
                movement.amount
                for movement in account_movements
                if movement.movement_type in EXTERNAL_CASH_MOVEMENT_TYPES
            ),
            ZERO,
        )
        local_beginning_cash = account.cash_balance - local_trade_cash - local_non_trade_cash
        if local_beginning_cash < ZERO:
            raise PerformanceRebuildError("账本反推得到负的期初现金。")
        account_trade_cash_base = local_trade_cash * account.fx_rate
        account_non_trade_cash_base = local_non_trade_cash * account.fx_rate
        account_external_cash_flow_base = local_external_cash_flow * account.fx_rate
        account_beginning_cash_base = local_beginning_cash * account.previous_fx_rate
        account_ending_cash_base = account.cash_balance * account.fx_rate
        account_cash_fx_pnl = (
            account_ending_cash_base
            - account_beginning_cash_base
            - account_trade_cash_base
            - account_non_trade_cash_base
        )
        trade_cash += account_trade_cash_base
        trade_net_cash += local_trade_net_cash * account.fx_rate
        external_cash_flow += account_external_cash_flow_base
        beginning_cash += account_beginning_cash_base
        ending_cash += account_ending_cash_base
        cash_fx_pnl_by_currency[account.currency] += account_cash_fx_pnl

    ending_quantities: dict[str, Decimal] = defaultdict(lambda: ZERO)
    position_rows: dict[str, list[PositionLedgerSnapshot]] = defaultdict(list)
    for position in positions:
        ending_quantities[position.instrument_id] += position.quantity
        position_rows[position.instrument_id].append(position)
    trades_by_instrument: dict[str, list[Trade]] = defaultdict(list)
    for trade in trades:
        assert trade.instrument_id is not None
        trades_by_instrument[trade.instrument_id].append(trade)
    instrument_ids = sorted(
        set(ending_quantities)
        | set(trades_by_instrument)
        | set(corporate_cash_by_instrument)
        | set(corporate_share_by_instrument)
    )
    if (
        not instrument_ids
        and not movements
        and all(value == ZERO for value in cash_fx_pnl_by_currency.values())
    ):
        raise PerformanceRebuildError("组合当日没有持仓、成交或资金变化，无需生成绩效。")

    instruments = list(
        db.scalars(
            select(Instrument)
            .options(selectinload(Instrument.market))
            .where(Instrument.id.in_(instrument_ids))
            .order_by(Instrument.id)
        )
    )
    if len(instruments) != len(instrument_ids):
        raise PerformanceRebuildError("绩效重建引用了不存在的证券主数据。")
    legacy_price_rows = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.instrument_id.in_(instrument_ids),
                DailyBarRecord.trade_date <= performance_date,
            )
            .order_by(
                DailyBarRecord.instrument_id,
                DailyBarRecord.trade_date.desc(),
                DailyBarRecord.created_at.desc(),
            )
        )
    )
    legacy_bars_by_instrument = select_performance_price_bars(
        legacy_price_rows,
        instrument_ids=instrument_ids,
        performance_date=performance_date,
    )
    symbols = sorted({instrument.symbol for instrument in instruments})
    try:
        dataset_reference = resolve_performance_dataset_reference(
            db,
            snapshot_id=dataset_snapshot_id,
            performance_date=performance_date,
            symbols=symbols,
        )
        dataset_evidence = dict(dataset_reference.query_summary)
        price_bars_by_instrument: dict[str, list[PerformanceDailyBarLike]] = (
            legacy_bars_by_instrument
        )
        if dataset_reference.snapshot_id is not None:
            assert dataset_reference.query_start is not None
            snapshot_rows, snapshot_query_evidence = load_performance_daily_bars_from_snapshot(
                db,
                snapshot_id=dataset_reference.snapshot_id,
                instruments=[
                    PerformanceInstrumentReference(
                        instrument_id=instrument.id,
                        market=instrument.market.code,
                        symbol=instrument.symbol,
                    )
                    for instrument in instruments
                ],
                start_date=dataset_reference.query_start,
                end_date=performance_date,
                settings=settings or get_settings(),
            )
            snapshot_bars_by_instrument = select_performance_price_bars(
                snapshot_rows,
                instrument_ids=instrument_ids,
                performance_date=performance_date,
            )
            snapshot_hash = performance_price_bars_hash(snapshot_bars_by_instrument)
            legacy_hash = performance_price_bars_hash(legacy_bars_by_instrument)
            if snapshot_hash != legacy_hash:
                raise PerformanceDatasetReferenceError(
                    "production Snapshot 与兼容日线热投影不一致，绩效重建已失败关闭。"
                )
            price_bars_by_instrument = snapshot_bars_by_instrument
            dataset_evidence.update(snapshot_query_evidence)
            dataset_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            dataset_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": performance_price_bars_hash(legacy_bars_by_instrument),
                }
            )
    except PerformanceDatasetReferenceError as exc:
        raise PerformanceRebuildError(str(exc)) from exc

    selected_bar_dates = [
        bar.trade_date for bars in price_bars_by_instrument.values() for bar in bars
    ]
    reference_start_date = min(selected_bar_dates) if selected_bar_dates else performance_date
    try:
        reference_data_evidence = freeze_performance_reference_data_evidence(
            db,
            instruments=[
                PerformanceInstrumentReference(
                    instrument_id=instrument.id,
                    market=instrument.market.code,
                    symbol=instrument.symbol,
                )
                for instrument in instruments
            ],
            start_date=reference_start_date,
            end_date=performance_date,
            known_at_lte=day_end,
            settings=settings or get_settings(),
        )
    except PerformanceDatasetReferenceError as exc:
        raise PerformanceRebuildError(str(exc)) from exc

    instrument_attribution: list[dict[str, object]] = []
    strategy_pnl: dict[str, Decimal] = defaultdict(lambda: ZERO)
    strategy_trade_ids: dict[str, list[str]] = defaultdict(list)
    lot_allocations = list(
        db.scalars(
            select(TradeLotAllocation)
            .join(Trade, Trade.id == TradeLotAllocation.trade_id)
            .where(
                Trade.portfolio_id == portfolio.id,
                Trade.traded_at >= day_start,
                Trade.traded_at <= day_end,
            )
            .order_by(Trade.traded_at, TradeLotAllocation.id)
        )
    )
    lots_by_instrument: dict[str, list[PositionLotLedgerSnapshot]] = defaultdict(list)
    allocations_by_lot: dict[str, list[TradeLotAllocation]] = defaultdict(list)
    for lot in position_lots:
        lots_by_instrument[lot.instrument_id].append(lot)
    for allocation in lot_allocations:
        allocations_by_lot[allocation.position_lot_id].append(allocation)
    beginning_market_value = ZERO
    ending_market_value = ZERO
    total_instrument_pnl = ZERO
    realized_pnl = ZERO
    total_fee = ZERO
    instrument_pnl_by_currency: dict[str, Decimal] = defaultdict(lambda: ZERO)
    fee_by_currency: dict[str, Decimal] = defaultdict(lambda: ZERO)
    instrument_ids_by_currency: dict[str, set[str]] = defaultdict(set)
    bar_ids: list[str] = []
    for instrument_id in instrument_ids:
        instrument_trades = trades_by_instrument[instrument_id]
        position_currencies = {
            position.currency for position in position_rows.get(instrument_id, [])
        }
        trade_currencies = {trade.currency for trade in instrument_trades}
        currencies = (
            position_currencies | trade_currencies | corporate_currency_by_instrument[instrument_id]
        )
        if len(currencies) != 1:
            raise PerformanceRebuildError("同一证券存在不一致的冻结币种。")
        currency = next(iter(currencies))
        if position_rows.get(instrument_id):
            reference_position = position_rows[instrument_id][0]
            current_fx_rate = reference_position.fx_rate
            previous_fx_rate = reference_position.previous_fx_rate
            if any(
                position.fx_rate != current_fx_rate or position.previous_fx_rate != previous_fx_rate
                for position in position_rows[instrument_id]
            ):
                raise PerformanceRebuildError("同一证券存在不一致的冻结 FX 汇率。")
        else:
            reference_account_id = (
                instrument_trades[0].account_id
                if instrument_trades
                else corporate_account_by_instrument.get(instrument_id)
            )
            reference_account = (
                accounts_by_id.get(reference_account_id)
                if reference_account_id is not None
                else None
            )
            if reference_account is None:
                raise PerformanceRebuildError("成交引用了组合范围外的账户。")
            current_fx_rate = reference_account.fx_rate
            previous_fx_rate = reference_account.previous_fx_rate
        buy_quantity = sum(
            (trade.quantity for trade in instrument_trades if trade.side == "buy"),
            ZERO,
        )
        sell_quantity = sum(
            (trade.quantity for trade in instrument_trades if trade.side == "sell"),
            ZERO,
        )
        ending_quantity = ending_quantities[instrument_id]
        corporate_share_quantity = corporate_share_by_instrument[instrument_id]
        terminal_share_quantity = terminal_share_by_instrument[instrument_id]
        beginning_quantity = (
            ending_quantity - buy_quantity + sell_quantity - corporate_share_quantity
        )
        if beginning_quantity < ZERO:
            raise PerformanceRebuildError("账本反推得到负的期初持仓，请先完成持仓对账。")
        bars = price_bars_by_instrument[instrument_id]
        ending_bar = bars[0] if bars and bars[0].trade_date == performance_date else None
        previous_bar = next(
            (bar for bar in bars if bar.trade_date < performance_date),
            None,
        )
        label = (
            position_rows[instrument_id][0].symbol
            if position_rows.get(instrument_id)
            else (instrument_trades[0].symbol if instrument_trades else instrument_id)
        )
        is_terminal_close = (
            ending_quantity == ZERO
            and terminal_share_quantity < ZERO
            and -terminal_share_quantity == beginning_quantity
        )
        if ending_bar is None and not is_terminal_close:
            raise PerformanceRebuildError(f"{label} 缺少当日收盘价，不能生成正式绩效。")
        if previous_bar is None and (beginning_quantity > ZERO or sell_quantity > ZERO):
            raise PerformanceRebuildError(f"{label} 缺少前一交易日收盘价。")
        if ending_bar is None and previous_bar is None:
            raise PerformanceRebuildError(f"{label} 缺少终止结算前的权威收盘价。")
        if previous_bar is not None:
            previous_close = previous_bar.close
        else:
            assert ending_bar is not None
            previous_close = ending_bar.close
        ending_close = ending_bar.close if ending_bar is not None else previous_close
        beginning_value_local = beginning_quantity * previous_close
        ending_value_local = ending_quantity * ending_close
        beginning_value = beginning_value_local * previous_fx_rate
        ending_value = ending_value_local * current_fx_rate
        instrument_trade_cash_local = sum(
            (trade.net_cash_effect for trade in instrument_trades),
            ZERO,
        )
        corporate_cash_income_local = corporate_cash_by_instrument[instrument_id]
        terminal_cash_income_local = terminal_cash_by_instrument[instrument_id]
        instrument_trade_cash = instrument_trade_cash_local * current_fx_rate
        corporate_cash_income = corporate_cash_income_local * current_fx_rate
        instrument_pnl = (
            ending_value - beginning_value + instrument_trade_cash + corporate_cash_income
        )
        instrument_fee_local = sum(
            (trade.fee for trade in instrument_trades),
            ZERO,
        )
        instrument_fee = instrument_fee_local * current_fx_rate
        instrument_realized_local = sum(
            (
                (trade.price - previous_close) * trade.quantity
                for trade in instrument_trades
                if trade.side == "sell"
            ),
            ZERO,
        )
        if terminal_share_quantity < ZERO:
            instrument_realized_local += (
                terminal_cash_income_local - previous_close * -terminal_share_quantity
            )
        instrument_realized = instrument_realized_local * current_fx_rate
        beginning_market_value += beginning_value
        ending_market_value += ending_value
        total_instrument_pnl += instrument_pnl
        realized_pnl += instrument_realized
        total_fee += instrument_fee
        instrument_pnl_by_currency[currency] += instrument_pnl
        fee_by_currency[currency] += instrument_fee
        instrument_ids_by_currency[currency].add(instrument_id)
        if ending_bar is not None:
            bar_ids.append(ending_bar.id)
        if previous_bar is not None:
            bar_ids.append(previous_bar.id)

        attributed_lot_pnl = ZERO
        allocated_terminal_cash = sum(
            (
                corporate_proceeds_by_lot[lot.source_position_lot_id]
                for lot in lots_by_instrument.get(instrument_id, [])
            ),
            ZERO,
        )
        residual_corporate_cash = corporate_cash_income_local - allocated_terminal_cash
        for lot in lots_by_instrument.get(instrument_id, []):
            if lot.currency != currency:
                raise PerformanceRebuildError("持仓批次币种与证券币种不一致。")
            allocations = allocations_by_lot.get(lot.source_position_lot_id, [])
            opened_quantity = sum(
                (
                    allocation.quantity
                    for allocation in allocations
                    if allocation.allocation_type == "open"
                ),
                ZERO,
            )
            closed_quantity = sum(
                (
                    allocation.quantity
                    for allocation in allocations
                    if allocation.allocation_type == "close"
                ),
                ZERO,
            )
            beginning_lot_quantity = lot.remaining_quantity + closed_quantity - opened_quantity
            beginning_lot_quantity -= corporate_quantity_by_lot[lot.source_position_lot_id]
            if beginning_lot_quantity < ZERO:
                raise PerformanceRebuildError("持仓批次反推得到负的期初数量。")
            lot_cash = sum(
                (
                    -allocation.cost_basis
                    if allocation.allocation_type == "open"
                    else allocation.proceeds - allocation.fee
                    for allocation in allocations
                ),
                ZERO,
            )
            lot_pnl = (
                lot.remaining_quantity * ending_close * current_fx_rate
                - beginning_lot_quantity * previous_close * previous_fx_rate
                + (lot_cash + corporate_proceeds_by_lot[lot.source_position_lot_id])
                * current_fx_rate
            )
            if beginning_quantity > ZERO and residual_corporate_cash > ZERO:
                lot_pnl += (
                    residual_corporate_cash
                    * current_fx_rate
                    * beginning_lot_quantity
                    / beginning_quantity
                )
            source_key = _position_lot_source_key(lot)
            strategy_pnl[source_key] += lot_pnl
            strategy_trade_ids[source_key].extend(allocation.trade_id for allocation in allocations)
            attributed_lot_pnl += lot_pnl
        unattributed_pnl = instrument_pnl - attributed_lot_pnl
        if unattributed_pnl != ZERO:
            strategy_pnl["unassigned_holdings"] += unattributed_pnl
        formal_industry = get_instrument_classification_as_of(
            db,
            instrument_id=instrument_id,
            scheme=DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
            level=1,
            as_of=performance_date,
        )
        instrument_attribution.append(
            {
                "instrument_id": instrument_id,
                "market": (
                    position_rows[instrument_id][0].market
                    if position_rows.get(instrument_id)
                    else (instrument_trades[0].market if instrument_trades else "UNKNOWN")
                ),
                "industry": (
                    formal_industry.name
                    if formal_industry is not None
                    else (
                        position_rows[instrument_id][0].industry or "未分类"
                        if position_rows.get(instrument_id)
                        else "未分类"
                    )
                ),
                "industry_classification_scheme": (
                    formal_industry.scheme if formal_industry is not None else None
                ),
                "industry_classification_record_id": (
                    formal_industry.id if formal_industry is not None else None
                ),
                "industry_classification_source_hash": (
                    formal_industry.source_hash if formal_industry is not None else None
                ),
                "currency": currency,
                "fx_rate": str(current_fx_rate),
                "previous_fx_rate": str(previous_fx_rate),
                "symbol": label,
                "beginning_quantity": str(beginning_quantity),
                "ending_quantity": str(ending_quantity),
                "previous_close": str(previous_close),
                "ending_close": str(ending_close),
                "beginning_market_value_local": str(beginning_value_local),
                "ending_market_value_local": str(ending_value_local),
                "beginning_market_value": str(beginning_value),
                "ending_market_value": str(ending_value),
                "trade_ids": [trade.id for trade in instrument_trades],
                "trade_net_cash": str(instrument_trade_cash),
                "trade_net_cash_local": str(instrument_trade_cash_local),
                "corporate_action_share_quantity": str(corporate_share_quantity),
                "corporate_action_cash_income": str(corporate_cash_income),
                "corporate_action_cash_income_local": str(corporate_cash_income_local),
                "terminal_cash_settlement_quantity": str(terminal_share_quantity),
                "terminal_cash_settlement_income": str(
                    terminal_cash_income_local * current_fx_rate
                ),
                "terminal_cash_settlement_income_local": str(terminal_cash_income_local),
                "fee": str(instrument_fee),
                "fee_local": str(instrument_fee_local),
                "realized_vs_previous_close": str(instrument_realized),
                "realized_vs_previous_close_local": str(instrument_realized_local),
                "net_pnl": str(instrument_pnl),
            }
        )

    beginning_equity = beginning_cash + beginning_market_value
    ending_equity = ending_cash + ending_market_value
    ledger_pnl = ending_equity - beginning_equity - external_cash_flow
    total_cash_fx_pnl = sum(cash_fx_pnl_by_currency.values(), ZERO)
    if ledger_pnl != total_instrument_pnl + total_cash_fx_pnl:
        raise PerformanceRebuildError("权益变化与逐证券、现金汇兑归因不一致，请先完成账本对账。")
    unrealized_pnl = ledger_pnl + total_fee - realized_pnl
    currency_attribution = [
        {
            "currency": currency,
            "instrument_pnl": str(instrument_pnl_by_currency[currency]),
            "cash_fx_pnl": str(cash_fx_pnl_by_currency[currency]),
            "net_pnl": str(
                instrument_pnl_by_currency[currency] + cash_fx_pnl_by_currency[currency]
            ),
            "fee": str(fee_by_currency[currency]),
            "instrument_ids": sorted(instrument_ids_by_currency[currency]),
        }
        for currency in sorted(set(instrument_pnl_by_currency) | set(cash_fx_pnl_by_currency))
    ]
    fx_rate_record_ids = sorted(
        {
            record_id
            for fx_snapshot in fx_rate_snapshots
            for record_id in (
                fx_snapshot.current_record_id,
                fx_snapshot.previous_record_id,
            )
        }
    )
    lineage: dict[str, object] = {
        "account_ids": account_ids,
        "position_ids": sorted(position.source_position_id for position in positions),
        "position_lot_ids": sorted(lot.source_position_lot_id for lot in position_lots),
        "ledger_snapshot_id": ledger_snapshot.id,
        "ledger_snapshot_generation": ledger_snapshot.generation,
        "account_ledger_snapshot_ids": sorted(account.id for account in accounts),
        "position_ledger_snapshot_ids": sorted(position.id for position in positions),
        "position_lot_ledger_snapshot_ids": sorted(lot.id for lot in position_lots),
        "fx_rate_ledger_snapshot_ids": sorted(fx_snapshot.id for fx_snapshot in fx_rate_snapshots),
        "fx_rate_record_ids": fx_rate_record_ids,
        "trade_lot_allocation_ids": sorted(allocation.id for allocation in lot_allocations),
        "corporate_action_event_ids": sorted(event.id for event in corporate_action_events),
        "corporate_action_lot_allocation_ids": sorted(
            allocation.id for allocation in corporate_lot_allocations
        ),
        "trade_ids": [trade.id for trade in trades],
        "cash_movement_ids": [movement.id for movement in movements],
        "daily_bar_ids": sorted(set(bar_ids)),
        "dataset_snapshot_id": dataset_reference.snapshot_id,
        "dataset_release_id": dataset_reference.release_id,
        "dataset_read_mode": dataset_reference.read_mode,
        "dataset_reference": dataset_evidence,
        **reference_data_evidence,
        "base_currency": portfolio.base_currency,
        "valuation": "official_daily_close_and_frozen_fx",
        "price_adjustment_policy": "raw_close_plus_corporate_action_ledger",
        "cash_flow_policy": "external_capital_movements_only",
    }
    attribution: dict[str, object] = {
        "methodology": (
            "收盘到收盘总收益；卖出实现按前收盘基准，"
            "持仓收益按 FIFO 成本批次及其冻结策略来源跨日归属；"
            "现金分红和送转股份来自不可变公司行动账本事件，不作为外部入金；"
            "现金并购、强制赎回或退市现金结算按权威条款全量注销证券并确认实际现金；"
            "外币证券和现金分别按前期与当期冻结汇率换算，现金汇兑损益单独归因。"
        ),
        "net_pnl": str(ledger_pnl),
        "by_instrument": instrument_attribution,
        "by_currency": currency_attribution,
        "by_strategy": [
            {
                "source": source,
                "net_pnl": str(strategy_pnl[source]),
                "trade_ids": sorted(set(strategy_trade_ids.get(source, []))),
            }
            for source in sorted(strategy_pnl)
        ],
        "reconciliation": {
            "trade_net_cash": str(trade_net_cash),
            "trade_cash_movement": str(trade_cash),
            "external_cash_flow": str(external_cash_flow),
            "instrument_pnl": str(total_instrument_pnl),
            "cash_fx_pnl": str(total_cash_fx_pnl),
            "base_currency": portfolio.base_currency,
            "difference": "0",
        },
    }
    input_payload = {
        "portfolio_id": portfolio.id,
        "performance_date": performance_date.isoformat(),
        "beginning_cash": str(beginning_cash),
        "ending_cash": str(ending_cash),
        "attribution": attribution,
        "data_lineage": lineage,
        "model_version": PERFORMANCE_MODEL_VERSION,
    }
    input_hash = hashlib.sha256(
        json.dumps(
            _normalize_performance_hash_payload(input_payload),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    existing = db.scalar(
        select(PerformanceDaily).where(
            PerformanceDaily.portfolio_id == portfolio.id,
            PerformanceDaily.performance_date == performance_date,
            PerformanceDaily.attribution_type == "total",
        )
    )
    if existing is not None and existing.input_hash == input_hash:
        return existing
    next_generation = (existing.generation + 1) if existing is not None else 1
    performance = record_daily_performance(
        db,
        portfolio_id=portfolio.id,
        performance_date=performance_date,
        attribution_type="total",
        beginning_equity=beginning_equity,
        ending_equity=ending_equity,
        cash_flow=external_cash_flow,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        fee=total_fee,
        attribution=attribution,
    )
    performance.status = "ready"
    performance.model_version = PERFORMANCE_MODEL_VERSION
    performance.input_hash = input_hash
    performance.dataset_snapshot_id = dataset_reference.snapshot_id
    performance.dataset_release_id = dataset_reference.release_id
    performance.dataset_read_mode = dataset_reference.read_mode
    performance.dataset_query_summary = dataset_evidence
    performance.generation = next_generation
    performance.data_lineage = lineage
    write_audit(
        db,
        action="reviews.performance_rebuilt",
        entity_type="performance_daily",
        entity_id=performance.id,
        user_id=user_id,
        message="日度绩效已从收盘行情、成交和现金账本重建。",
        details={
            "portfolio_id": portfolio.id,
            "performance_date": performance_date.isoformat(),
            "generation": next_generation,
            "model_version": PERFORMANCE_MODEL_VERSION,
            "input_hash": input_hash,
            "dataset_snapshot_id": dataset_reference.snapshot_id,
            "dataset_release_id": dataset_reference.release_id,
            "dataset_read_mode": dataset_reference.read_mode,
            "adjustment_factor_dataset_snapshot_id": (
                reference_data_evidence["adjustment_factor_dataset"].get("snapshot_id")
            ),
            "corporate_action_dataset_snapshot_id": (
                reference_data_evidence["corporate_action_dataset"].get("snapshot_id")
            ),
            "return_rate": str(performance.return_rate),
            "net_pnl": str(ledger_pnl),
        },
    )
    db.flush()
    db.refresh(performance)
    return performance


def _normalize_performance_hash_payload(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _normalize_performance_hash_payload(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_performance_hash_payload(item) for item in value]
    if isinstance(value, str):
        try:
            numeric = Decimal(value)
        except InvalidOperation:
            return value
        if numeric.is_finite():
            return format(numeric.normalize(), "f")
    return value


def _position_lot_source_key(lot: PositionLotLedgerSnapshot) -> str:
    if lot.strategy_version_id is not None:
        label = lot.strategy_code or lot.strategy_id or "strategy"
        version = lot.strategy_version or lot.strategy_version_id
        return f"strategy:{label}@{version}"
    return f"{lot.source_type}:{lot.source_id or 'unversioned'}"


def calculate_return_rate(
    *,
    beginning_equity: Decimal,
    ending_equity: Decimal,
    cash_flow: Decimal,
) -> Decimal:
    if beginning_equity <= ZERO:
        return ZERO.quantize(RETURN_RATE_QUANT)
    return ((ending_equity - beginning_equity - cash_flow) / beginning_equity).quantize(
        RETURN_RATE_QUANT
    )


def aggregate_monthly_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    year: int,
    month: int,
) -> MonthlyReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    start_date = date(year, month, 1)
    end_date = date(year, month, monthrange(year, month)[1])
    db.flush()
    performance_items = list(
        db.scalars(
            select(PerformanceDaily)
            .where(
                PerformanceDaily.portfolio_id == portfolio_id,
                PerformanceDaily.attribution_type == "total",
                PerformanceDaily.performance_date >= start_date,
                PerformanceDaily.performance_date <= end_date,
            )
            .order_by(PerformanceDaily.performance_date.asc())
        )
    )
    mistake_items = list(
        db.scalars(
            select(MistakeReview).where(
                MistakeReview.user_id == user_id,
                MistakeReview.portfolio_id == portfolio_id,
                MistakeReview.occurred_on >= start_date,
                MistakeReview.occurred_on <= end_date,
            )
        )
    )

    total_return_rate = compound_return_rate(item.return_rate for item in performance_items)
    total_realized_pnl = sum_decimal(item.realized_pnl for item in performance_items)
    total_unrealized_pnl = sum_decimal(item.unrealized_pnl for item in performance_items)
    total_fee = sum_decimal(item.fee for item in performance_items)
    mistake_counts: dict[str, int] = {}
    for mistake in mistake_items:
        mistake_counts[mistake.mistake_type] = mistake_counts.get(mistake.mistake_type, 0) + 1

    review = db.scalar(
        select(MonthlyReview).where(
            MonthlyReview.user_id == user_id,
            MonthlyReview.portfolio_id == portfolio_id,
            MonthlyReview.year == year,
            MonthlyReview.month == month,
        )
    )
    created = review is None
    if review is None:
        review = MonthlyReview(
            user_id=user_id,
            portfolio=portfolio,
            year=year,
            month=month,
            summary="",
            performance_summary={},
            attribution_summary={},
            mistake_summary={},
            action_items=[],
        )
        db.add(review)

    review.performance_summary = {
        "trading_days": len(performance_items),
        "total_return_rate": format_decimal(total_return_rate),
        "total_realized_pnl": format_decimal(total_realized_pnl),
        "total_unrealized_pnl": format_decimal(total_unrealized_pnl),
        "total_fee": format_decimal(total_fee),
    }
    review.attribution_summary = {
        "total_pnl": format_decimal(total_realized_pnl + total_unrealized_pnl),
        "fee": format_decimal(total_fee),
    }
    review.mistake_summary = dict(mistake_counts)
    db.flush()
    write_audit(
        db,
        action="reviews.monthly_create" if created else "reviews.monthly_update",
        entity_type="monthly_review",
        entity_id=review.id,
        user_id=user_id,
        message="周期总结已生成。" if created else "周期总结已更新。",
        details={
            "portfolio_id": portfolio_id,
            "year": year,
            "month": month,
        },
    )
    db.flush()
    db.refresh(review)
    return review


def build_review_overview(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date,
    end: date,
) -> dict[str, object]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    daily_reviews = list(
        db.scalars(
            select(DailyReview).where(
                DailyReview.user_id == user_id,
                DailyReview.portfolio_id == portfolio_id,
                DailyReview.review_date >= start,
                DailyReview.review_date <= end,
            )
        )
    )
    trade_reviews = list(
        db.scalars(
            select(TradeReview).where(
                TradeReview.user_id == user_id,
                TradeReview.portfolio_id == portfolio_id,
                TradeReview.review_date >= start,
                TradeReview.review_date <= end,
            )
        )
    )
    trade_start = datetime.combine(start, time.min, tzinfo=UTC)
    trade_end = datetime.combine(end, time.max, tzinfo=UTC)
    trades = list(
        db.scalars(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.portfolio_id == portfolio_id,
                Trade.traded_at >= trade_start,
                Trade.traded_at <= trade_end,
            )
        )
    )
    mistakes = list(
        db.scalars(
            select(MistakeReview).where(
                MistakeReview.user_id == user_id,
                MistakeReview.portfolio_id == portfolio_id,
                MistakeReview.occurred_on >= start,
                MistakeReview.occurred_on <= end,
            )
        )
    )
    performance_items = list(
        db.scalars(
            select(PerformanceDaily)
            .where(
                PerformanceDaily.portfolio_id == portfolio_id,
                PerformanceDaily.attribution_type == "total",
                PerformanceDaily.performance_date >= start,
                PerformanceDaily.performance_date <= end,
            )
            .order_by(PerformanceDaily.performance_date.asc())
        )
    )
    latest_performance = performance_items[-1] if performance_items else None
    total_realized_pnl = sum_decimal(item.realized_pnl for item in performance_items)
    total_unrealized_pnl = sum_decimal(item.unrealized_pnl for item in performance_items)
    total_fee = sum_decimal(item.fee for item in performance_items)

    return {
        "portfolio_id": portfolio_id,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "daily_review_count": len(daily_reviews),
        "trade_count": len(trades),
        "trade_review_count": len(trade_reviews),
        "mistake_count": len(mistakes),
        "open_action_item_count": sum(len(review.action_items) for review in daily_reviews),
        "latest_performance_date": (
            latest_performance.performance_date.isoformat() if latest_performance else None
        ),
        "latest_return_rate": (
            format_decimal(latest_performance.return_rate)
            if latest_performance
            else format_decimal(ZERO.quantize(RETURN_RATE_QUANT))
        ),
        "total_return_rate": format_decimal(
            compound_return_rate(item.return_rate for item in performance_items)
        ),
        "total_realized_pnl": format_decimal(total_realized_pnl),
        "total_unrealized_pnl": format_decimal(total_unrealized_pnl),
        "total_fee": format_decimal(total_fee),
        "net_pnl": format_decimal(total_realized_pnl + total_unrealized_pnl),
    }


def sum_decimal(values: Iterable[Decimal]) -> Decimal:
    return sum(values, ZERO)


def compound_return_rate(values: Iterable[Decimal]) -> Decimal:
    compound = Decimal("1")
    has_value = False
    for value in values:
        has_value = True
        compound *= Decimal("1") + value
    if not has_value:
        return ZERO.quantize(RETURN_RATE_QUANT)
    return (compound - Decimal("1")).quantize(RETURN_RATE_QUANT)


def format_decimal(value: Decimal) -> str:
    return str(value)
