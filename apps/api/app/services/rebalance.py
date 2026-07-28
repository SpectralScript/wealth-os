from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_FLOOR, ROUND_UP, Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.application.market_state_data import (
    MarketStateDatasetReferenceError,
    end_of_trade_date,
    freeze_market_state_dataset_evidence,
)
from app.application.reference_event_data import (
    ReferenceEventDatasetError,
    ReferenceEventInstrument,
    freeze_reference_event_dataset_evidence,
    validate_reference_event_dataset_evidence,
)
from app.application.trading_data import (
    TradingDailyBarLike,
    TradingDatasetReferenceError,
    TradingInstrumentReference,
    load_trading_daily_bars_from_snapshot,
    resolve_trading_dataset_reference,
    select_trading_price_bars,
    trading_price_bars_hash,
)
from app.core.config import Settings, get_settings
from app.core.time import ensure_china_timezone, now_china
from app.models import (
    Account,
    DailyBarRecord,
    FactorExposureRecord,
    Instrument,
    InstrumentClassification,
    InvestmentPolicy,
    MarketRule,
    Order,
    OrderPlan,
    Portfolio,
    Position,
    RebalanceAdjustment,
    RebalanceFxRequirement,
    RebalanceLeg,
    RebalanceProposal,
    RiskBudget,
    RiskSnapshot,
    StrategyRun,
    StrategyVersion,
    TargetPortfolio,
    TargetPosition,
    TargetPositionFactorExposure,
    TargetStrategyContribution,
)
from app.risk.budget import calculate_stress_loss, shock_by_market
from app.risk.covariance import CovarianceRiskError, project_covariance_risk
from app.services.auth import write_audit
from app.services.corporate_action_lineage import freeze_corporate_action_state
from app.services.factor_exposures import FactorExposureError, ensure_factor_exposures
from app.services.fx_conversions import (
    FxConversionCreation,
    create_fx_conversion_plan,
    estimate_fx_conversion,
)
from app.services.fx_rates import (
    FxRateError,
    FxRateSelection,
    resolve_fx_rate_selection,
)
from app.services.industry_lookthrough import (
    IndustryExposureResolution,
    IndustryLookthroughError,
    resolve_industry_exposure_as_of,
)
from app.services.market import get_instrument_by_market_symbol
from app.services.orders import create_order_plan
from app.services.policy import (
    InvestmentPolicyValidationError,
    ensure_default_investment_policy,
)
from app.services.portfolio import get_portfolio
from app.services.risk_budget import (
    RiskBudgetValidationError,
    ensure_default_risk_budget,
)
from app.services.transaction_costs import (
    estimate_transaction_cost,
    transaction_cost_profile_by_market,
)

WEIGHT_QUANT = Decimal("0.00000001")
MONEY_QUANT = Decimal("0.0001")
ZERO = Decimal("0")
ONE = Decimal("1")
OPEN_ORDER_PLAN_STATUSES = {
    "draft",
    "risk_checked",
    "approved",
    "submitted",
    "partially_filled",
    "cancel_pending",
}
OPEN_ORDER_STATUSES = {"submitted", "partially_filled", "cancel_pending"}


class TargetPortfolioValidationError(ValueError):
    """目标组合输入不满足可执行约束。"""


class RebalanceValidationError(ValueError):
    """再平衡建议无法安全计算或推进。"""


def _load_open_order_state(
    db: Session,
    *,
    portfolio_id: str,
    account_ids: list[str],
) -> tuple[list[OrderPlan], list[Order], list[OrderPlan]]:
    plans = list(
        db.scalars(
            select(OrderPlan).where(
                OrderPlan.portfolio_id == portfolio_id,
                OrderPlan.status.in_(OPEN_ORDER_PLAN_STATUSES),
                (OrderPlan.planned_account_id.is_(None))
                | (OrderPlan.planned_account_id.in_(account_ids)),
            )
        )
    )
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.order_plan))
            .where(
                Order.portfolio_id == portfolio_id,
                Order.account_id.in_(account_ids),
                Order.status.in_(OPEN_ORDER_STATUSES),
            )
        )
    )
    reserved_plan_ids = {
        order.order_plan_id
        for order in orders
        if order.reservation_status == "active" and order.reserved_quantity > ZERO
    }
    ambiguous_plans = [
        plan
        for plan in plans
        if plan.status not in OPEN_ORDER_STATUSES or plan.id not in reserved_plan_ids
    ]
    return plans, orders, ambiguous_plans


def _open_order_state_snapshot(
    plans: list[OrderPlan],
    orders: list[Order],
) -> dict[str, object]:
    return {
        "plans": [
            {
                "id": plan.id,
                "instrument_id": plan.instrument_id,
                "side": plan.side,
                "quantity": str(plan.quantity),
                "limit_price": str(plan.limit_price),
                "status": plan.status,
            }
            for plan in sorted(plans, key=lambda item: item.id)
        ],
        "reservations": [
            {
                "order_id": order.id,
                "order_plan_id": order.order_plan_id,
                "account_id": order.account_id,
                "instrument_id": order.instrument_id,
                "side": order.side,
                "status": order.status,
                "reserved_cash": str(order.reserved_cash),
                "reserved_quantity": str(order.reserved_quantity),
                "reservation_status": order.reservation_status,
            }
            for order in sorted(orders, key=lambda item: item.id)
        ],
    }


@dataclass(frozen=True)
class TargetAllocation:
    market: str
    symbol: str
    target_weight: Decimal
    rationale: str | None = None


@dataclass(frozen=True)
class ResolvedTargetAllocation:
    instrument: Instrument
    allocation: TargetAllocation
    industry_classification: InstrumentClassification | None
    industry_resolution: IndustryExposureResolution | None
    factor_exposures: dict[str, FactorExposureRecord]


@dataclass(frozen=True)
class AggregatedPosition:
    instrument_id: str
    symbol: str
    quantity: Decimal
    available_quantity: Decimal
    last_price: Decimal


@dataclass(frozen=True)
class StrategySleevePosition:
    market: str
    symbol: str
    instrument_weight: Decimal
    rationale: str | None = None


@dataclass(frozen=True)
class StrategySleeve:
    strategy_version_id: str
    strategy_run_id: str | None
    allocation_weight: Decimal
    positions: list[StrategySleevePosition]


def create_target_portfolio(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    name: str,
    as_of: date,
    source_type: str,
    source_id: str | None,
    cash_target_weight: Decimal,
    rationale: str | None,
    allocations: list[TargetAllocation],
) -> TargetPortfolio:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise TargetPortfolioValidationError("未找到投资组合。")
    db.execute(select(Portfolio.id).where(Portfolio.id == portfolio_id).with_for_update())
    normalized_name = name.strip()
    if not normalized_name:
        raise TargetPortfolioValidationError("目标组合名称不能为空。")
    if not allocations:
        raise TargetPortfolioValidationError("目标组合至少需要一个证券配置。")
    try:
        policy = ensure_default_investment_policy(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            effective_from=as_of,
        )
    except InvestmentPolicyValidationError as exc:
        raise TargetPortfolioValidationError(str(exc)) from exc
    try:
        risk_budget = ensure_default_risk_budget(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            effective_from=as_of,
        )
    except RiskBudgetValidationError as exc:
        raise TargetPortfolioValidationError(str(exc)) from exc
    if cash_target_weight < policy.min_cash_weight:
        raise TargetPortfolioValidationError(f"现金目标低于投资政策下限 {policy.min_cash_weight}。")
    if cash_target_weight > policy.max_cash_weight:
        raise TargetPortfolioValidationError(f"现金目标高于投资政策上限 {policy.max_cash_weight}。")

    resolved_allocations: list[ResolvedTargetAllocation] = []
    instrument_ids: set[str] = set()
    target_weight_sum = ZERO
    stress_shocks = shock_by_market(risk_budget.market_shocks)
    target_stress_loss = ZERO
    for allocation in allocations:
        market = allocation.market.strip().upper()
        symbol = allocation.symbol.strip().upper()
        instrument = get_instrument_by_market_symbol(
            db,
            market_code=market,
            symbol=symbol,
        )
        if instrument is None:
            raise TargetPortfolioValidationError(f"未找到当前有效证券主数据：{market}:{symbol}")
        if instrument.market.code not in policy.allowed_markets:
            raise TargetPortfolioValidationError(f"投资政策不允许市场：{instrument.market.code}")
        if instrument.id in instrument_ids:
            raise TargetPortfolioValidationError(
                f"目标组合包含重复证券：{instrument.market.code}:{instrument.symbol}"
            )
        if allocation.target_weight <= ZERO:
            raise TargetPortfolioValidationError("目标权重必须大于 0。")
        if allocation.target_weight > policy.max_position_weight:
            raise TargetPortfolioValidationError(
                f"{instrument.symbol} 目标权重超过投资政策单一证券上限 "
                f"{policy.max_position_weight}。"
            )
        market_shock = stress_shocks.get(instrument.market.code)
        if market_shock is None:
            raise TargetPortfolioValidationError(
                f"风险预算缺少市场压力情景：{instrument.market.code}"
            )
        stress_contribution = allocation.target_weight * abs(market_shock)
        if stress_contribution > risk_budget.max_position_stress_contribution:
            raise TargetPortfolioValidationError(
                f"{instrument.symbol} 压力损失贡献 {stress_contribution} 超过"
                f"风险预算单一证券上限 "
                f"{risk_budget.max_position_stress_contribution}。"
            )
        target_stress_loss += stress_contribution
        try:
            industry_resolution = resolve_industry_exposure_as_of(
                db,
                instrument=instrument,
                scheme=risk_budget.industry_classification_scheme,
                level=1,
                as_of=as_of,
            )
        except IndustryLookthroughError as exc:
            raise TargetPortfolioValidationError(str(exc)) from exc
        industry_classification = (
            industry_resolution.direct_classification if industry_resolution is not None else None
        )
        if risk_budget.enforce_exposure_limits and industry_resolution is None:
            raise TargetPortfolioValidationError(
                f"{instrument.market.code}:{instrument.symbol} 缺少截至 {as_of} 可知的 "
                f"{risk_budget.industry_classification_scheme} 一级行业暴露；"
                "股票需同步正式分类，ETF 需导入合格实际组合持仓或同步稳定跟踪指数与指数成分，"
                "或关闭行业/币种暴露硬门禁。"
            )
        factor_exposures: dict[str, FactorExposureRecord] = {}
        if risk_budget.enforce_factor_limits:
            try:
                factor_exposures = ensure_factor_exposures(
                    db,
                    instrument=instrument,
                    as_of=as_of,
                    factor_codes=_factor_limit_codes(risk_budget),
                    model_code=risk_budget.factor_model_code,
                    benchmark_instrument=policy.benchmark_instrument,
                    owner_user_id=risk_budget.user_id,
                )
            except FactorExposureError as exc:
                raise TargetPortfolioValidationError(str(exc)) from exc
            stale_records = [
                record
                for record in factor_exposures.values()
                if (as_of - record.as_of).days > risk_budget.factor_exposure_max_age_days
            ]
            if stale_records:
                details = ",".join(
                    f"{record.factor_code}@{record.as_of}"
                    for record in sorted(stale_records, key=lambda item: item.factor_code)
                )
                raise TargetPortfolioValidationError(
                    f"{instrument.market.code}:{instrument.symbol} 的因子载荷已陈旧："
                    f"{details}；最大允许 {risk_budget.factor_exposure_max_age_days} 天。"
                )
        instrument_ids.add(instrument.id)
        target_weight_sum += allocation.target_weight
        resolved_allocations.append(
            ResolvedTargetAllocation(
                instrument=instrument,
                allocation=allocation,
                industry_classification=industry_classification,
                industry_resolution=industry_resolution,
                factor_exposures=factor_exposures,
            )
        )

    total_weight = target_weight_sum + cash_target_weight
    if abs(total_weight - ONE) > WEIGHT_QUANT:
        raise TargetPortfolioValidationError(
            f"证券目标权重与现金目标权重之和必须等于 1，当前为 {total_weight}。"
        )
    if target_stress_loss > risk_budget.max_portfolio_stress_loss:
        raise TargetPortfolioValidationError(
            f"目标组合压力损失 {target_stress_loss} 超过风险预算上限 "
            f"{risk_budget.max_portfolio_stress_loss}。"
        )
    target_exposures = _build_target_exposure_evidence(
        resolved_allocations=resolved_allocations,
        cash_target_weight=cash_target_weight,
        cash_currency=portfolio.base_currency,
        risk_budget=risk_budget,
    )
    if risk_budget.enforce_exposure_limits or risk_budget.enforce_factor_limits:
        _raise_for_target_exposure_breaches(
            target_exposures=target_exposures,
            risk_budget=risk_budget,
            error_type=TargetPortfolioValidationError,
        )

    superseded_target_ids = select(TargetPortfolio.id).where(
        TargetPortfolio.portfolio_id == portfolio_id,
        TargetPortfolio.name == normalized_name,
        TargetPortfolio.status.in_(("active", "policy_outdated")),
    )
    superseded_at = now_china()
    db.execute(
        update(RebalanceProposal)
        .where(
            RebalanceProposal.target_portfolio_id.in_(superseded_target_ids),
            RebalanceProposal.status.in_(("calculated", "review", "approved", "blocked")),
        )
        .values(status="superseded", updated_at=superseded_at)
    )
    db.execute(
        update(TargetPortfolio)
        .where(TargetPortfolio.id.in_(superseded_target_ids))
        .values(status="superseded", updated_at=superseded_at)
    )
    latest_version = db.scalar(
        select(func.max(TargetPortfolio.version)).where(
            TargetPortfolio.portfolio_id == portfolio_id,
            TargetPortfolio.name == normalized_name,
        )
    )
    version = (latest_version or 0) + 1
    snapshot_positions = [
        {
            "instrument_id": resolved.instrument.id,
            "market": resolved.instrument.market.code,
            "symbol": resolved.instrument.symbol,
            "currency": resolved.instrument.market.currency,
            "industry": (
                resolved.industry_resolution.primary_industry
                if resolved.industry_resolution is not None
                else None
            ),
            "industry_classification_scheme": (
                resolved.industry_resolution.scheme
                if resolved.industry_resolution is not None
                else None
            ),
            "industry_classification_record_id": (
                resolved.industry_classification.id
                if resolved.industry_classification is not None
                else None
            ),
            "industry_exposures": (
                {
                    key: str(value.quantize(WEIGHT_QUANT))
                    for key, value in sorted(resolved.industry_resolution.exposures.items())
                }
                if resolved.industry_resolution is not None
                else {}
            ),
            "industry_lookthrough": (
                resolved.industry_resolution.lookthrough
                if resolved.industry_resolution is not None
                else {}
            ),
            "factor_exposures": [
                {
                    "factor_code": code,
                    "model_code": record.model_code,
                    "exposure": str(record.exposure),
                    "factor_exposure_record_id": record.id,
                    "as_of": record.as_of.isoformat(),
                }
                for code, record in sorted(resolved.factor_exposures.items())
            ],
            "target_weight": str(resolved.allocation.target_weight.quantize(WEIGHT_QUANT)),
        }
        for resolved in resolved_allocations
    ]
    target = TargetPortfolio(
        user_id=user_id,
        portfolio=portfolio,
        investment_policy=policy,
        risk_budget=risk_budget,
        name=normalized_name,
        version=version,
        as_of=as_of,
        status="active",
        source_type=source_type.strip() or "manual",
        source_id=source_id.strip() if source_id else None,
        cash_target_weight=cash_target_weight,
        rationale=rationale.strip() if rationale else None,
        input_snapshot={
            "as_of": as_of.isoformat(),
            "cash_target_weight": str(cash_target_weight.quantize(WEIGHT_QUANT)),
            "investment_policy": _policy_snapshot(policy),
            "risk_budget": _risk_budget_snapshot(risk_budget),
            "target_stress_loss": str(target_stress_loss.quantize(WEIGHT_QUANT)),
            "target_exposures": target_exposures,
            "positions": snapshot_positions,
        },
    )
    target.positions = [
        TargetPosition(
            instrument=resolved.instrument,
            market=resolved.instrument.market.code,
            symbol=resolved.instrument.symbol,
            currency=resolved.instrument.market.currency,
            industry=(
                resolved.industry_resolution.primary_industry
                if resolved.industry_resolution is not None
                else None
            ),
            industry_classification_scheme=(
                resolved.industry_resolution.scheme
                if resolved.industry_resolution is not None
                else None
            ),
            industry_classification_record_id=(
                resolved.industry_classification.id
                if resolved.industry_classification is not None
                else None
            ),
            industry_exposures=(
                {
                    key: str(value.quantize(WEIGHT_QUANT))
                    for key, value in sorted(resolved.industry_resolution.exposures.items())
                }
                if resolved.industry_resolution is not None
                else {}
            ),
            industry_lookthrough=(
                resolved.industry_resolution.lookthrough
                if resolved.industry_resolution is not None
                else {}
            ),
            target_weight=resolved.allocation.target_weight,
            rationale=(
                resolved.allocation.rationale.strip() if resolved.allocation.rationale else None
            ),
            factor_exposures=[
                TargetPositionFactorExposure(
                    factor_exposure_record=record,
                    factor_code=code,
                    model_code=record.model_code,
                    exposure=record.exposure,
                )
                for code, record in sorted(resolved.factor_exposures.items())
            ],
        )
        for resolved in resolved_allocations
    ]
    db.add(target)
    db.flush()
    return get_target_portfolio(db, user_id=user_id, target_portfolio_id=target.id) or target


def create_multi_strategy_target(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    name: str,
    as_of: date,
    cash_target_weight: Decimal,
    rationale: str | None,
    sleeves: list[StrategySleeve],
) -> TargetPortfolio:
    if len(sleeves) < 2:
        raise TargetPortfolioValidationError("多策略目标至少需要两个资金袖套。")
    if len({sleeve.strategy_version_id for sleeve in sleeves}) != len(sleeves):
        raise TargetPortfolioValidationError("同一策略版本不能重复配置资金袖套。")
    total_sleeve_weight = sum(
        (sleeve.allocation_weight for sleeve in sleeves),
        ZERO,
    )
    if abs(total_sleeve_weight + cash_target_weight - ONE) > WEIGHT_QUANT:
        raise TargetPortfolioValidationError("策略袖套资金权重与现金目标权重之和必须等于 1。")

    resolved_sleeves: list[tuple[StrategySleeve, StrategyVersion, StrategyRun | None]] = []
    aggregated_weights: dict[tuple[str, str], Decimal] = {}
    contribution_inputs: list[dict[str, object]] = []
    for sleeve in sleeves:
        if sleeve.allocation_weight <= ZERO:
            raise TargetPortfolioValidationError("策略袖套资金权重必须大于 0。")
        strategy_version = db.scalar(
            select(StrategyVersion)
            .options(selectinload(StrategyVersion.strategy))
            .where(StrategyVersion.id == sleeve.strategy_version_id)
        )
        if (
            strategy_version is None
            or not strategy_version.is_active
            or not strategy_version.strategy.is_active
        ):
            raise TargetPortfolioValidationError("策略或策略版本不存在或已停用。")
        strategy_run: StrategyRun | None = None
        if sleeve.strategy_run_id is not None:
            strategy_run = db.scalar(
                select(StrategyRun).where(
                    StrategyRun.id == sleeve.strategy_run_id,
                    StrategyRun.strategy_version_id == strategy_version.id,
                )
            )
            if strategy_run is None or strategy_run.status != "completed":
                raise TargetPortfolioValidationError(
                    f"{strategy_version.strategy.code} 的来源运行不存在或尚未完成。"
                )
            if strategy_run.end_date is not None and strategy_run.end_date > as_of:
                raise TargetPortfolioValidationError(
                    f"{strategy_version.strategy.code} 的来源运行晚于目标日。"
                )

        if not sleeve.positions:
            raise TargetPortfolioValidationError("每个策略袖套至少需要一个证券权重。")
        sleeve_position_total = sum(
            (position.instrument_weight for position in sleeve.positions),
            ZERO,
        )
        if abs(sleeve_position_total - ONE) > WEIGHT_QUANT:
            raise TargetPortfolioValidationError(
                f"{strategy_version.strategy.code} 袖套内证券权重之和必须等于 1。"
            )
        sleeve_symbols: set[tuple[str, str]] = set()
        for position in sleeve.positions:
            market = position.market.strip().upper()
            symbol = position.symbol.strip().upper()
            key = (market, symbol)
            if key in sleeve_symbols:
                raise TargetPortfolioValidationError(
                    f"{strategy_version.strategy.code} 袖套包含重复证券：{market}:{symbol}"
                )
            if position.instrument_weight <= ZERO:
                raise TargetPortfolioValidationError("袖套内证券权重必须大于 0。")
            sleeve_symbols.add(key)
            contribution_weight = sleeve.allocation_weight * position.instrument_weight
            aggregated_weights[key] = aggregated_weights.get(key, ZERO) + contribution_weight
            contribution_inputs.append(
                {
                    "market": market,
                    "symbol": symbol,
                    "strategy_version": strategy_version,
                    "strategy_run": strategy_run,
                    "sleeve_weight": sleeve.allocation_weight,
                    "instrument_weight": position.instrument_weight,
                    "contribution_weight": contribution_weight,
                    "rationale": position.rationale,
                }
            )
        resolved_sleeves.append((sleeve, strategy_version, strategy_run))

    composition_snapshot: dict[str, object] = {
        "cash_target_weight": str(cash_target_weight.quantize(WEIGHT_QUANT)),
        "sleeves": [
            {
                "strategy_id": strategy_version.strategy_id,
                "strategy_code": strategy_version.strategy.code,
                "strategy_version_id": strategy_version.id,
                "strategy_version": strategy_version.version,
                "strategy_run_id": strategy_run.id if strategy_run is not None else None,
                "allocation_weight": str(sleeve.allocation_weight.quantize(WEIGHT_QUANT)),
                "positions": [
                    {
                        "market": position.market.strip().upper(),
                        "symbol": position.symbol.strip().upper(),
                        "instrument_weight": str(position.instrument_weight.quantize(WEIGHT_QUANT)),
                        "contribution_weight": str(
                            (sleeve.allocation_weight * position.instrument_weight).quantize(
                                WEIGHT_QUANT
                            )
                        ),
                    }
                    for position in sleeve.positions
                ],
            }
            for sleeve, strategy_version, strategy_run in resolved_sleeves
        ],
        "overlaps": [
            {
                "market": market,
                "symbol": symbol,
                "strategy_count": sum(
                    1
                    for item in contribution_inputs
                    if item["market"] == market and item["symbol"] == symbol
                ),
                "target_weight": str(weight.quantize(WEIGHT_QUANT)),
            }
            for (market, symbol), weight in sorted(aggregated_weights.items())
            if sum(
                1
                for item in contribution_inputs
                if item["market"] == market and item["symbol"] == symbol
            )
            > 1
        ],
    }
    target = create_target_portfolio(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        name=name,
        as_of=as_of,
        source_type="multi_strategy",
        source_id=_canonical_hash(composition_snapshot),
        cash_target_weight=cash_target_weight,
        rationale=rationale,
        allocations=[
            TargetAllocation(
                market=market,
                symbol=symbol,
                target_weight=weight,
                rationale="由多策略资金袖套合并。",
            )
            for (market, symbol), weight in sorted(aggregated_weights.items())
        ],
    )
    positions_by_key = {
        (position.market, position.symbol): position for position in target.positions
    }
    for item in contribution_inputs:
        contribution_version = item["strategy_version"]
        contribution_run = item["strategy_run"]
        if not isinstance(contribution_version, StrategyVersion):
            raise TargetPortfolioValidationError("策略版本证据解析失败。")
        if contribution_run is not None and not isinstance(
            contribution_run,
            StrategyRun,
        ):
            raise TargetPortfolioValidationError("策略运行证据解析失败。")
        market = str(item["market"])
        symbol = str(item["symbol"])
        target_position = positions_by_key[(market, symbol)]
        target.strategy_contributions.append(
            TargetStrategyContribution(
                target_position=target_position,
                strategy_id=contribution_version.strategy_id,
                strategy_version_id=contribution_version.id,
                strategy_run_id=(contribution_run.id if contribution_run is not None else None),
                strategy_code=contribution_version.strategy.code,
                strategy_version=contribution_version.version,
                sleeve_weight=Decimal(str(item["sleeve_weight"])),
                instrument_weight=Decimal(str(item["instrument_weight"])),
                contribution_weight=Decimal(str(item["contribution_weight"])),
                rationale=(
                    str(item["rationale"]).strip() if item["rationale"] is not None else None
                ),
            )
        )
    target.input_snapshot = {
        **target.input_snapshot,
        "strategy_composition": composition_snapshot,
    }
    write_audit(
        db,
        action="rebalance.target_compose",
        entity_type="target_portfolio",
        entity_id=target.id,
        user_id=user_id,
        message="多策略资金袖套已合并为目标组合。",
        details={
            "portfolio_id": portfolio_id,
            "target_version": target.version,
            "source_id": target.source_id,
            "strategy_version_ids": [
                strategy_version.id for _sleeve, strategy_version, _run in resolved_sleeves
            ],
            "overlaps": composition_snapshot["overlaps"],
        },
    )
    db.flush()
    return target


def list_target_portfolios(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[TargetPortfolio]:
    statement = (
        select(TargetPortfolio)
        .options(
            selectinload(TargetPortfolio.positions).selectinload(
                TargetPosition.strategy_contributions
            ),
            selectinload(TargetPortfolio.positions).selectinload(TargetPosition.factor_exposures),
            selectinload(TargetPortfolio.strategy_contributions),
        )
        .where(TargetPortfolio.user_id == user_id)
        .order_by(TargetPortfolio.created_at.desc())
        .limit(limit)
    )
    if portfolio_id is not None:
        statement = statement.where(TargetPortfolio.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def get_target_portfolio(
    db: Session,
    *,
    user_id: str,
    target_portfolio_id: str,
) -> TargetPortfolio | None:
    return db.scalar(
        select(TargetPortfolio)
        .options(
            selectinload(TargetPortfolio.positions).selectinload(TargetPosition.instrument),
            selectinload(TargetPortfolio.positions).selectinload(
                TargetPosition.strategy_contributions
            ),
            selectinload(TargetPortfolio.positions).selectinload(TargetPosition.factor_exposures),
            selectinload(TargetPortfolio.strategy_contributions),
        )
        .where(
            TargetPortfolio.id == target_portfolio_id,
            TargetPortfolio.user_id == user_id,
        )
    )


def calculate_rebalance_proposal(
    db: Session,
    *,
    user_id: str,
    target_portfolio_id: str,
    account_id: str | None,
    account_ids: list[str] | None = None,
    dataset_snapshot_id: str | None = None,
    min_trade_weight: Decimal,
    expires_in_days: int,
    settings: Settings | None = None,
) -> RebalanceProposal:
    target = get_target_portfolio(
        db,
        user_id=user_id,
        target_portfolio_id=target_portfolio_id,
    )
    if target is None:
        raise RebalanceValidationError("未找到目标组合。")
    if target.status != "active":
        raise RebalanceValidationError("目标组合版本已失效，请选择或保存当前活动版本。")
    selected_account_ids = sorted({candidate for candidate in account_ids or [] if candidate})
    if selected_account_ids and account_id is not None and account_id not in selected_account_ids:
        raise RebalanceValidationError("兼容主账户必须包含在所选账户集合中。")
    if not selected_account_ids and account_id is not None:
        selected_account_ids = [account_id]
    if not selected_account_ids:
        raise RebalanceValidationError("至少需要选择一个交易账户。")
    if len(selected_account_ids) > 20:
        raise RebalanceValidationError("单次再平衡最多选择 20 个交易账户。")
    accounts = list(
        db.scalars(
            select(Account)
            .where(
                Account.id.in_(selected_account_ids),
                Account.portfolio_id == target.portfolio_id,
            )
            .order_by(Account.id.asc())
        )
    )
    if len(accounts) != len(selected_account_ids):
        raise RebalanceValidationError("部分交易账户不存在或不属于目标组合。")
    account = next(
        (candidate for candidate in accounts if candidate.id == account_id),
        accounts[0],
    )
    if min_trade_weight < ZERO or min_trade_weight > ONE:
        raise RebalanceValidationError("最小调仓权重必须在 0 到 1 之间。")
    policy = target.investment_policy
    if policy is not None and min_trade_weight < policy.min_trade_weight:
        raise RebalanceValidationError(
            f"最小调仓权重不得低于投资政策下限 {policy.min_trade_weight}。"
        )
    risk_budget = target.risk_budget
    if risk_budget is not None and risk_budget.status != "active":
        raise RebalanceValidationError("风险预算版本已失效，请保存新的目标组合版本。")
    target_exposure_evidence: dict[str, object] | None = None
    if risk_budget is not None and (
        risk_budget.enforce_exposure_limits or risk_budget.enforce_factor_limits
    ):
        target_exposure_evidence = _build_frozen_target_exposure_evidence(
            target=target,
            risk_budget=risk_budget,
        )
        _raise_for_target_exposure_breaches(
            target_exposures=target_exposure_evidence,
            risk_budget=risk_budget,
            error_type=RebalanceValidationError,
        )
        if target.input_snapshot.get("target_exposures") != target_exposure_evidence:
            raise RebalanceValidationError(
                "目标组合的行业、币种或因子暴露与冻结证据不一致，请保存新的目标版本。"
            )

    current_positions = list(
        db.scalars(
            select(Position)
            .where(Position.account_id.in_(selected_account_ids))
            .order_by(Position.account_id, Position.instrument_id, Position.symbol)
        )
    )
    unresolved = [
        position.symbol for position in current_positions if position.instrument_id is None
    ]
    if unresolved:
        raise RebalanceValidationError(
            f"以下持仓缺少永久证券标识，请先修复持仓主数据：{','.join(unresolved)}"
        )
    positions_by_account_instrument = {
        (position.account_id, position.instrument_id): position
        for position in current_positions
        if position.instrument_id is not None
    }
    current_by_instrument: dict[str, AggregatedPosition] = {}
    for position in current_positions:
        if position.instrument_id is None:
            continue
        current = current_by_instrument.get(position.instrument_id)
        current_by_instrument[position.instrument_id] = AggregatedPosition(
            instrument_id=position.instrument_id,
            symbol=position.symbol,
            quantity=(current.quantity if current is not None else ZERO) + position.quantity,
            available_quantity=(current.available_quantity if current is not None else ZERO)
            + position.available_quantity,
            last_price=max(
                current.last_price if current is not None else ZERO,
                position.last_price,
            ),
        )
    target_by_instrument = {position.instrument_id: position for position in target.positions}
    active_order_plans, active_orders, ambiguous_order_plans = _load_open_order_state(
        db,
        portfolio_id=target.portfolio_id,
        account_ids=selected_account_ids,
    )
    reserved_orders = [
        order
        for order in active_orders
        if order.reservation_status == "active"
        and order.reserved_quantity > ZERO
        and order.instrument_id is not None
    ]
    reservation_instrument_ids = {
        order.instrument_id for order in reserved_orders if order.instrument_id is not None
    }
    instrument_ids = sorted(
        set(current_by_instrument) | set(target_by_instrument) | reservation_instrument_ids
    )
    corporate_action_state = freeze_corporate_action_state(
        db,
        portfolio_id=target.portfolio_id,
        account_ids=selected_account_ids,
        as_of=target.as_of,
        instrument_ids=instrument_ids,
    )
    instruments = {
        instrument.id: instrument
        for instrument in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
    }
    if len(instruments) != len(instrument_ids):
        raise RebalanceValidationError("目标组合或持仓引用了不存在的证券主数据。")
    base_currency = target.portfolio.base_currency
    required_currencies = {
        *(candidate.currency for candidate in accounts),
        *(instrument.market.currency for instrument in instruments.values()),
    }
    fx_selections: dict[str, FxRateSelection | None] = {}
    fx_rates: dict[str, Decimal] = {}
    current_time = now_china()
    for currency in sorted(required_currencies):
        try:
            selection = resolve_fx_rate_selection(
                db,
                currency=currency,
                base_currency=base_currency,
                as_of=target.as_of,
                known_at=current_time,
            )
        except FxRateError as exc:
            raise RebalanceValidationError(
                f"{currency}/{base_currency} 缺少可执行再平衡所需的正式 FX 证据：{exc}"
            ) from exc
        fx_selections[currency] = selection
        fx_rates[currency] = selection.current_rate if selection is not None else ONE
    ambiguous_plans_by_instrument: dict[str, list[OrderPlan]] = {}
    for order_plan in ambiguous_order_plans:
        instrument_id = order_plan.instrument_id
        if instrument_id is None:
            instrument_id = next(
                (
                    candidate_id
                    for candidate_id, instrument in instruments.items()
                    if instrument.market.code == order_plan.market
                    and instrument.symbol == order_plan.symbol
                ),
                None,
            )
        if instrument_id is not None:
            ambiguous_plans_by_instrument.setdefault(instrument_id, []).append(order_plan)
    pending_buy_by_instrument: dict[str, Decimal] = {}
    pending_sell_by_instrument: dict[str, Decimal] = {}
    pending_buy_by_account_instrument: dict[tuple[str, str], Decimal] = {}
    pending_sell_by_account_instrument: dict[tuple[str, str], Decimal] = {}
    for order in reserved_orders:
        instrument_id = order.instrument_id
        assert instrument_id is not None
        target_map = (
            pending_buy_by_instrument if order.side == "buy" else pending_sell_by_instrument
        )
        target_map[instrument_id] = target_map.get(instrument_id, ZERO) + order.reserved_quantity
        account_target_map = (
            pending_buy_by_account_instrument
            if order.side == "buy"
            else pending_sell_by_account_instrument
        )
        account_key = (order.account_id, instrument_id)
        account_target_map[account_key] = (
            account_target_map.get(account_key, ZERO) + order.reserved_quantity
        )

    price_by_instrument: dict[str, Decimal] = {}
    liquidity_lookback_days = risk_budget.liquidity_lookback_days if risk_budget is not None else 20
    legacy_bars: list[DailyBarRecord] = []
    for instrument_id in instrument_ids:
        legacy_bars.extend(
            db.scalars(
                select(DailyBarRecord)
                .where(
                    DailyBarRecord.instrument_id == instrument_id,
                    DailyBarRecord.trade_date <= target.as_of,
                )
                .order_by(
                    DailyBarRecord.trade_date.desc(),
                    DailyBarRecord.created_at.desc(),
                )
                .limit(max(2, liquidity_lookback_days))
            )
        )
    legacy_bars_by_instrument = select_trading_price_bars(
        legacy_bars,
        instrument_ids=instrument_ids,
        as_of=target.as_of,
        limit=max(2, liquidity_lookback_days),
    )
    try:
        dataset_reference = resolve_trading_dataset_reference(
            db,
            snapshot_id=dataset_snapshot_id,
            as_of=target.as_of,
            symbols=sorted(instrument.symbol for instrument in instruments.values()),
        )
        if dataset_reference.snapshot_id is not None:
            assert dataset_reference.query_start is not None
            snapshot_bars, snapshot_query_evidence = load_trading_daily_bars_from_snapshot(
                db,
                snapshot_id=dataset_reference.snapshot_id,
                instruments=[
                    TradingInstrumentReference(
                        instrument_id=instrument.id,
                        market=instrument.market.code,
                        symbol=instrument.symbol,
                    )
                    for instrument in instruments.values()
                ],
                start_date=dataset_reference.query_start,
                end_date=target.as_of,
                settings=settings or get_settings(),
            )
            snapshot_bars_by_instrument = select_trading_price_bars(
                snapshot_bars,
                instrument_ids=instrument_ids,
                as_of=target.as_of,
                limit=max(2, liquidity_lookback_days),
            )
            snapshot_hash = trading_price_bars_hash(snapshot_bars_by_instrument)
            legacy_hash = trading_price_bars_hash(legacy_bars_by_instrument)
            if snapshot_hash != legacy_hash:
                raise RebalanceValidationError(
                    "交易 production Snapshot 与兼容日线热投影不一致，已阻断再平衡计算。"
                )
            dataset_query_summary = {
                **dataset_reference.query_summary,
                **snapshot_query_evidence,
                "dual_read_status": "matched",
                "snapshot_rows_sha256": snapshot_hash,
                "legacy_rows_sha256": legacy_hash,
                "lookback_days": liquidity_lookback_days,
            }
            liquidity_bars_by_instrument: dict[str, list[TradingDailyBarLike]] = (
                snapshot_bars_by_instrument
            )
        else:
            dataset_query_summary = {
                **dataset_reference.query_summary,
                "dual_read_status": "legacy_only",
                "lookback_days": liquidity_lookback_days,
            }
            liquidity_bars_by_instrument = legacy_bars_by_instrument
    except TradingDatasetReferenceError as exc:
        raise RebalanceValidationError(str(exc)) from exc
    reference_event_dates = [
        bar.trade_date
        for bars in liquidity_bars_by_instrument.values()
        for bar in bars[:liquidity_lookback_days]
    ]
    reference_event_start = min(reference_event_dates) if reference_event_dates else target.as_of
    try:
        reference_event_evidence = freeze_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.id,
                    market=instrument.market.code,
                    symbol=instrument.symbol,
                )
                for instrument in instruments.values()
            ],
            start_date=reference_event_start,
            end_date=target.as_of,
            known_at_lte=end_of_trade_date(target.as_of),
            settings=settings or get_settings(),
            adjustment_role="evidence_only_raw_trading_policy",
            corporate_action_role="source_evidence_for_execution_ledger",
            failure_context="已阻断再平衡计算",
        )
    except ReferenceEventDatasetError as exc:
        raise RebalanceValidationError(str(exc)) from exc
    dataset_query_summary = {
        **dataset_query_summary,
        **reference_event_evidence,
        "price_adjustment_policy": "raw_price_plus_corporate_action_ledger",
    }
    try:
        market_state_dataset_refs, market_state_evidence_by_instrument = (
            freeze_market_state_dataset_evidence(
                db,
                instruments=list(instruments.values()),
                trade_date=target.as_of,
                checked_at=end_of_trade_date(target.as_of),
                settings=settings or get_settings(),
            )
        )
    except MarketStateDatasetReferenceError as exc:
        raise RebalanceValidationError(str(exc)) from exc
    execution_constraints_by_instrument: dict[str, dict[str, object]] = {}
    execution_warnings_by_instrument: dict[str, list[str]] = {}
    execution_blocks_by_instrument: dict[str, list[str]] = {}
    for instrument_id in instrument_ids:
        instrument = instruments[instrument_id]
        aggregate_position = current_by_instrument.get(instrument_id)
        bars = liquidity_bars_by_instrument[instrument_id]
        liquidity_bars_by_instrument[instrument_id] = bars[:liquidity_lookback_days]
        latest_bar = bars[0] if bars else None
        previous_bar = bars[1] if len(bars) > 1 else None
        warnings: list[str] = []
        blocks: list[str] = []
        if latest_bar is not None and latest_bar.close > ZERO:
            price_by_instrument[instrument_id] = latest_bar.close
            valuation_evidence: dict[str, object] = {
                "source": "daily_close",
                "daily_bar_id": latest_bar.id,
                "provider_id": latest_bar.provider_id,
                "trade_date": latest_bar.trade_date.isoformat(),
                "reference_price": str(latest_bar.close.quantize(MONEY_QUANT)),
            }
            if latest_bar.trade_date < target.as_of:
                warnings.append(
                    f"目标日无当日日线，估值回退到 {latest_bar.trade_date.isoformat()} 收盘价。"
                )
        elif aggregate_position is not None and aggregate_position.last_price > ZERO:
            price_by_instrument[instrument_id] = aggregate_position.last_price
            valuation_evidence = {
                "source": "position_last_price",
                "trade_date": None,
                "reference_price": str(aggregate_position.last_price.quantize(MONEY_QUANT)),
            }
            warnings.append("仅有持仓最新价且缺少正式行情日期，请在执行前复核价格。")
        else:
            valuation_evidence = {
                "source": "missing",
                "trade_date": None,
                "reference_price": str(ZERO.quantize(MONEY_QUANT)),
            }

        market_state_evidence = market_state_evidence_by_instrument[instrument_id]
        frozen_calendar = market_state_evidence["calendar"]
        assert isinstance(frozen_calendar, dict)
        calendar_is_open = frozen_calendar.get("is_open")
        if calendar_is_open is None:
            calendar_evidence: dict[str, object] = {
                "status": "missing",
                "trade_date": target.as_of.isoformat(),
            }
            warnings.append("缺少目标日交易日历证据，执行前必须确认市场是否开市。")
        else:
            calendar_evidence = {
                **frozen_calendar,
                "status": "open" if bool(calendar_is_open) else "closed",
            }
            if not bool(calendar_is_open):
                warnings.append("目标日市场休市，建议只能作为下一开市日计划。")
        frozen_trading_status = market_state_evidence["instrument_trading_status"]
        assert isinstance(frozen_trading_status, dict)
        if frozen_trading_status.get("status") in {"halted", "suspended"}:
            warnings.append("目标日证券处于停牌状态，只能保留为后续复牌候选。")

        applicable_rules = list(
            db.scalars(
                select(MarketRule)
                .where(
                    MarketRule.market_id == instrument.market_id,
                    MarketRule.effective_from <= target.as_of,
                    (MarketRule.effective_to.is_(None)) | (MarketRule.effective_to >= target.as_of),
                    (MarketRule.exchange_id.is_(None))
                    | (MarketRule.exchange_id == instrument.exchange_id),
                )
                .order_by(
                    MarketRule.exchange_id.is_(None),
                    MarketRule.effective_from,
                )
            )
        )
        merged_rules: dict[str, object] = {}
        for rule in applicable_rules:
            merged_rules.update(rule.rules)
        if merged_rules.get("trading_enabled") is False:
            blocks.append("市场规则明确禁止该证券在目标日交易。")

        price_limit_evidence: dict[str, object] | None = None
        price_limit_value = merged_rules.get("price_limit_pct")
        if (
            latest_bar is not None
            and previous_bar is not None
            and latest_bar.trade_date == target.as_of
            and price_limit_value is not None
        ):
            price_limit_pct = Decimal(str(price_limit_value))
            upper_limit = previous_bar.close * (ONE + price_limit_pct)
            lower_limit = previous_bar.close * (ONE - price_limit_pct)
            price_limit_evidence = {
                "price_limit_pct": str(price_limit_pct),
                "previous_close": str(previous_bar.close.quantize(MONEY_QUANT)),
                "upper_limit": str(upper_limit.quantize(MONEY_QUANT)),
                "lower_limit": str(lower_limit.quantize(MONEY_QUANT)),
                "at_upper_limit": latest_bar.close >= upper_limit,
                "at_lower_limit": latest_bar.close <= lower_limit,
            }

        execution_constraints_by_instrument[instrument_id] = {
            "valuation": valuation_evidence,
            "calendar": calendar_evidence,
            "instrument_trading_status": frozen_trading_status,
            "market_rules": [
                {
                    "id": rule.id,
                    "rule_code": rule.rule_code,
                    "effective_from": rule.effective_from.isoformat(),
                    "effective_to": (
                        rule.effective_to.isoformat() if rule.effective_to is not None else None
                    ),
                    "rules": rule.rules,
                }
                for rule in applicable_rules
            ],
            "price_limit": price_limit_evidence,
        }
        execution_warnings_by_instrument[instrument_id] = warnings
        execution_blocks_by_instrument[instrument_id] = blocks

    book_values = {
        instrument_id: (
            current_by_instrument[instrument_id].quantity
            * price_by_instrument.get(instrument_id, ZERO)
            * fx_rates[instruments[instrument_id].market.currency]
        )
        for instrument_id in current_by_instrument
    }
    projected_quantity_by_instrument = {
        instrument_id: (
            (
                current_by_instrument[instrument_id].quantity
                if instrument_id in current_by_instrument
                else ZERO
            )
            + pending_buy_by_instrument.get(instrument_id, ZERO)
            - pending_sell_by_instrument.get(instrument_id, ZERO)
        )
        for instrument_id in instrument_ids
    }
    projected_values = {
        instrument_id: (
            projected_quantity_by_instrument[instrument_id]
            * price_by_instrument.get(instrument_id, ZERO)
            * fx_rates[instruments[instrument_id].market.currency]
        )
        for instrument_id in instrument_ids
    }
    total_cash_balance = sum(
        (candidate.cash_balance * fx_rates[candidate.currency] for candidate in accounts),
        ZERO,
    )
    total_available_cash = sum(
        (candidate.available_cash * fx_rates[candidate.currency] for candidate in accounts),
        ZERO,
    )
    total_equity = total_cash_balance + sum(book_values.values(), ZERO)
    if total_equity <= ZERO:
        raise RebalanceValidationError("账户总权益必须大于 0 才能计算再平衡建议。")
    for instrument_id, instrument in instruments.items():
        currency = instrument.market.currency
        execution_constraints_by_instrument[instrument_id]["fx_valuation"] = _fx_selection_snapshot(
            currency=currency,
            base_currency=base_currency,
            selection=fx_selections[currency],
        )
    portfolio_gate_blocks: list[str] = []
    risk_model_evidence: dict[str, object] | None = None
    if risk_budget is not None and risk_budget.enforce_covariance_risk:
        risk_snapshot = db.scalar(
            select(RiskSnapshot)
            .where(
                RiskSnapshot.user_id == user_id,
                RiskSnapshot.portfolio_id == target.portfolio_id,
                RiskSnapshot.target_portfolio_id == target.id,
                RiskSnapshot.as_of == target.as_of,
                RiskSnapshot.status == "ready",
            )
            .order_by(RiskSnapshot.created_at.desc(), RiskSnapshot.id.desc())
        )
        if risk_snapshot is None:
            portfolio_gate_blocks.append(
                "缺少与当前目标版本绑定的当日可执行协方差风险快照，请先在再平衡工作台生成。"
            )
        else:
            snapshot_account_ids = risk_snapshot.data_lineage.get("account_ids")
            snapshot_cash = risk_snapshot.data_lineage.get("cash")
            snapshot_corporate_action_state = risk_snapshot.data_lineage.get(
                "corporate_action_state"
            )
            snapshot_quantities = {
                str(row.get("instrument_id")): Decimal(str(row.get("quantity", "0")))
                for row in risk_snapshot.holdings
                if row.get("instrument_id") is not None
            }
            expected_quantities = {
                instrument_id: position.quantity
                for instrument_id, position in current_by_instrument.items()
            }
            covered_instrument_ids = set(risk_snapshot.covariance)
            evidence_is_current = (
                snapshot_account_ids == selected_account_ids
                and snapshot_cash is not None
                and Decimal(str(snapshot_cash)).quantize(MONEY_QUANT)
                == total_cash_balance.quantize(MONEY_QUANT)
                and all(
                    snapshot_quantities.get(instrument_id, ZERO) == quantity
                    for instrument_id, quantity in expected_quantities.items()
                )
                and all(
                    expected_quantities.get(instrument_id, ZERO) == quantity
                    for instrument_id, quantity in snapshot_quantities.items()
                    if quantity > ZERO
                )
            )
            if not evidence_is_current:
                portfolio_gate_blocks.append(
                    "协方差风险快照与当前账户现金或持仓不一致，请重新生成风险快照。"
                )
            elif snapshot_corporate_action_state != corporate_action_state:
                portfolio_gate_blocks.append(
                    "协方差风险快照冻结的公司行动事件已变化，请重新生成风险快照。"
                )
            elif not set(instrument_ids).issubset(covered_instrument_ids):
                portfolio_gate_blocks.append(
                    "协方差风险快照未覆盖当前持仓、目标和活动订单涉及的全部证券。"
                )
            else:
                current_weights = {
                    instrument_id: float(projected_values.get(instrument_id, ZERO) / total_equity)
                    for instrument_id in sorted(covered_instrument_ids)
                }
                target_weights = {
                    instrument_id: float(
                        target_by_instrument[instrument_id].target_weight
                        if instrument_id in target_by_instrument
                        else ZERO
                    )
                    for instrument_id in sorted(covered_instrument_ids)
                }
                try:
                    current_risk = project_covariance_risk(
                        covariance=risk_snapshot.covariance,
                        weights=current_weights,
                        total_equity=float(total_equity),
                    )
                    target_risk = project_covariance_risk(
                        covariance=risk_snapshot.covariance,
                        weights=target_weights,
                        total_equity=float(total_equity),
                    )
                except CovarianceRiskError as exc:
                    portfolio_gate_blocks.append(f"协方差风险投影失败：{exc}")
                else:
                    normal_target_var = Decimal(str(target_risk.daily_var_95))
                    target_tail_payload = risk_snapshot.historical_tail_risk.get("target")
                    target_tail_summary: dict[str, object] | None = None
                    historical_target_var: Decimal | None = None
                    if isinstance(target_tail_payload, dict):
                        raw_historical_var = target_tail_payload.get("historical_var_95")
                        if raw_historical_var is not None:
                            historical_target_var = Decimal(str(raw_historical_var))
                            target_tail_summary = {
                                key: target_tail_payload.get(key)
                                for key in (
                                    "model_version",
                                    "observation_count",
                                    "tail_observation_count",
                                    "historical_var_95",
                                    "historical_expected_shortfall_95",
                                    "worst_daily_return",
                                    "worst_daily_loss",
                                    "worst_date",
                                    "maximum_drawdown",
                                    "maximum_drawdown_loss",
                                    "drawdown_peak_date",
                                    "drawdown_trough_date",
                                )
                            }
                    target_forward_payload = risk_snapshot.forward_scenario_risk.get("target")
                    target_forward_summary: dict[str, object] | None = None
                    forward_target_es_ratio: Decimal | None = None
                    if isinstance(target_forward_payload, dict):
                        conservative = target_forward_payload.get("conservative")
                        if isinstance(conservative, dict):
                            raw_forward_es_ratio = conservative.get("expected_shortfall_95_ratio")
                            if raw_forward_es_ratio is not None:
                                forward_target_es_ratio = Decimal(str(raw_forward_es_ratio))
                                target_forward_summary = {
                                    "model_version": target_forward_payload.get("model_version"),
                                    "horizon_days": target_forward_payload.get("horizon_days"),
                                    "total_path_count": target_forward_payload.get(
                                        "total_path_count"
                                    ),
                                    "drift_assumption": target_forward_payload.get(
                                        "drift_assumption"
                                    ),
                                    "return_semantics": target_forward_payload.get(
                                        "return_semantics"
                                    ),
                                    "seed": target_forward_payload.get("seed"),
                                    "conservative": {
                                        key: conservative.get(key)
                                        for key in (
                                            "var_95",
                                            "expected_shortfall_95",
                                            "var_99",
                                            "expected_shortfall_99",
                                            "var_95_ratio",
                                            "expected_shortfall_95_ratio",
                                            "var_99_ratio",
                                            "expected_shortfall_99_ratio",
                                            "probability_of_loss",
                                            "probability_of_loss_over_5_percent",
                                            "probability_of_loss_over_10_percent",
                                            "maximum_drawdown_95",
                                            "maximum_drawdown_99",
                                            "selected_engine_95",
                                            "selected_engine_99",
                                        )
                                    },
                                }
                    effective_target_var = max(
                        normal_target_var,
                        historical_target_var or ZERO,
                    )
                    target_var_ratio = effective_target_var / total_equity
                    risk_model_evidence = {
                        "risk_snapshot_id": risk_snapshot.id,
                        "input_hash": risk_snapshot.input_hash,
                        "model_version": risk_snapshot.model_version,
                        "status": risk_snapshot.status,
                        "as_of": risk_snapshot.as_of.isoformat(),
                        "covered_instrument_ids": sorted(covered_instrument_ids),
                        "corporate_action_state_hash": corporate_action_state["state_hash"],
                        "corporate_action_ledger_event_ids": corporate_action_state[
                            "ledger_event_ids"
                        ],
                        "current": {
                            "annualized_volatility": str(
                                Decimal(str(current_risk.annualized_volatility))
                            ),
                            "daily_var_95": str(Decimal(str(current_risk.daily_var_95))),
                            "daily_expected_shortfall_95": str(
                                Decimal(str(current_risk.daily_expected_shortfall_95))
                            ),
                            "concentration_hhi": str(Decimal(str(current_risk.concentration_hhi))),
                        },
                        "target": {
                            "annualized_volatility": str(
                                Decimal(str(target_risk.annualized_volatility))
                            ),
                            "daily_var_95": str(Decimal(str(target_risk.daily_var_95))),
                            "effective_daily_var_95": str(effective_target_var),
                            "var_gate_method": (
                                "max_normal_and_historical_95"
                                if historical_target_var is not None
                                else "normal_95_legacy_snapshot"
                            ),
                            "daily_var_ratio": str(target_var_ratio),
                            "daily_expected_shortfall_95": str(
                                Decimal(str(target_risk.daily_expected_shortfall_95))
                            ),
                            "concentration_hhi": str(Decimal(str(target_risk.concentration_hhi))),
                        },
                        "target_historical_tail": target_tail_summary,
                        "target_forward_scenarios": target_forward_summary,
                    }
                    if (
                        Decimal(str(target_risk.annualized_volatility))
                        > risk_budget.max_annualized_volatility
                    ):
                        portfolio_gate_blocks.append("目标组合年化波动率超过风险预算上限。")
                    if target_var_ratio > risk_budget.max_daily_var_ratio:
                        portfolio_gate_blocks.append(
                            "目标组合单日 VaR 比例超过风险预算上限；"
                            "新快照按正态与历史模拟两者较大值执行保守门禁。"
                        )
                    if (
                        Decimal(str(target_risk.concentration_hhi))
                        > risk_budget.max_concentration_hhi
                    ):
                        portfolio_gate_blocks.append("目标组合集中度 HHI 超过风险预算上限。")
                    if (
                        forward_target_es_ratio is not None
                        and forward_target_es_ratio > risk_budget.max_portfolio_stress_loss
                    ):
                        portfolio_gate_blocks.append(
                            "目标组合 20 交易日前瞻情景 ES 95% 比例超过"
                            "组合压力损失上限；请降低风险权重或提高现金目标。"
                        )

    if risk_budget is not None:
        for instrument_id in instrument_ids:
            bars = [bar for bar in liquidity_bars_by_instrument[instrument_id] if bar.volume > 0]
            sample_count = len(bars)
            average_daily_volume = (
                sum((Decimal(bar.volume) for bar in bars), ZERO) / Decimal(sample_count)
                if sample_count
                else ZERO
            )
            daily_capacity = average_daily_volume * risk_budget.max_daily_participation
            reference_price = price_by_instrument.get(instrument_id, ZERO)
            target_quantity = (
                total_equity
                * (
                    target_by_instrument[instrument_id].target_weight
                    if instrument_id in target_by_instrument
                    else ZERO
                )
                / reference_price
                if reference_price > ZERO
                else ZERO
            )
            position_quantity = max(
                projected_quantity_by_instrument[instrument_id],
                target_quantity,
            )
            position_exit_days = (
                position_quantity / daily_capacity if daily_capacity > ZERO else None
            )
            execution_constraints_by_instrument[instrument_id]["liquidity"] = {
                "lookback_days": risk_budget.liquidity_lookback_days,
                "sample_count": sample_count,
                "daily_bar_ids": [bar.id for bar in bars],
                "window_start": bars[-1].trade_date.isoformat() if bars else None,
                "window_end": bars[0].trade_date.isoformat() if bars else None,
                "average_daily_volume": str(average_daily_volume),
                "max_daily_participation": str(risk_budget.max_daily_participation),
                "daily_capacity": str(daily_capacity),
                "position_quantity": str(position_quantity),
                "position_exit_days": (
                    str(position_exit_days) if position_exit_days is not None else None
                ),
                "max_position_exit_days": str(risk_budget.max_position_exit_days),
            }
            if not risk_budget.enforce_liquidity:
                continue
            if sample_count < risk_budget.liquidity_lookback_days:
                execution_blocks_by_instrument[instrument_id].append(
                    f"流动性样本仅 {sample_count} 个，少于预算要求的 "
                    f"{risk_budget.liquidity_lookback_days} 个交易日。"
                )
            elif position_exit_days is None:
                execution_blocks_by_instrument[instrument_id].append(
                    "近端成交量为零，无法形成可执行的退出能力。"
                )
            elif position_exit_days > risk_budget.max_position_exit_days:
                execution_blocks_by_instrument[instrument_id].append(
                    f"按 {risk_budget.max_daily_participation:.2%} 成交量参与率估算，"
                    f"持仓退出需 {position_exit_days:.2f} 天，超过 "
                    f"{risk_budget.max_position_exit_days} 天上限。"
                )
    if risk_budget is not None:
        current_stress_loss, _ = calculate_stress_loss(
            [
                (
                    instruments[instrument_id].market.code,
                    value / total_equity,
                )
                for instrument_id, value in projected_values.items()
                if value > ZERO
            ],
            risk_budget.market_shocks,
        )
        target_stress_loss, max_position_stress_contribution = calculate_stress_loss(
            [
                (
                    instruments[position.instrument_id].market.code,
                    position.target_weight,
                )
                for position in target.positions
            ],
            risk_budget.market_shocks,
        )
    else:
        current_stress_loss = ZERO
        target_stress_loss = ZERO
        max_position_stress_contribution = ZERO

    snapshot = {
        "target_portfolio_id": target.id,
        "target_version": target.version,
        "account_id": account.id,
        "account_ids": selected_account_ids,
        "as_of": target.as_of.isoformat(),
        "base_currency": base_currency,
        "money_fields_currency": base_currency,
        "min_trade_weight": str(min_trade_weight.quantize(WEIGHT_QUANT)),
        "investment_policy": _policy_snapshot(policy) if policy is not None else None,
        "risk_budget": (_risk_budget_snapshot(risk_budget) if risk_budget is not None else None),
        "target_exposures": target_exposure_evidence
        or target.input_snapshot.get("target_exposures"),
        "risk_model": risk_model_evidence,
        "daily_bar_dataset": dataset_query_summary,
        "market_state_datasets": market_state_dataset_refs,
        "corporate_action_state": corporate_action_state,
        "portfolio_gate_blocks": portfolio_gate_blocks,
        "stress": {
            "current_stress_loss": str(current_stress_loss.quantize(WEIGHT_QUANT)),
            "target_stress_loss": str(target_stress_loss.quantize(WEIGHT_QUANT)),
            "max_position_stress_contribution": str(
                max_position_stress_contribution.quantize(WEIGHT_QUANT)
            ),
        },
        "cash_balance": str(total_cash_balance.quantize(MONEY_QUANT)),
        "available_cash": str(total_available_cash.quantize(MONEY_QUANT)),
        "fx_valuation": [
            _fx_selection_snapshot(
                currency=currency,
                base_currency=base_currency,
                selection=fx_selections[currency],
            )
            for currency in sorted(required_currencies)
        ],
        "accounts": [
            {
                "account_id": candidate.id,
                "name": candidate.name,
                "currency": candidate.currency,
                "cash_balance": str(candidate.cash_balance.quantize(MONEY_QUANT)),
                "available_cash": str(candidate.available_cash.quantize(MONEY_QUANT)),
                "fx_rate": str(fx_rates[candidate.currency]),
                "cash_balance_base": str(
                    (candidate.cash_balance * fx_rates[candidate.currency]).quantize(MONEY_QUANT)
                ),
                "available_cash_base": str(
                    (candidate.available_cash * fx_rates[candidate.currency]).quantize(MONEY_QUANT)
                ),
            }
            for candidate in accounts
        ],
        "order_state": _open_order_state_snapshot(
            active_order_plans,
            active_orders,
        ),
        "active_order_plans": [
            {
                "id": plan.id,
                "instrument_id": plan.instrument_id,
                "side": plan.side,
                "quantity": str(plan.quantity),
                "status": plan.status,
            }
            for plan in sorted(active_order_plans, key=lambda item: item.id)
        ],
        "ambiguous_order_plan_ids": sorted(plan.id for plan in ambiguous_order_plans),
        "positions": [
            {
                "instrument_id": instrument_id,
                "quantity": str(
                    current_by_instrument[instrument_id].quantity
                    if instrument_id in current_by_instrument
                    else ZERO
                ),
                "available_quantity": str(
                    current_by_instrument[instrument_id].available_quantity
                    if instrument_id in current_by_instrument
                    else ZERO
                ),
                "pending_buy_quantity": str(pending_buy_by_instrument.get(instrument_id, ZERO)),
                "pending_sell_quantity": str(pending_sell_by_instrument.get(instrument_id, ZERO)),
                "projected_quantity": str(projected_quantity_by_instrument[instrument_id]),
                "reference_price": str(price_by_instrument.get(instrument_id, ZERO)),
            }
            for instrument_id in instrument_ids
        ],
        "account_positions": [
            {
                "account_id": candidate.id,
                "instrument_id": instrument_id,
                "quantity": str(
                    positions_by_account_instrument[(candidate.id, instrument_id)].quantity
                    if (candidate.id, instrument_id) in positions_by_account_instrument
                    else ZERO
                ),
                "available_quantity": str(
                    positions_by_account_instrument[
                        (candidate.id, instrument_id)
                    ].available_quantity
                    if (candidate.id, instrument_id) in positions_by_account_instrument
                    else ZERO
                ),
                "pending_buy_quantity": str(
                    pending_buy_by_account_instrument.get(
                        (candidate.id, instrument_id),
                        ZERO,
                    )
                ),
                "pending_sell_quantity": str(
                    pending_sell_by_account_instrument.get(
                        (candidate.id, instrument_id),
                        ZERO,
                    )
                ),
            }
            for candidate in accounts
            for instrument_id in instrument_ids
        ],
        "targets": [
            {
                "instrument_id": position.instrument_id,
                "target_weight": str(position.target_weight.quantize(WEIGHT_QUANT)),
            }
            for position in sorted(
                target.positions,
                key=lambda item: item.instrument_id,
            )
        ],
        "execution_constraints": [
            {
                "instrument_id": instrument_id,
                **execution_constraints_by_instrument[instrument_id],
            }
            for instrument_id in instrument_ids
        ],
    }
    input_hash = _canonical_hash(snapshot)
    existing_proposals = list(
        db.scalars(
            select(RebalanceProposal)
            .options(selectinload(RebalanceProposal.legs))
            .where(
                RebalanceProposal.target_portfolio_id == target.id,
                RebalanceProposal.account_id == account.id,
                RebalanceProposal.input_hash == input_hash,
            )
            .order_by(RebalanceProposal.generation.desc())
        )
    )
    if existing_proposals:
        latest_existing = existing_proposals[0]
        if not _is_expired(latest_existing):
            return latest_existing
        if latest_existing.status not in {"converted", "expired"}:
            latest_existing.status = "expired"
        generation = latest_existing.generation + 1
    else:
        generation = 1

    legs: list[RebalanceLeg] = []
    has_block = bool(portfolio_gate_blocks)
    has_warning = False
    threshold_value = total_equity * min_trade_weight
    cost_profiles = transaction_cost_profile_by_market(
        policy.transaction_costs if policy is not None else []
    )
    for instrument_id in instrument_ids:
        instrument = instruments[instrument_id]
        current = current_by_instrument.get(instrument_id)
        target_position = target_by_instrument.get(instrument_id)
        book_quantity = current.quantity if current is not None else ZERO
        pending_buy_quantity = pending_buy_by_instrument.get(instrument_id, ZERO)
        pending_sell_quantity = pending_sell_by_instrument.get(instrument_id, ZERO)
        current_quantity = projected_quantity_by_instrument[instrument_id]
        available_quantity = current.available_quantity if current is not None else ZERO
        target_weight = target_position.target_weight if target_position is not None else ZERO
        reference_price = price_by_instrument.get(instrument_id, ZERO)
        instrument_currency = instrument.market.currency
        instrument_fx_rate = fx_rates[instrument_currency]
        current_value = current_quantity * reference_price * instrument_fx_rate
        target_value = total_equity * target_weight
        delta_value = target_value - current_value
        current_weight = current_value / total_equity
        side = "buy" if delta_value > ZERO else "sell" if delta_value < ZERO else "hold"
        status = "ready"
        reason: str | None = None
        suggested_quantity = ZERO
        constraint_warnings = execution_warnings_by_instrument[instrument_id]
        constraint_blocks = execution_blocks_by_instrument[instrument_id]
        execution_constraints = {
            **execution_constraints_by_instrument[instrument_id],
            "pending_order_netting": {
                "book_quantity": str(book_quantity.quantize(MONEY_QUANT)),
                "pending_buy_quantity": str(pending_buy_quantity.quantize(MONEY_QUANT)),
                "pending_sell_quantity": str(pending_sell_quantity.quantize(MONEY_QUANT)),
                "projected_quantity": str(current_quantity.quantize(MONEY_QUANT)),
                "reservation_order_ids": sorted(
                    order.id for order in reserved_orders if order.instrument_id == instrument_id
                ),
            },
        }

        instrument_ambiguous_plans = ambiguous_plans_by_instrument.get(
            instrument_id,
            [],
        )
        if portfolio_gate_blocks:
            status = "blocked"
            reason = "；".join(portfolio_gate_blocks)
            has_block = True
        elif ambiguous_order_plans:
            status = "blocked"
            if instrument_ambiguous_plans:
                reason = (
                    f"该证券存在 {len(instrument_ambiguous_plans)} 个尚未形成可靠预占"
                    "的交易计划，请先完成预检查并提交、拒绝或撤销后再重新计算。"
                )
            else:
                reason = (
                    f"组合存在 {len(ambiguous_order_plans)} 个尚未形成可靠预占"
                    "的交易计划，账户现金或可卖数量仍不确定。"
                )
            has_block = True
        elif constraint_blocks:
            status = "blocked"
            reason = "；".join(constraint_blocks)
            has_block = True
        elif reference_price <= ZERO:
            status = "blocked"
            reason = "缺少目标时点可用价格，无法计算订单数量。"
            has_block = True
        elif abs(delta_value) < threshold_value:
            status = "skipped"
            side = "hold"
            reason = "目标差异低于最小调仓阈值。"
        else:
            suggested_quantity = _round_trade_quantity(
                absolute_value=abs(delta_value),
                price=reference_price * instrument_fx_rate,
                lot_size=instrument.lot_size,
            )
            if side == "sell" and target_weight == ZERO:
                suggested_quantity = current_quantity
            if suggested_quantity <= ZERO:
                status = "skipped"
                side = "hold"
                reason = "目标差异不足一个最小交易单位。"
            elif side == "sell" and suggested_quantity > available_quantity:
                suggested_quantity = available_quantity
                status = "warning"
                reason = "受当前可卖数量约束，无法一次到达目标权重。"
                has_warning = True
                if suggested_quantity <= ZERO:
                    status = "blocked"
                    reason = "当前没有可卖数量，无法执行减仓建议。"
                    has_block = True
        if status in {"ready", "warning"} and (
            pending_buy_quantity > ZERO or pending_sell_quantity > ZERO
        ):
            constraint_warnings = [
                *constraint_warnings,
                (
                    "已按活动订单预占净额计算预计持仓："
                    f"待买 {pending_buy_quantity}、待卖 {pending_sell_quantity}；"
                    "成交或撤单后必须重新计算。"
                ),
            ]
        price_limit = execution_constraints.get("price_limit")
        if (
            suggested_quantity > ZERO
            and isinstance(price_limit, dict)
            and (
                (side == "buy" and price_limit.get("at_upper_limit") is True)
                or (side == "sell" and price_limit.get("at_lower_limit") is True)
            )
        ):
            constraint_warnings = [
                *constraint_warnings,
                "参考日价格位于当前方向涨跌停边界，下一交易日成交存在较高不确定性。",
            ]
        if status in {"ready", "warning"} and constraint_warnings:
            status = "warning"
            reason = "；".join(item for item in [reason, *constraint_warnings] if item)
            has_warning = True

        estimated_amount = suggested_quantity * reference_price
        cost_estimate = estimate_transaction_cost(
            side=side,
            quantity=suggested_quantity,
            reference_price=reference_price,
            profile=cost_profiles.get(instrument.market.code),
        )
        legs.append(
            RebalanceLeg(
                account_id=account.id,
                instrument_id=instrument_id,
                instrument=instrument,
                market=instrument.market.code,
                symbol=instrument.symbol,
                currency=instrument_currency,
                fx_rate=instrument_fx_rate,
                side=side,
                status=status,
                current_quantity=current_quantity,
                available_quantity=available_quantity,
                recommended_quantity=suggested_quantity,
                suggested_quantity=suggested_quantity,
                recommendation_status=status,
                recommendation_reason=reason,
                current_weight=current_weight,
                target_weight=target_weight,
                reference_price=reference_price,
                current_value=current_value,
                target_value=target_value,
                delta_value=delta_value,
                estimated_amount=estimated_amount,
                estimated_execution_price=cost_estimate.execution_price,
                estimated_fee=cost_estimate.fee,
                estimated_fee_breakdown=list(cost_estimate.fee_breakdown),
                estimated_slippage=cost_estimate.slippage,
                estimated_net_cash_effect=cost_estimate.net_cash_effect,
                execution_constraints=execution_constraints,
                lot_size=instrument.lot_size,
                reason=reason,
            )
        )

    (
        fx_requirements,
        fx_requirement_blocks,
        virtual_cash_by_account,
    ) = _build_rebalance_fx_requirements(
        db,
        user_id=user_id,
        target=target,
        legs=legs,
        accounts=accounts,
        base_currency=base_currency,
        fx_rates=fx_rates,
    )
    legs, account_allocation_blocks = _allocate_rebalance_legs(
        legs=legs,
        accounts=accounts,
        positions_by_account_instrument=positions_by_account_instrument,
        pending_buy_by_account_instrument=pending_buy_by_account_instrument,
        pending_sell_by_account_instrument=pending_sell_by_account_instrument,
        price_by_instrument=price_by_instrument,
        total_equity=total_equity,
        primary_account_id=account.id,
        cost_profiles=cost_profiles,
        virtual_cash_by_account=virtual_cash_by_account,
    )
    if account_allocation_blocks or fx_requirement_blocks:
        has_block = True

    executable_legs = [leg for leg in legs if leg.status != "blocked"]
    gross_buy = sum(
        (leg.estimated_amount * leg.fx_rate for leg in executable_legs if leg.side == "buy"),
        ZERO,
    )
    gross_sell = sum(
        (leg.estimated_amount * leg.fx_rate for leg in executable_legs if leg.side == "sell"),
        ZERO,
    )
    estimated_fee = sum(
        (leg.estimated_fee * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_slippage = sum(
        (leg.estimated_slippage * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_net_cash_change = sum(
        (leg.estimated_net_cash_effect * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_buy_cash_required = -sum(
        (
            leg.estimated_net_cash_effect * leg.fx_rate
            for leg in executable_legs
            if leg.side == "buy"
        ),
        ZERO,
    )
    estimated_sell_cash_proceeds = sum(
        (
            leg.estimated_net_cash_effect * leg.fx_rate
            for leg in executable_legs
            if leg.side == "sell"
        ),
        ZERO,
    )
    required_cash_reserve = total_equity * target.cash_target_weight
    buy_capacity = max(
        ZERO,
        total_available_cash + estimated_sell_cash_proceeds - required_cash_reserve,
    )
    blocking_reason: str | None = (
        "；".join(
            [
                *portfolio_gate_blocks,
                *fx_requirement_blocks,
                *account_allocation_blocks,
            ]
        )
        if portfolio_gate_blocks or fx_requirement_blocks or account_allocation_blocks
        else (
            f"组合存在 {len(ambiguous_order_plans)} 个尚未形成可靠预占的交易计划，"
            "请先提交、拒绝或撤销后再重新计算。"
            if ambiguous_order_plans
            else None
        )
    )
    if estimated_buy_cash_required > buy_capacity + MONEY_QUANT:
        has_block = True
        blocking_reason = (
            "含费用和滑点的预计买入支出超过可用现金、预计卖出净回款和目标现金储备形成的容量。"
        )
        for leg in legs:
            if leg.side == "buy" and leg.status == "ready":
                leg.status = "blocked"
                leg.reason = blocking_reason

    estimated_turnover = (gross_buy + gross_sell) / (total_equity * Decimal("2"))
    if policy is not None and estimated_turnover > policy.max_turnover:
        has_block = True
        blocking_reason = (
            f"预计换手 {estimated_turnover.quantize(WEIGHT_QUANT)} 超过投资政策上限 "
            f"{policy.max_turnover.quantize(WEIGHT_QUANT)}。"
        )
        for leg in legs:
            if leg.status in {"ready", "warning"}:
                leg.status = "blocked"
                leg.reason = blocking_reason

    for leg in legs:
        leg.recommendation_status = leg.status
        leg.recommendation_reason = leg.reason
    status = "blocked" if has_block else "review" if has_warning else "calculated"
    proposal = RebalanceProposal(
        user_id=user_id,
        portfolio_id=target.portfolio_id,
        account=account,
        account_ids=selected_account_ids,
        target_portfolio=target,
        investment_policy=policy,
        risk_budget=risk_budget,
        dataset_snapshot_id=dataset_reference.snapshot_id,
        dataset_release_id=dataset_reference.release_id,
        dataset_read_mode=dataset_reference.read_mode,
        dataset_query_summary=dataset_query_summary,
        market_state_dataset_refs=market_state_dataset_refs,
        as_of=target.as_of,
        base_currency=base_currency,
        status=status,
        review_version=0,
        generation=generation,
        min_trade_weight=min_trade_weight,
        total_equity=total_equity,
        available_cash=total_available_cash,
        gross_buy_amount=gross_buy,
        gross_sell_amount=gross_sell,
        estimated_fee_amount=estimated_fee,
        estimated_slippage_amount=estimated_slippage,
        estimated_net_cash_change=estimated_net_cash_change,
        current_stress_loss=current_stress_loss,
        target_stress_loss=target_stress_loss,
        max_position_stress_contribution=max_position_stress_contribution,
        estimated_turnover=estimated_turnover,
        blocking_reason=blocking_reason,
        input_hash=input_hash,
        input_snapshot=snapshot,
        expires_at=now_china() + timedelta(days=expires_in_days),
        legs=legs,
        fx_requirements=fx_requirements,
    )
    db.add(proposal)
    db.flush()
    return get_rebalance_proposal(db, user_id=user_id, proposal_id=proposal.id) or proposal


def list_rebalance_proposals(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[RebalanceProposal]:
    statement = (
        select(RebalanceProposal)
        .options(
            selectinload(RebalanceProposal.legs),
            selectinload(RebalanceProposal.adjustments),
            selectinload(RebalanceProposal.fx_requirements),
        )
        .where(RebalanceProposal.user_id == user_id)
        .order_by(RebalanceProposal.created_at.desc())
        .limit(limit)
    )
    if portfolio_id is not None:
        statement = statement.where(RebalanceProposal.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def get_rebalance_proposal(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
) -> RebalanceProposal | None:
    return db.scalar(
        select(RebalanceProposal)
        .options(
            selectinload(RebalanceProposal.legs),
            selectinload(RebalanceProposal.adjustments),
            selectinload(RebalanceProposal.fx_requirements),
        )
        .where(
            RebalanceProposal.id == proposal_id,
            RebalanceProposal.user_id == user_id,
        )
    )


def create_rebalance_fx_conversion_plan(
    db: Session,
    *,
    user_id: str,
    proposal: RebalanceProposal,
    requirement_id: str,
    reason: str,
    idempotency_key: str,
) -> FxConversionCreation:
    if proposal.user_id != user_id:
        raise RebalanceValidationError("未找到该再平衡建议。")
    if _is_expired(proposal):
        proposal.status = "expired"
        raise RebalanceValidationError("再平衡建议已过期，请重新计算。")
    requirement = next(
        (candidate for candidate in proposal.fx_requirements if candidate.id == requirement_id),
        None,
    )
    if requirement is None:
        raise RebalanceValidationError("未找到该再平衡换汇需求。")
    if requirement.status == "settled":
        raise RebalanceValidationError("该换汇需求已经结算，请重新计算再平衡。")
    if requirement.fx_conversion_plan_id is not None:
        existing = requirement.fx_conversion_plan
        if existing is not None and existing.idempotency_key == idempotency_key.strip():
            return FxConversionCreation(plan=existing, created=False)
        raise RebalanceValidationError("该换汇需求已有计划；请先完成或取消现有计划。")

    current_time = now_china()
    try:
        selection = resolve_fx_rate_selection(
            db,
            currency=requirement.source_currency,
            base_currency=requirement.destination_currency,
            as_of=current_time.date(),
            known_at=current_time,
        )
    except FxRateError as exc:
        raise RebalanceValidationError(str(exc)) from exc
    if selection is None:
        raise RebalanceValidationError("再平衡换汇需求的币种方向无效。")
    conservative_rate = estimate_fx_conversion(
        source_currency=requirement.source_currency,
        sell_amount=ONE,
        reference_rate=selection.current_rate,
    ).execution_rate
    sell_amount = (requirement.required_destination_amount / conservative_rate).quantize(
        MONEY_QUANT, rounding=ROUND_UP
    )
    pricing = estimate_fx_conversion(
        source_currency=requirement.source_currency,
        sell_amount=sell_amount,
        reference_rate=selection.current_rate,
    )
    while pricing.destination_credit < requirement.required_destination_amount:
        sell_amount += MONEY_QUANT
        pricing = estimate_fx_conversion(
            source_currency=requirement.source_currency,
            sell_amount=sell_amount,
            reference_rate=selection.current_rate,
        )
    creation = create_fx_conversion_plan(
        db,
        user_id=user_id,
        portfolio_id=proposal.portfolio_id,
        source_account_id=requirement.source_account_id,
        destination_account_id=requirement.destination_account_id,
        sell_amount=sell_amount,
        pricing_date=current_time.date(),
        reason=reason,
        idempotency_key=idempotency_key,
    )
    plan = creation.plan
    if (
        plan.rebalance_fx_requirement_id is not None
        and plan.rebalance_fx_requirement_id != requirement.id
    ):
        raise RebalanceValidationError("该换汇幂等键已绑定其它再平衡需求。")
    plan.rebalance_proposal_id = proposal.id
    plan.rebalance_fx_requirement_id = requirement.id
    requirement.fx_conversion_plan_id = plan.id
    requirement.status = "planned"
    write_audit(
        db,
        action="rebalance.fx_plan_created",
        entity_type="rebalance_fx_requirement",
        entity_id=requirement.id,
        user_id=user_id,
        message="再平衡币种资金缺口已生成显式换汇计划。",
        details={
            "proposal_id": proposal.id,
            "fx_conversion_plan_id": plan.id,
            "source_currency": requirement.source_currency,
            "destination_currency": requirement.destination_currency,
            "required_destination_amount": str(requirement.required_destination_amount),
            "estimated_source_sell_amount": str(sell_amount),
        },
    )
    db.flush()
    db.refresh(plan)
    return FxConversionCreation(plan=plan, created=creation.created)


def adjust_rebalance_proposal(
    db: Session,
    *,
    proposal: RebalanceProposal,
    expected_review_version: int,
    reason: str,
    quantity_updates: list[tuple[str, Decimal]],
) -> RebalanceProposal:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise RebalanceValidationError("调整再平衡建议必须填写原因。")
    if not quantity_updates:
        raise RebalanceValidationError("至少需要提交一个调仓腿的调整数量。")

    db.execute(
        select(RebalanceProposal.id).where(RebalanceProposal.id == proposal.id).with_for_update()
    )
    db.refresh(proposal)
    if proposal.review_version != expected_review_version:
        raise RebalanceValidationError("再平衡建议已被其他操作更新，请刷新后重试。")
    if _is_expired(proposal):
        proposal.status = "expired"
        raise RebalanceValidationError("再平衡建议已过期，请重新计算。")
    if proposal.status not in {"calculated", "review"}:
        raise RebalanceValidationError("当前状态不允许调整再平衡建议。")

    seen_leg_ids: set[str] = set()
    requested_quantities: dict[str, Decimal] = {}
    for leg_id, quantity in quantity_updates:
        if leg_id in seen_leg_ids:
            raise RebalanceValidationError("同一调仓腿不能在一次调整中重复提交。")
        seen_leg_ids.add(leg_id)
        requested_quantities[leg_id] = quantity

    legs_by_id = {leg.id: leg for leg in proposal.legs}
    missing_leg_ids = sorted(set(requested_quantities) - set(legs_by_id))
    if missing_leg_ids:
        raise RebalanceValidationError("调整包含不属于当前建议的调仓腿。")

    next_version = expected_review_version + 1
    changes: list[dict[str, object]] = []
    cost_profiles = _proposal_transaction_cost_profiles(proposal)
    for leg_id, quantity in requested_quantities.items():
        leg = legs_by_id[leg_id]
        if leg.recommendation_status not in {"ready", "warning"}:
            raise RebalanceValidationError(
                f"{leg.market}:{leg.symbol} 不是可执行调仓腿，不能人工调整。"
            )
        if quantity < ZERO:
            raise RebalanceValidationError("调整数量不能小于 0。")
        if quantity > leg.recommended_quantity:
            raise RebalanceValidationError(
                f"{leg.market}:{leg.symbol} 只能下调，不能超过算法原始建议 "
                f"{leg.recommended_quantity}。"
            )
        lot_size = Decimal(max(leg.lot_size, 1))
        if quantity not in {ZERO, leg.recommended_quantity} and quantity % lot_size != ZERO:
            raise RebalanceValidationError(
                f"{leg.market}:{leg.symbol} 调整数量必须是每手 {leg.lot_size} 的整数倍。"
            )
        if quantity == leg.suggested_quantity:
            continue
        before_quantity = leg.suggested_quantity
        before_estimated_amount = leg.estimated_amount
        before_net_cash_effect = leg.estimated_net_cash_effect
        leg.suggested_quantity = quantity
        _refresh_adjusted_leg(
            leg,
            adjustment_version=next_version,
            cost_profile=cost_profiles.get(leg.market),
        )
        changes.append(
            {
                "leg_id": leg.id,
                "instrument_id": leg.instrument_id,
                "market": leg.market,
                "symbol": leg.symbol,
                "side": leg.side,
                "before_quantity": str(before_quantity),
                "after_quantity": str(quantity),
                "recommended_quantity": str(leg.recommended_quantity),
                "before_estimated_amount": str(before_estimated_amount),
                "after_estimated_amount": str(leg.estimated_amount),
                "before_net_cash_effect": str(before_net_cash_effect),
                "after_net_cash_effect": str(leg.estimated_net_cash_effect),
            }
        )
    if not changes:
        raise RebalanceValidationError("调整数量与当前建议一致，无需保存。")

    executable_legs = [
        leg
        for leg in proposal.legs
        if leg.status in {"ready", "warning"} and leg.suggested_quantity > ZERO
    ]
    gross_buy = sum(
        (leg.estimated_amount * leg.fx_rate for leg in executable_legs if leg.side == "buy"),
        ZERO,
    )
    gross_sell = sum(
        (leg.estimated_amount * leg.fx_rate for leg in executable_legs if leg.side == "sell"),
        ZERO,
    )
    estimated_fee = sum(
        (leg.estimated_fee * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_slippage = sum(
        (leg.estimated_slippage * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_net_cash_change = sum(
        (leg.estimated_net_cash_effect * leg.fx_rate for leg in executable_legs),
        ZERO,
    )
    estimated_buy_cash_required = -sum(
        (
            leg.estimated_net_cash_effect * leg.fx_rate
            for leg in executable_legs
            if leg.side == "buy"
        ),
        ZERO,
    )
    estimated_sell_cash_proceeds = sum(
        (
            leg.estimated_net_cash_effect * leg.fx_rate
            for leg in executable_legs
            if leg.side == "sell"
        ),
        ZERO,
    )
    required_cash_reserve = proposal.total_equity * proposal.target_portfolio.cash_target_weight
    buy_capacity = max(
        ZERO,
        proposal.available_cash + estimated_sell_cash_proceeds - required_cash_reserve,
    )
    if estimated_buy_cash_required > buy_capacity + MONEY_QUANT:
        raise RebalanceValidationError(
            "调整后预计买入支出超过可用现金、预计卖出净回款和目标现金储备形成的容量。"
        )

    estimated_turnover = (gross_buy + gross_sell) / (proposal.total_equity * Decimal("2"))
    snapshot_policy = proposal.input_snapshot.get("investment_policy")
    if isinstance(snapshot_policy, dict):
        max_turnover_value = snapshot_policy.get("max_turnover")
        if max_turnover_value is not None and estimated_turnover > Decimal(str(max_turnover_value)):
            raise RebalanceValidationError("调整后预计换手超过建议生成时的投资政策上限。")

    proposal.gross_buy_amount = gross_buy.quantize(MONEY_QUANT)
    proposal.gross_sell_amount = gross_sell.quantize(MONEY_QUANT)
    proposal.estimated_fee_amount = estimated_fee.quantize(MONEY_QUANT)
    proposal.estimated_slippage_amount = estimated_slippage.quantize(MONEY_QUANT)
    proposal.estimated_net_cash_change = estimated_net_cash_change.quantize(MONEY_QUANT)
    proposal.estimated_turnover = estimated_turnover
    proposal.status = (
        "review"
        if any(
            leg.status == "warning" or leg.suggested_quantity != leg.recommended_quantity
            for leg in proposal.legs
        )
        else "calculated"
    )
    proposal.review_version = next_version
    proposal.approval_note = None
    proposal.adjustments.append(
        RebalanceAdjustment(
            version=next_version,
            reason=normalized_reason,
            changes=changes,
            created_by_user_id=proposal.user_id,
        )
    )
    write_audit(
        db,
        action="rebalance.proposal_adjust",
        entity_type="rebalance_proposal",
        entity_id=proposal.id,
        user_id=proposal.user_id,
        message="再平衡建议已人工调整。",
        details={
            "portfolio_id": proposal.portfolio_id,
            "account_id": proposal.account_id,
            "account_ids": proposal.account_ids or [proposal.account_id],
            "review_version": next_version,
            "reason": normalized_reason,
            "changes": changes,
            "gross_buy_amount": str(gross_buy),
            "gross_sell_amount": str(gross_sell),
            "estimated_fee_amount": str(estimated_fee),
            "estimated_slippage_amount": str(estimated_slippage),
            "estimated_net_cash_change": str(estimated_net_cash_change),
            "estimated_turnover": str(estimated_turnover),
        },
    )
    db.flush()
    return proposal


def _proposal_transaction_cost_profiles(
    proposal: RebalanceProposal,
) -> dict[str, dict[str, object]]:
    policy_snapshot = proposal.input_snapshot.get("investment_policy")
    if not isinstance(policy_snapshot, dict):
        return {}
    transaction_costs = policy_snapshot.get("transaction_costs")
    if not isinstance(transaction_costs, list):
        return {}
    normalized_costs = [cost for cost in transaction_costs if isinstance(cost, dict)]
    return transaction_cost_profile_by_market(normalized_costs)


def _refresh_adjusted_leg(
    leg: RebalanceLeg,
    *,
    adjustment_version: int,
    cost_profile: dict[str, object] | None,
) -> None:
    quantity = leg.suggested_quantity
    if quantity == leg.recommended_quantity:
        leg.status = leg.recommendation_status
        leg.reason = leg.recommendation_reason
    elif quantity == ZERO:
        leg.status = "skipped"
        leg.reason = f"人工调整为跳过；详见调整记录 v{adjustment_version}。"
    else:
        leg.status = "warning"
        leg.reason = (
            f"人工由算法建议 {leg.recommended_quantity} 下调为 {quantity}；"
            f"详见调整记录 v{adjustment_version}。"
        )
    leg.estimated_amount = (quantity * leg.reference_price).quantize(MONEY_QUANT)
    cost_estimate = estimate_transaction_cost(
        side=leg.side,
        quantity=quantity,
        reference_price=leg.reference_price,
        profile=cost_profile,
    )
    leg.estimated_execution_price = cost_estimate.execution_price
    leg.estimated_fee = cost_estimate.fee
    leg.estimated_fee_breakdown = list(cost_estimate.fee_breakdown)
    leg.estimated_slippage = cost_estimate.slippage
    leg.estimated_net_cash_effect = cost_estimate.net_cash_effect


def approve_rebalance_proposal(
    db: Session,
    *,
    proposal: RebalanceProposal,
    expected_review_version: int,
    note: str | None,
) -> RebalanceProposal:
    if proposal.fx_requirements:
        raise RebalanceValidationError(
            "该建议包含跨币种资金缺口；完成换汇结算后必须重新计算，不能直接批准旧建议。"
        )
    if proposal.target_portfolio.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("目标组合版本已失效，请重新计算再平衡建议。")
    if proposal.investment_policy is not None and proposal.investment_policy.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("投资政策版本已失效，请重新计算再平衡建议。")
    if proposal.risk_budget is not None and proposal.risk_budget.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("风险预算版本已失效，请重新计算再平衡建议。")
    _validate_corporate_action_state(db, proposal=proposal)
    _validate_proposal_reference_event_evidence(db, proposal=proposal)
    _validate_bound_risk_evidence(db, proposal=proposal)
    if proposal.review_version != expected_review_version:
        raise RebalanceValidationError("再平衡建议已被其他操作更新，请刷新后重试。")
    if _is_expired(proposal):
        proposal.status = "expired"
        raise RebalanceValidationError("再平衡建议已过期，请重新计算。")
    if proposal.status == "blocked":
        raise RebalanceValidationError("存在阻断项的再平衡建议不可批准。")
    if proposal.status not in {"calculated", "review"}:
        raise RebalanceValidationError("当前状态不允许批准再平衡建议。")
    normalized_note = note.strip() if note else None
    if proposal.status == "review" and not normalized_note:
        raise RebalanceValidationError("存在需关注项时必须填写批准说明。")
    approved_at = now_china()
    result = db.execute(
        update(RebalanceProposal)
        .where(
            RebalanceProposal.id == proposal.id,
            RebalanceProposal.review_version == expected_review_version,
            RebalanceProposal.status.in_(("calculated", "review")),
            RebalanceProposal.expires_at > approved_at,
        )
        .values(
            status="approved",
            approval_note=normalized_note,
            review_version=expected_review_version + 1,
            approved_at=approved_at,
            updated_at=approved_at,
        )
        .execution_options(synchronize_session=False)
    )
    if getattr(result, "rowcount", 0) != 1:
        db.expire(proposal)
        raise RebalanceValidationError("再平衡建议已被其他操作更新，请刷新后重试。")
    write_audit(
        db,
        action="rebalance.proposal_approve",
        entity_type="rebalance_proposal",
        entity_id=proposal.id,
        user_id=proposal.user_id,
        message="再平衡建议已人工批准。",
        details={
            "portfolio_id": proposal.portfolio_id,
            "account_id": proposal.account_id,
            "account_ids": proposal.account_ids or [proposal.account_id],
            "target_portfolio_id": proposal.target_portfolio_id,
            "review_version": expected_review_version + 1,
            "approval_note": normalized_note,
        },
    )
    db.flush()
    db.refresh(proposal)
    return proposal


def batch_approve_rebalance_proposals(
    db: Session,
    *,
    user_id: str,
    approvals: list[tuple[str, int, str | None]],
) -> list[RebalanceProposal]:
    if not approvals:
        raise RebalanceValidationError("至少需要选择一条再平衡建议。")
    proposal_ids = [proposal_id for proposal_id, _version, _note in approvals]
    if len(set(proposal_ids)) != len(proposal_ids):
        raise RebalanceValidationError("同一再平衡建议不能在批量审批中重复提交。")

    locked_proposals = list(
        db.scalars(
            select(RebalanceProposal)
            .options(
                selectinload(RebalanceProposal.legs),
                selectinload(RebalanceProposal.adjustments),
            )
            .where(
                RebalanceProposal.user_id == user_id,
                RebalanceProposal.id.in_(proposal_ids),
            )
            .order_by(RebalanceProposal.id)
            .with_for_update()
        )
    )
    proposals_by_id = {proposal.id: proposal for proposal in locked_proposals}
    if len(proposals_by_id) != len(proposal_ids):
        raise RebalanceValidationError("批量审批包含不存在或无权访问的建议。")

    approved: list[RebalanceProposal] = []
    for proposal_id, expected_review_version, note in approvals:
        proposal = proposals_by_id[proposal_id]
        approved.append(
            approve_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=expected_review_version,
                note=note,
            )
        )
    return approved


def reject_rebalance_proposal(
    db: Session,
    *,
    proposal: RebalanceProposal,
    expected_review_version: int,
    reason: str,
) -> RebalanceProposal:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise RebalanceValidationError("拒绝再平衡建议必须填写原因。")
    rejected_at = now_china()
    result = db.execute(
        update(RebalanceProposal)
        .where(
            RebalanceProposal.id == proposal.id,
            RebalanceProposal.review_version == expected_review_version,
            RebalanceProposal.status.in_(("calculated", "review", "blocked", "approved")),
        )
        .values(
            status="rejected",
            rejection_reason=normalized_reason,
            review_version=expected_review_version + 1,
            rejected_at=rejected_at,
            updated_at=rejected_at,
        )
        .execution_options(synchronize_session=False)
    )
    if getattr(result, "rowcount", 0) != 1:
        db.expire(proposal)
        raise RebalanceValidationError("再平衡建议已被其他操作更新，请刷新后重试。")
    write_audit(
        db,
        action="rebalance.proposal_reject",
        entity_type="rebalance_proposal",
        entity_id=proposal.id,
        user_id=proposal.user_id,
        message="再平衡建议已人工拒绝。",
        details={
            "portfolio_id": proposal.portfolio_id,
            "account_id": proposal.account_id,
            "account_ids": proposal.account_ids or [proposal.account_id],
            "review_version": expected_review_version + 1,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(proposal)
    return proposal


def convert_rebalance_to_order_plans(
    db: Session,
    *,
    proposal: RebalanceProposal,
) -> RebalanceProposal:
    if proposal.target_portfolio.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("目标组合版本已失效，请重新计算再平衡建议。")
    if proposal.investment_policy is not None and proposal.investment_policy.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("投资政策版本已失效，请重新计算再平衡建议。")
    if proposal.risk_budget is not None and proposal.risk_budget.status != "active":
        proposal.status = "superseded"
        raise RebalanceValidationError("风险预算版本已失效，请重新计算再平衡建议。")
    _validate_corporate_action_state(db, proposal=proposal)
    _validate_proposal_reference_event_evidence(db, proposal=proposal)
    _validate_bound_risk_evidence(db, proposal=proposal)
    if _is_expired(proposal):
        proposal.status = "expired"
        raise RebalanceValidationError("再平衡建议已过期，请重新计算。")
    if proposal.status != "approved":
        raise RebalanceValidationError("再平衡建议必须先批准，才能生成订单草稿。")

    current_plans, current_orders, _ambiguous_plans = _load_open_order_state(
        db,
        portfolio_id=proposal.portfolio_id,
        account_ids=proposal.account_ids or [proposal.account_id],
    )
    current_order_state = _open_order_state_snapshot(
        current_plans,
        current_orders,
    )
    if current_order_state != proposal.input_snapshot.get("order_state"):
        raise RebalanceValidationError("活动订单或资源预占在批准后发生变化，请重新计算再平衡建议。")

    cost_profiles = _proposal_transaction_cost_profiles(proposal)
    for leg in proposal.legs:
        if leg.status not in {"ready", "warning"} or leg.suggested_quantity <= ZERO:
            continue
        plan = create_order_plan(
            db,
            user_id=proposal.user_id,
            portfolio_id=proposal.portfolio_id,
            planned_account_id=leg.account_id,
            source_type="rebalance_proposal",
            source_id=proposal.id,
            market=leg.market,
            symbol=leg.symbol,
            side=leg.side,
            order_type="limit",
            quantity=leg.suggested_quantity,
            limit_price=leg.reference_price,
            transaction_cost_profile=cost_profiles.get(leg.market, {}),
            ownership_allocation=_target_position_ownership_allocation(
                proposal,
                instrument_id=leg.instrument_id,
            ),
            dataset_snapshot_id=proposal.dataset_snapshot_id,
            dataset_release_id=proposal.dataset_release_id,
            dataset_read_mode=proposal.dataset_read_mode,
            dataset_query_summary=proposal.dataset_query_summary,
            market_state_dataset_refs=proposal.market_state_dataset_refs,
        )
        if plan.instrument_id != leg.instrument_id:
            raise RebalanceValidationError(
                f"证券身份已变化，无法转换调仓建议：{leg.market}:{leg.symbol}"
            )
        leg.order_plan = plan
        leg.status = "converted"
    proposal.status = "converted"
    proposal.converted_at = now_china()
    write_audit(
        db,
        action="rebalance.proposal_convert",
        entity_type="rebalance_proposal",
        entity_id=proposal.id,
        user_id=proposal.user_id,
        message="再平衡建议已转换为订单草稿。",
        details={
            "portfolio_id": proposal.portfolio_id,
            "account_id": proposal.account_id,
            "account_ids": proposal.account_ids or [proposal.account_id],
            "order_plan_ids": [
                leg.order_plan_id for leg in proposal.legs if leg.order_plan_id is not None
            ],
        },
    )
    db.flush()
    return proposal


def _target_position_ownership_allocation(
    proposal: RebalanceProposal,
    *,
    instrument_id: str,
) -> list[dict[str, object]]:
    target_position = next(
        (
            position
            for position in proposal.target_portfolio.positions
            if position.instrument_id == instrument_id
        ),
        None,
    )
    if target_position is None or target_position.target_weight <= ZERO:
        return []
    return [
        {
            "weight": str(contribution.contribution_weight / target_position.target_weight),
            "source_type": "target_strategy_sleeve",
            "source_id": contribution.id,
            "strategy_id": contribution.strategy_id,
            "strategy_version_id": contribution.strategy_version_id,
            "strategy_run_id": contribution.strategy_run_id,
            "strategy_code": contribution.strategy_code,
            "strategy_version": contribution.strategy_version,
        }
        for contribution in target_position.strategy_contributions
        if contribution.contribution_weight > ZERO
    ]


def _round_trade_quantity(
    *,
    absolute_value: Decimal,
    price: Decimal,
    lot_size: int,
) -> Decimal:
    lot = Decimal(max(lot_size, 1))
    raw_lots = absolute_value / price / lot
    nearest_lots = raw_lots.to_integral_value()
    lots = (
        nearest_lots
        if abs(raw_lots - nearest_lots) <= WEIGHT_QUANT
        else raw_lots.to_integral_value(rounding=ROUND_FLOOR)
    )
    return lots * lot


def _build_rebalance_fx_requirements(
    db: Session,
    *,
    user_id: str,
    target: TargetPortfolio,
    legs: list[RebalanceLeg],
    accounts: list[Account],
    base_currency: str,
    fx_rates: dict[str, Decimal],
) -> tuple[
    list[RebalanceFxRequirement],
    list[str],
    dict[str, Decimal],
]:
    cash_by_currency: dict[str, Decimal] = {}
    for account in accounts:
        cash_by_currency[account.currency] = cash_by_currency.get(account.currency, ZERO) + max(
            ZERO, account.available_cash
        )
    buy_required_by_currency: dict[str, Decimal] = {}
    sell_proceeds_by_currency: dict[str, Decimal] = {}
    for leg in legs:
        if leg.status not in {"ready", "warning"} or leg.suggested_quantity <= ZERO:
            continue
        if leg.side == "buy":
            buy_required_by_currency[leg.currency] = (
                buy_required_by_currency.get(leg.currency, ZERO) - leg.estimated_net_cash_effect
            )
        elif leg.side == "sell":
            sell_proceeds_by_currency[leg.currency] = sell_proceeds_by_currency.get(
                leg.currency, ZERO
            ) + max(ZERO, leg.estimated_net_cash_effect)

    requirements: list[RebalanceFxRequirement] = []
    blocks: list[str] = []
    virtual_cash_by_account: dict[str, Decimal] = {}
    remaining_source_cash = {account.id: max(ZERO, account.available_cash) for account in accounts}
    current_time = now_china()
    for destination_currency, buy_required in sorted(buy_required_by_currency.items()):
        available = cash_by_currency.get(
            destination_currency, ZERO
        ) + sell_proceeds_by_currency.get(destination_currency, ZERO)
        shortfall = (buy_required - available).quantize(
            MONEY_QUANT,
            rounding=ROUND_UP,
        )
        if shortfall <= MONEY_QUANT:
            continue
        destination_candidates = [
            account for account in accounts if account.currency == destination_currency
        ]
        if not destination_candidates:
            blocks.append(
                f"{destination_currency} 买入预计缺口 {shortfall}，"
                f"但所选账户中没有 {destination_currency} 现金账户。"
            )
            continue
        destination = max(
            destination_candidates,
            key=lambda candidate: (
                candidate.available_cash,
                candidate.id,
            ),
        )
        source_candidates = [
            account
            for account in accounts
            if account.currency != destination_currency and remaining_source_cash[account.id] > ZERO
        ]
        if not source_candidates:
            blocks.append(
                f"{destination_currency} 买入预计缺口 {shortfall}，"
                "所选账户中没有可作为换汇来源的其它币种现金。"
            )
            continue
        source = max(
            source_candidates,
            key=lambda candidate: (
                candidate.currency == base_currency,
                remaining_source_cash[candidate.id] * fx_rates[candidate.currency],
                candidate.id,
            ),
        )
        try:
            selection = resolve_fx_rate_selection(
                db,
                currency=source.currency,
                base_currency=destination_currency,
                as_of=target.as_of,
                known_at=current_time,
            )
        except FxRateError as exc:
            blocks.append(f"{source.currency}/{destination_currency} 无法形成换汇计划：{exc}")
            continue
        if selection is None:
            continue
        conservative_rate = estimate_fx_conversion(
            source_currency=source.currency,
            sell_amount=ONE,
            reference_rate=selection.current_rate,
        ).execution_rate
        sell_amount = (shortfall / conservative_rate).quantize(
            MONEY_QUANT,
            rounding=ROUND_UP,
        )
        pricing = estimate_fx_conversion(
            source_currency=source.currency,
            sell_amount=sell_amount,
            reference_rate=selection.current_rate,
        )
        while pricing.destination_credit < shortfall:
            sell_amount += MONEY_QUANT
            pricing = estimate_fx_conversion(
                source_currency=source.currency,
                sell_amount=sell_amount,
                reference_rate=selection.current_rate,
            )
        source_cash_sufficient = remaining_source_cash[source.id] >= pricing.source_debit
        remaining_source_cash[source.id] = max(
            ZERO,
            remaining_source_cash[source.id] - pricing.source_debit,
        )
        requirement = RebalanceFxRequirement(
            source_account_id=source.id,
            destination_account_id=destination.id,
            source_currency=source.currency,
            destination_currency=destination_currency,
            required_destination_amount=shortfall,
            estimated_source_sell_amount=sell_amount,
            reference_rate=selection.current_rate,
            fx_rate_record_id=selection.current_record.id,
            status="required",
            evidence={
                "policy": "rebalance-currency-funding-v1",
                "base_currency": base_currency,
                "buy_cash_required": str(buy_required.quantize(MONEY_QUANT)),
                "available_cash_before_fx": str(available.quantize(MONEY_QUANT)),
                "required_destination_amount": str(shortfall),
                "source_available_cash": str(
                    (remaining_source_cash[source.id] + pricing.source_debit).quantize(MONEY_QUANT)
                ),
                "estimated_source_debit": str(pricing.source_debit),
                "estimated_fee_amount": str(pricing.fee_amount),
                "estimated_execution_rate": str(pricing.execution_rate),
                "source_cash_sufficient": source_cash_sufficient,
                "source_account_type": source.account_type,
                "destination_account_type": destination.account_type,
                "fx_selection": _fx_selection_snapshot(
                    currency=source.currency,
                    base_currency=destination_currency,
                    selection=selection,
                ),
            },
        )
        requirements.append(requirement)
        virtual_cash_by_account[destination.id] = (
            virtual_cash_by_account.get(destination.id, ZERO) + pricing.destination_credit
        )
        sufficiency_note = (
            "" if source_cash_sufficient else "；当前来源账户现金不足，需先补充资金或调整目标"
        )
        blocks.append(
            f"{destination_currency} 买入需先完成换汇：预计换入至少 "
            f"{shortfall} {destination_currency}，来源为 "
            f"{source.currency} 账户{sufficiency_note}。完成结算后必须重新计算再平衡。"
        )
    return requirements, blocks, virtual_cash_by_account


def _allocate_rebalance_legs(
    *,
    legs: list[RebalanceLeg],
    accounts: list[Account],
    positions_by_account_instrument: dict[tuple[str, str], Position],
    pending_buy_by_account_instrument: dict[tuple[str, str], Decimal],
    pending_sell_by_account_instrument: dict[tuple[str, str], Decimal],
    price_by_instrument: dict[str, Decimal],
    total_equity: Decimal,
    primary_account_id: str,
    cost_profiles: dict[str, dict[str, object]],
    virtual_cash_by_account: dict[str, Decimal],
) -> tuple[list[RebalanceLeg], list[str]]:
    primary_account = next(account for account in accounts if account.id == primary_account_id)
    projected_quantity: dict[tuple[str, str], Decimal] = {}
    available_quantity: dict[tuple[str, str], Decimal] = {}
    for account in accounts:
        for instrument_id in price_by_instrument:
            key = (account.id, instrument_id)
            position = positions_by_account_instrument.get(key)
            book_quantity = position.quantity if position is not None else ZERO
            projected_quantity[key] = (
                book_quantity
                + pending_buy_by_account_instrument.get(key, ZERO)
                - pending_sell_by_account_instrument.get(key, ZERO)
            )
            available_quantity[key] = position.available_quantity if position is not None else ZERO
    cash_capacity = {
        account.id: (
            max(ZERO, account.available_cash) + virtual_cash_by_account.get(account.id, ZERO)
        )
        for account in accounts
    }
    allocated: list[RebalanceLeg] = []
    blocks: list[str] = []

    for source in legs:
        if source.side != "sell":
            continue
        if source.status not in {"ready", "warning"} or source.suggested_quantity <= ZERO:
            source.account_id = primary_account.id
            source.execution_constraints = {
                **source.execution_constraints,
                "account_allocation": {
                    "account_id": primary_account.id,
                    "mode": "summary",
                },
            }
            allocated.append(source)
            continue
        remaining = source.suggested_quantity
        source_allocations: list[RebalanceLeg] = []
        candidates = sorted(
            [candidate for candidate in accounts if candidate.currency == source.currency],
            key=lambda candidate: (
                available_quantity.get((candidate.id, source.instrument_id), ZERO),
                projected_quantity.get((candidate.id, source.instrument_id), ZERO),
                candidate.id,
            ),
            reverse=True,
        )
        for candidate in candidates:
            key = (candidate.id, source.instrument_id)
            quantity = min(remaining, available_quantity.get(key, ZERO))
            if source.target_weight > ZERO and source.lot_size > 1:
                lot = Decimal(source.lot_size)
                quantity = (quantity / lot).to_integral_value(rounding=ROUND_FLOOR) * lot
            if quantity <= ZERO:
                continue
            leg = _copy_allocated_leg(
                source,
                account_id=candidate.id,
                quantity=quantity,
                current_quantity=projected_quantity.get(key, ZERO),
                available_quantity=available_quantity.get(key, ZERO),
                total_equity=total_equity,
                cost_profile=cost_profiles.get(source.market),
            )
            source_allocations.append(leg)
            cash_capacity[candidate.id] += max(ZERO, leg.estimated_net_cash_effect)
            remaining -= quantity
            if remaining <= ZERO:
                break
        if remaining > ZERO:
            message = (
                f"{source.market}:{source.symbol} 无法在所选账户中分配全部可卖数量，"
                f"仍缺 {remaining}。"
            )
            blocks.append(message)
            if source_allocations:
                for leg in source_allocations:
                    leg.status = "blocked"
                    leg.reason = message
                    leg.recommendation_status = "blocked"
                    leg.recommendation_reason = message
            else:
                source.account_id = primary_account.id
                source.status = "blocked"
                source.reason = message
                source.recommendation_status = "blocked"
                source.recommendation_reason = message
                source_allocations.append(source)
        allocated.extend(source_allocations)

    for source in legs:
        if source.side == "sell":
            continue
        if (
            source.side != "buy"
            or source.status not in {"ready", "warning"}
            or source.suggested_quantity <= ZERO
        ):
            source.account_id = primary_account.id
            source.execution_constraints = {
                **source.execution_constraints,
                "account_allocation": {
                    "account_id": primary_account.id,
                    "mode": "summary",
                },
            }
            allocated.append(source)
            continue

        remaining = source.suggested_quantity
        source_allocations = []
        candidates = sorted(
            [candidate for candidate in accounts if candidate.currency == source.currency],
            key=lambda candidate: (
                projected_quantity.get((candidate.id, source.instrument_id), ZERO) > ZERO,
                cash_capacity[candidate.id],
                candidate.id,
            ),
            reverse=True,
        )
        for candidate in candidates:
            budget = cash_capacity[candidate.id]
            quantity = _maximum_affordable_quantity(
                desired_quantity=remaining,
                budget=budget,
                lot_size=source.lot_size,
                side=source.side,
                reference_price=source.reference_price,
                cost_profile=cost_profiles.get(source.market),
            )
            if quantity <= ZERO:
                continue
            key = (candidate.id, source.instrument_id)
            leg = _copy_allocated_leg(
                source,
                account_id=candidate.id,
                quantity=quantity,
                current_quantity=projected_quantity.get(key, ZERO),
                available_quantity=available_quantity.get(key, ZERO),
                total_equity=total_equity,
                cost_profile=cost_profiles.get(source.market),
            )
            source_allocations.append(leg)
            cash_capacity[candidate.id] -= -leg.estimated_net_cash_effect
            remaining -= quantity
            if remaining <= ZERO:
                break
        if remaining > ZERO:
            message = (
                f"{source.market}:{source.symbol} 无法在所选账户可用现金内分配全部买入资金，"
                f"仍缺 {remaining}。"
            )
            blocks.append(message)
            if source_allocations:
                for leg in source_allocations:
                    leg.status = "blocked"
                    leg.reason = message
                    leg.recommendation_status = "blocked"
                    leg.recommendation_reason = message
            else:
                source.account_id = primary_account.id
                source.status = "blocked"
                source.reason = message
                source.recommendation_status = "blocked"
                source.recommendation_reason = message
                source_allocations.append(source)
        allocated.extend(source_allocations)

    return allocated, blocks


def _maximum_affordable_quantity(
    *,
    desired_quantity: Decimal,
    budget: Decimal,
    lot_size: int,
    side: str,
    reference_price: Decimal,
    cost_profile: dict[str, object] | None,
) -> Decimal:
    if budget <= ZERO or desired_quantity <= ZERO or reference_price <= ZERO:
        return ZERO
    lot = Decimal(max(lot_size, 1))
    quantity = min(
        desired_quantity,
        (budget / reference_price / lot).to_integral_value(rounding=ROUND_FLOOR) * lot,
    )
    while quantity > ZERO:
        estimate = estimate_transaction_cost(
            side=side,
            quantity=quantity,
            reference_price=reference_price,
            profile=cost_profile,
        )
        if -estimate.net_cash_effect <= budget + MONEY_QUANT:
            return quantity
        quantity -= lot
    return ZERO


def _copy_allocated_leg(
    source: RebalanceLeg,
    *,
    account_id: str,
    quantity: Decimal,
    current_quantity: Decimal,
    available_quantity: Decimal,
    total_equity: Decimal,
    cost_profile: dict[str, object] | None,
) -> RebalanceLeg:
    cost_estimate = estimate_transaction_cost(
        side=source.side,
        quantity=quantity,
        reference_price=source.reference_price,
        profile=cost_profile,
    )
    estimated_amount = quantity * source.reference_price
    signed_delta = estimated_amount if source.side == "buy" else -estimated_amount
    current_value = current_quantity * source.reference_price * source.fx_rate
    signed_delta_base = signed_delta * source.fx_rate
    return RebalanceLeg(
        account_id=account_id,
        instrument_id=source.instrument_id,
        instrument=source.instrument,
        market=source.market,
        symbol=source.symbol,
        currency=source.currency,
        fx_rate=source.fx_rate,
        side=source.side,
        status=source.status,
        current_quantity=current_quantity,
        available_quantity=available_quantity,
        recommended_quantity=quantity,
        suggested_quantity=quantity,
        recommendation_status=source.status,
        recommendation_reason=source.reason,
        current_weight=current_value / total_equity,
        target_weight=source.target_weight,
        reference_price=source.reference_price,
        current_value=current_value,
        target_value=current_value + signed_delta_base,
        delta_value=signed_delta_base,
        estimated_amount=estimated_amount,
        estimated_execution_price=cost_estimate.execution_price,
        estimated_fee=cost_estimate.fee,
        estimated_fee_breakdown=list(cost_estimate.fee_breakdown),
        estimated_slippage=cost_estimate.slippage,
        estimated_net_cash_effect=cost_estimate.net_cash_effect,
        execution_constraints={
            **source.execution_constraints,
            "account_allocation": {
                "account_id": account_id,
                "mode": "existing_position_first_then_cash_capacity",
                "portfolio_recommended_quantity": str(source.recommended_quantity),
            },
        },
        lot_size=source.lot_size,
        reason=source.reason,
    )


def _fx_selection_snapshot(
    *,
    currency: str,
    base_currency: str,
    selection: FxRateSelection | None,
) -> dict[str, object]:
    if selection is None:
        return {
            "currency": currency,
            "base_currency": base_currency,
            "current_rate": str(ONE),
            "previous_rate": str(ONE),
            "conversion_method": "identity",
            "provider_code": None,
            "current_record_id": None,
            "previous_record_id": None,
            "current_rate_date": None,
            "previous_rate_date": None,
        }
    return {
        "currency": currency,
        "base_currency": base_currency,
        "current_rate": str(selection.current_rate),
        "previous_rate": str(selection.previous_rate),
        "conversion_method": selection.conversion_method,
        "provider_code": selection.provider_code,
        "current_record_id": selection.current_record.id,
        "previous_record_id": selection.previous_record.id,
        "current_rate_date": selection.current_rate_date.isoformat(),
        "previous_rate_date": selection.previous_rate_date.isoformat(),
        "current_source_hash": selection.current_record.source_hash,
        "previous_source_hash": selection.previous_record.source_hash,
        "max_age_days": selection.max_age_days,
    }


def _canonical_hash(payload: dict[str, object]) -> str:
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _policy_snapshot(policy: InvestmentPolicy) -> dict[str, object]:
    return {
        "id": policy.id,
        "version": policy.version,
        "effective_from": policy.effective_from.isoformat(),
        "allowed_markets": policy.allowed_markets,
        "min_cash_weight": str(policy.min_cash_weight.quantize(WEIGHT_QUANT)),
        "max_cash_weight": str(policy.max_cash_weight.quantize(WEIGHT_QUANT)),
        "max_position_weight": str(policy.max_position_weight.quantize(WEIGHT_QUANT)),
        "max_turnover": str(policy.max_turnover.quantize(WEIGHT_QUANT)),
        "min_trade_weight": str(policy.min_trade_weight.quantize(WEIGHT_QUANT)),
        "transaction_costs": policy.transaction_costs,
    }


def _risk_budget_snapshot(risk_budget: RiskBudget) -> dict[str, object]:
    return {
        "id": risk_budget.id,
        "version": risk_budget.version,
        "effective_from": risk_budget.effective_from.isoformat(),
        "max_portfolio_stress_loss": str(
            risk_budget.max_portfolio_stress_loss.quantize(WEIGHT_QUANT)
        ),
        "max_position_stress_contribution": str(
            risk_budget.max_position_stress_contribution.quantize(WEIGHT_QUANT)
        ),
        "enforce_covariance_risk": risk_budget.enforce_covariance_risk,
        "max_annualized_volatility": str(risk_budget.max_annualized_volatility),
        "max_daily_var_ratio": str(risk_budget.max_daily_var_ratio),
        "max_concentration_hhi": str(risk_budget.max_concentration_hhi),
        "enforce_exposure_limits": risk_budget.enforce_exposure_limits,
        "max_industry_weight": str(risk_budget.max_industry_weight),
        "max_currency_weight": str(risk_budget.max_currency_weight),
        "industry_classification_scheme": risk_budget.industry_classification_scheme,
        "enforce_factor_limits": risk_budget.enforce_factor_limits,
        "factor_model_code": risk_budget.factor_model_code,
        "factor_exposure_max_age_days": risk_budget.factor_exposure_max_age_days,
        "factor_limits": risk_budget.factor_limits,
        "enforce_liquidity": risk_budget.enforce_liquidity,
        "liquidity_lookback_days": risk_budget.liquidity_lookback_days,
        "max_daily_participation": str(risk_budget.max_daily_participation),
        "max_position_exit_days": str(risk_budget.max_position_exit_days),
        "market_shocks": risk_budget.market_shocks,
    }


def _build_target_exposure_evidence(
    *,
    resolved_allocations: list[ResolvedTargetAllocation],
    cash_target_weight: Decimal,
    cash_currency: str,
    risk_budget: RiskBudget,
) -> dict[str, object]:
    return _build_exposure_evidence(
        rows=[
            (
                f"{resolved.instrument.market.code}:{resolved.instrument.symbol}",
                (
                    resolved.industry_resolution.exposures
                    if resolved.industry_resolution is not None
                    else {}
                ),
                resolved.instrument.market.currency,
                resolved.allocation.target_weight,
                (
                    resolved.industry_resolution.classification_record_ids
                    if resolved.industry_resolution is not None
                    else ()
                ),
                resolved.factor_exposures,
                (
                    resolved.industry_resolution.lookthrough
                    if resolved.industry_resolution is not None
                    else {}
                ),
            )
            for resolved in resolved_allocations
        ],
        cash_target_weight=cash_target_weight,
        cash_currency=cash_currency,
        risk_budget=risk_budget,
    )


def _build_frozen_target_exposure_evidence(
    *,
    target: TargetPortfolio,
    risk_budget: RiskBudget,
) -> dict[str, object]:
    return _build_exposure_evidence(
        rows=[
            (
                f"{position.market}:{position.symbol}",
                (
                    {
                        str(key): Decimal(str(value))
                        for key, value in position.industry_exposures.items()
                    }
                    if position.industry_exposures
                    else ({position.industry: ONE} if position.industry is not None else {})
                ),
                position.currency,
                position.target_weight,
                _frozen_classification_record_ids(position),
                {
                    item.factor_code: item.factor_exposure_record
                    for item in position.factor_exposures
                },
                position.industry_lookthrough,
            )
            for position in target.positions
        ],
        cash_target_weight=target.cash_target_weight,
        cash_currency=target.portfolio.base_currency,
        risk_budget=risk_budget,
    )


def _frozen_classification_record_ids(
    position: TargetPosition,
) -> tuple[str, ...]:
    raw_ids = position.industry_lookthrough.get("classification_record_ids", [])
    if isinstance(raw_ids, list):
        normalized = tuple(str(item) for item in raw_ids if str(item))
        if normalized:
            return normalized
    if position.industry_classification_record_id is not None:
        return (position.industry_classification_record_id,)
    return ()


def _build_exposure_evidence(
    *,
    rows: list[
        tuple[
            str,
            dict[str, Decimal],
            str | None,
            Decimal,
            tuple[str, ...],
            dict[str, FactorExposureRecord],
            dict[str, object],
        ]
    ],
    cash_target_weight: Decimal,
    cash_currency: str,
    risk_budget: RiskBudget,
) -> dict[str, object]:
    industry_weights: dict[str, Decimal] = {}
    currency_weights: dict[str, Decimal] = {}
    missing_classifications: list[str] = []
    missing_currencies: list[str] = []
    classification_record_ids: list[str] = []
    lookthrough_evidence: list[dict[str, object]] = []
    factor_weights: dict[str, Decimal] = {}
    factor_record_ids: dict[str, list[str]] = {}
    factor_exposure_as_of: dict[str, list[str]] = {}
    missing_factors: list[str] = []
    required_factors = _factor_limit_codes(risk_budget)
    for (
        instrument_ref,
        industry_exposures,
        currency,
        weight,
        row_classification_record_ids,
        factor_exposures,
        industry_lookthrough,
    ) in rows:
        if not industry_exposures or not row_classification_record_ids:
            missing_classifications.append(instrument_ref)
        else:
            for industry, exposure in industry_exposures.items():
                industry_weights[industry] = (
                    industry_weights.get(industry, ZERO) + weight * exposure
                )
            classification_record_ids.extend(row_classification_record_ids)
            if industry_lookthrough:
                lookthrough_evidence.append(
                    {
                        "instrument": instrument_ref,
                        **industry_lookthrough,
                    }
                )
        if currency is None:
            missing_currencies.append(instrument_ref)
        else:
            normalized_currency = currency.strip().upper()
            currency_weights[normalized_currency] = (
                currency_weights.get(normalized_currency, ZERO) + weight
            )
        for factor_code in required_factors:
            record = factor_exposures.get(factor_code)
            if record is None:
                missing_factors.append(f"{instrument_ref}:{factor_code}")
                continue
            factor_weights[factor_code] = (
                factor_weights.get(factor_code, ZERO) + weight * record.exposure
            )
            factor_record_ids.setdefault(factor_code, []).append(record.id)
            factor_exposure_as_of.setdefault(factor_code, []).append(record.as_of.isoformat())
    normalized_cash_currency = cash_currency.strip().upper()
    currency_weights[normalized_cash_currency] = (
        currency_weights.get(normalized_cash_currency, ZERO) + cash_target_weight
    )
    return {
        "model_version": "target-exposure-gates-v3",
        "industry_classification_scheme": risk_budget.industry_classification_scheme,
        "industry_classification_level": 1,
        "industry_weights": {
            key: str(value.quantize(WEIGHT_QUANT))
            for key, value in sorted(industry_weights.items())
        },
        "currency_weights": {
            key: str(value.quantize(WEIGHT_QUANT))
            for key, value in sorted(currency_weights.items())
        },
        "cash_currency_assumption": normalized_cash_currency,
        "cash_target_weight": str(cash_target_weight.quantize(WEIGHT_QUANT)),
        "classification_record_ids": sorted(set(classification_record_ids)),
        "industry_lookthrough_evidence": lookthrough_evidence,
        "missing_classifications": sorted(missing_classifications),
        "missing_currencies": sorted(missing_currencies),
        "factor_model_code": risk_budget.factor_model_code,
        "factor_weights": {
            key: str(value.quantize(WEIGHT_QUANT)) for key, value in sorted(factor_weights.items())
        },
        "factor_record_ids": {
            key: sorted(value) for key, value in sorted(factor_record_ids.items())
        },
        "factor_exposure_as_of": {
            key: sorted(value) for key, value in sorted(factor_exposure_as_of.items())
        },
        "missing_factors": sorted(missing_factors),
    }


def _raise_for_target_exposure_breaches(
    *,
    target_exposures: dict[str, object],
    risk_budget: RiskBudget,
    error_type: type[TargetPortfolioValidationError] | type[RebalanceValidationError],
) -> None:
    if risk_budget.enforce_exposure_limits:
        missing_classifications = target_exposures.get("missing_classifications")
        if isinstance(missing_classifications, list) and missing_classifications:
            raise error_type(
                "行业暴露门禁缺少正式分类："
                f"{','.join(str(item) for item in missing_classifications)}。"
            )
        missing_currencies = target_exposures.get("missing_currencies")
        if isinstance(missing_currencies, list) and missing_currencies:
            raise error_type(
                f"币种暴露门禁缺少市场币种：{','.join(str(item) for item in missing_currencies)}。"
            )
        industry_weights = target_exposures.get("industry_weights")
        if isinstance(industry_weights, dict):
            for industry, raw_weight in industry_weights.items():
                weight = Decimal(str(raw_weight))
                if weight > risk_budget.max_industry_weight:
                    raise error_type(
                        f"行业“{industry}”目标权重 {weight} 超过风险预算上限 "
                        f"{risk_budget.max_industry_weight}。"
                    )
        currency_weights = target_exposures.get("currency_weights")
        if isinstance(currency_weights, dict):
            for currency, raw_weight in currency_weights.items():
                weight = Decimal(str(raw_weight))
                if weight > risk_budget.max_currency_weight:
                    raise error_type(
                        f"币种 {currency} 目标权重 {weight} 超过风险预算上限 "
                        f"{risk_budget.max_currency_weight}。"
                    )
    if risk_budget.enforce_factor_limits:
        missing_factors = target_exposures.get("missing_factors")
        if isinstance(missing_factors, list) and missing_factors:
            raise error_type(
                f"因子暴露门禁缺少冻结载荷：{','.join(str(item) for item in missing_factors)}。"
            )
        factor_weights = target_exposures.get("factor_weights")
        if not isinstance(factor_weights, dict):
            raise error_type("因子暴露门禁缺少组合因子暴露。")
        for limit in risk_budget.factor_limits:
            factor_code = str(limit.get("factor_code", ""))
            if factor_code not in factor_weights:
                raise error_type(f"因子暴露门禁缺少 {factor_code} 的组合暴露。")
            exposure = Decimal(str(factor_weights[factor_code]))
            minimum = limit.get("minimum")
            maximum = limit.get("maximum")
            if minimum is not None and exposure < Decimal(str(minimum)):
                raise error_type(
                    f"因子 {factor_code} 目标暴露 {exposure} 低于风险预算下限 {minimum}。"
                )
            if maximum is not None and exposure > Decimal(str(maximum)):
                raise error_type(
                    f"因子 {factor_code} 目标暴露 {exposure} 超过风险预算上限 {maximum}。"
                )


def _factor_limit_codes(risk_budget: RiskBudget) -> list[str]:
    return sorted(
        {
            str(item.get("factor_code", "")).strip().lower()
            for item in risk_budget.factor_limits
            if str(item.get("factor_code", "")).strip()
        }
    )


def _validate_corporate_action_state(
    db: Session,
    *,
    proposal: RebalanceProposal,
) -> None:
    selected_account_ids = sorted(proposal.account_ids or [proposal.account_id])
    frozen_state = proposal.input_snapshot.get("corporate_action_state")
    covered_instrument_ids = (
        frozen_state.get("covered_instrument_ids", []) if isinstance(frozen_state, dict) else []
    )
    current_state = freeze_corporate_action_state(
        db,
        portfolio_id=proposal.portfolio_id,
        account_ids=selected_account_ids,
        as_of=proposal.as_of,
        instrument_ids=[
            str(instrument_id)
            for instrument_id in covered_instrument_ids
            if isinstance(instrument_id, str)
        ],
    )
    if frozen_state != current_state:
        raise RebalanceValidationError(
            "公司行动权益、账本事件或券商结算状态已变化，请重新生成风险快照和再平衡建议。"
        )


def _validate_proposal_reference_event_evidence(
    db: Session,
    *,
    proposal: RebalanceProposal,
) -> None:
    evidence = proposal.dataset_query_summary
    if "adjustment_factor_dataset" not in evidence and "corporate_action_dataset" not in evidence:
        return
    factor_evidence = evidence.get("adjustment_factor_dataset")
    frozen_instrument_ids = (
        factor_evidence.get("instrument_ids", []) if isinstance(factor_evidence, dict) else []
    )
    instruments = list(
        db.scalars(
            select(Instrument).where(
                Instrument.id.in_(
                    [
                        str(instrument_id)
                        for instrument_id in frozen_instrument_ids
                        if isinstance(instrument_id, str)
                    ]
                )
            )
        )
    )
    try:
        validate_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.id,
                    market=instrument.market.code,
                    symbol=instrument.symbol,
                )
                for instrument in instruments
            ],
            evidence=evidence,
            settings=get_settings(),
            require_production=False,
            failure_context="请重新计算再平衡建议",
        )
    except ReferenceEventDatasetError as exc:
        raise RebalanceValidationError(str(exc)) from exc


def _validate_bound_risk_evidence(
    db: Session,
    *,
    proposal: RebalanceProposal,
) -> None:
    risk_budget = proposal.risk_budget
    if risk_budget is None or not risk_budget.enforce_covariance_risk:
        return
    evidence = proposal.input_snapshot.get("risk_model")
    if not isinstance(evidence, dict):
        raise RebalanceValidationError("建议缺少已冻结的协方差风险证据，请重新计算。")
    snapshot_id = evidence.get("risk_snapshot_id")
    if not isinstance(snapshot_id, str):
        raise RebalanceValidationError("建议绑定的协方差风险快照无效，请重新计算。")
    latest_snapshot = db.scalar(
        select(RiskSnapshot)
        .where(
            RiskSnapshot.user_id == proposal.user_id,
            RiskSnapshot.portfolio_id == proposal.portfolio_id,
            RiskSnapshot.target_portfolio_id == proposal.target_portfolio_id,
            RiskSnapshot.as_of == proposal.as_of,
            RiskSnapshot.status == "ready",
        )
        .order_by(RiskSnapshot.created_at.desc(), RiskSnapshot.id.desc())
    )
    if latest_snapshot is None or latest_snapshot.id != snapshot_id:
        raise RebalanceValidationError("目标组合的最新可执行风险快照已变化，请重新计算再平衡建议。")
    if latest_snapshot.data_lineage.get("corporate_action_state") != proposal.input_snapshot.get(
        "corporate_action_state"
    ):
        raise RebalanceValidationError("风险快照与再平衡建议冻结的公司行动事件不一致，请重新计算。")
    selected_account_ids = sorted(proposal.account_ids or [proposal.account_id])
    account_ids = latest_snapshot.data_lineage.get("account_ids")
    snapshot_cash = latest_snapshot.data_lineage.get("cash")
    accounts = list(
        db.scalars(
            select(Account)
            .where(
                Account.id.in_(selected_account_ids),
                Account.portfolio_id == proposal.portfolio_id,
            )
            .order_by(Account.id.asc())
        )
    )
    current_cash = sum((account.cash_balance for account in accounts), ZERO)
    if (
        len(accounts) != len(selected_account_ids)
        or account_ids != selected_account_ids
        or snapshot_cash is None
        or Decimal(str(snapshot_cash)) != current_cash
    ):
        raise RebalanceValidationError(
            "所选账户集合或账户现金与风险快照不一致，请重新生成风险快照和建议。"
        )
    current_quantities: dict[str, Decimal] = {}
    for position in db.scalars(
        select(Position).where(
            Position.account_id.in_(selected_account_ids),
            Position.quantity > ZERO,
        )
    ):
        if position.instrument_id is not None:
            current_quantities[position.instrument_id] = (
                current_quantities.get(position.instrument_id, ZERO) + position.quantity
            )
    snapshot_quantities = {
        str(row.get("instrument_id")): Decimal(str(row.get("quantity", "0")))
        for row in latest_snapshot.holdings
        if row.get("instrument_id") is not None
    }
    if any(
        snapshot_quantities.get(instrument_id, ZERO) != quantity
        for instrument_id, quantity in current_quantities.items()
    ) or any(
        current_quantities.get(instrument_id, ZERO) != quantity
        for instrument_id, quantity in snapshot_quantities.items()
        if quantity > ZERO
    ):
        raise RebalanceValidationError("所选账户持仓与风险快照不一致，请重新生成风险快照和建议。")


def _is_expired(proposal: RebalanceProposal) -> bool:
    return ensure_china_timezone(proposal.expires_at) <= now_china()
