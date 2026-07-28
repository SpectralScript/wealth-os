from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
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
    TradingDatasetReferenceError,
    TradingInstrumentReference,
    load_trading_daily_bars_from_snapshot,
    resolve_trading_dataset_reference,
    select_trading_price_bars,
    trading_price_bars_hash,
)
from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.models import (
    Account,
    CashMovement,
    DailyBarRecord,
    DataQualityIssue,
    DatasetRelease,
    DatasetSnapshot,
    Instrument,
    InvestmentPolicy,
    Order,
    OrderPlan,
    Position,
    Trade,
)
from app.orders.broker import (
    BrokerAdapter,
    BrokerCancelRequest,
    BrokerOrderRequest,
    SimulatedFillAdapter,
)
from app.orders.paper import PaperBrokerAdapter
from app.orders.simulated import SimulatedBrokerAdapter
from app.orders.state_machine import transition_order, transition_order_plan
from app.services.auth import write_audit
from app.services.broker_safety import check_broker_submit_safety
from app.services.market import get_instrument_by_market_symbol
from app.services.market_execution import MarketSubmissionDecision, check_market_submission_state
from app.services.portfolio import get_portfolio, record_cash_movement, validate_cash_movement
from app.services.position_lots import (
    apply_trade_to_lot_ledger,
    normalize_ownership_allocation,
    remaining_lot_cost_basis,
    resolve_signal_ownership_allocation,
)
from app.services.risk import execute_risk_check
from app.services.transaction_costs import (
    DEFAULT_TRANSACTION_COSTS,
    estimate_transaction_cost,
    transaction_cost_model_version,
    transaction_cost_profile_by_market,
)

MONEY_QUANT = Decimal("0.0001")
ZERO = Decimal("0")


class OrderApprovalError(ValueError):
    """Raised when an order plan cannot enter manual approval."""


class OrderPlanValidationError(ValueError):
    """Raised when an order plan draft has unsupported or incomplete input."""


class MarketSubmissionBlocked(OrderApprovalError):
    def __init__(self, decision: MarketSubmissionDecision) -> None:
        super().__init__("订单提交被最新市场状态阻断。")
        self.decision = decision


def write_market_submission_block_audits(
    db: Session,
    *,
    order_plan: OrderPlan,
    decision: MarketSubmissionDecision,
) -> None:
    write_audit(
        db,
        action="orders.market_state_check",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单提交被市场状态复核阻断。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "status": decision.status,
            "rule_codes": decision.rule_codes,
            "evidence": decision.evidence,
        },
    )
    write_audit(
        db,
        action="orders.submit_blocked",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单提交被最新市场状态阻断。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "reason": "market_state",
            "rule_codes": decision.rule_codes,
            "evidence": decision.evidence,
        },
    )
    db.flush()


def _validate_order_plan_input(
    *,
    side: str,
    order_type: str,
    quantity: Decimal,
    limit_price: Decimal | None,
) -> None:
    if side not in {"buy", "sell"}:
        raise OrderPlanValidationError("交易方向仅支持买入或卖出。")
    if order_type != "limit":
        raise OrderPlanValidationError("当前交易前检查仅支持限价单。")
    if quantity <= Decimal("0"):
        raise OrderPlanValidationError("交易数量必须大于 0。")
    if limit_price is None:
        raise OrderPlanValidationError("限价单需要填写限价。")
    if limit_price <= Decimal("0"):
        raise OrderPlanValidationError("限价必须大于 0。")


def _normalize_order_identifier(value: str) -> str:
    return value.strip().upper()


def _resolve_order_instrument(db: Session, *, market: str, symbol: str) -> Instrument:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=market,
        symbol=symbol,
    )
    if instrument is None:
        raise OrderPlanValidationError(
            "未找到当前有效的证券主数据，请先同步证券主数据并核对市场与证券代码。"
        )
    return instrument


def _ensure_order_plan_instrument_identity(db: Session, order_plan: OrderPlan) -> None:
    if order_plan.instrument_id is not None:
        return
    instrument = _resolve_order_instrument(
        db,
        market=order_plan.market,
        symbol=order_plan.symbol,
    )
    order_plan.instrument = instrument


def _ensure_order_instrument_identity(db: Session, order: Order) -> None:
    if order.instrument_id is not None:
        return
    _ensure_order_plan_instrument_identity(db, order.order_plan)
    order.instrument_id = order.order_plan.instrument_id
    if order.instrument_id is None:
        raise OrderPlanValidationError("订单缺少永久证券标识，无法继续执行。")


def _find_plan_position(
    db: Session,
    *,
    account_id: str,
    order_plan: OrderPlan,
    for_update: bool = False,
) -> Position | None:
    if order_plan.instrument_id is not None:
        stmt = select(Position).where(
            Position.account_id == account_id,
            Position.instrument_id == order_plan.instrument_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        position = db.scalar(stmt)
        if position is not None:
            return position
    stmt = select(Position).where(
        Position.account_id == account_id,
        Position.instrument_id.is_(None),
        Position.market == order_plan.market,
        Position.symbol == order_plan.symbol,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def reserve_order_resources(
    db: Session,
    *,
    order_plan: OrderPlan,
    account: Account,
) -> tuple[Decimal, Decimal]:
    """在订单被执行系统接受时原子预占现金或可卖数量。"""
    if order_plan.limit_price is None:
        raise OrderPlanValidationError("限价单缺少价格，无法计算资金预占。")
    locked_account = db.scalar(select(Account).where(Account.id == account.id).with_for_update())
    if locked_account is None:
        raise ValueError("未找到组合账户。")

    reserved_cash = ZERO
    reserved_quantity = order_plan.quantity
    if order_plan.side == "buy":
        reserved_cash = max(
            -order_plan.estimated_net_cash_effect,
            order_plan.estimated_amount,
        ).quantize(MONEY_QUANT)
        if reserved_cash > locked_account.available_cash:
            raise OrderApprovalError("订单预计金额超过账户扣除其他活动订单预占后的可用现金。")
        locked_account.available_cash -= reserved_cash
    else:
        position = _find_plan_position(
            db,
            account_id=locked_account.id,
            order_plan=order_plan,
            for_update=True,
        )
        if position is None:
            raise OrderApprovalError("未找到可用于卖出预占的持仓。")
        if order_plan.quantity > position.available_quantity:
            raise OrderApprovalError("订单数量超过扣除其他活动订单预占后的可卖数量。")
        position.available_quantity -= order_plan.quantity
    return reserved_cash, reserved_quantity


def release_order_reservation(db: Session, *, order: Order) -> None:
    """释放活动预占；成交入账前先释放，再按真实成交事实扣减。"""
    if order.reservation_status != "active":
        return
    account = db.scalar(select(Account).where(Account.id == order.account_id).with_for_update())
    if account is None:
        raise ValueError("未找到订单账户，无法释放预占。")
    if order.reserved_cash > ZERO:
        account.available_cash += order.reserved_cash
    if order.side == "sell" and order.reserved_quantity > ZERO:
        position = find_order_position(db, order=order, for_update=True)
        if position is None:
            raise ValueError("未找到订单持仓，无法释放可卖数量预占。")
        position.available_quantity += order.reserved_quantity
    order.reserved_cash = ZERO
    order.reserved_quantity = ZERO
    order.reservation_status = "released"
    order.reservation_released_at = now_china()


def consume_order_reservation(
    db: Session,
    *,
    order: Order,
    trade: Trade,
    is_final_fill: bool,
) -> None:
    """仅释放本次成交消耗的预占，未成交部分继续保持锁定。"""
    if order.reservation_status != "active":
        raise ValueError("订单缺少活动资源预占，无法安全处理成交。")
    account = db.scalar(select(Account).where(Account.id == order.account_id).with_for_update())
    if account is None:
        raise ValueError("未找到订单账户，无法更新成交预占。")

    if order.side == "buy":
        release_cash = (
            order.reserved_cash
            if is_final_fill
            else min(order.reserved_cash, max(-trade.net_cash_effect, ZERO))
        )
        account.available_cash += release_cash
        order.reserved_cash -= release_cash
    else:
        position = find_order_position(db, order=order, for_update=True)
        if position is None:
            raise ValueError("未找到订单持仓，无法更新可卖数量预占。")
        position.available_quantity += trade.quantity

    order.reserved_quantity = max(
        ZERO,
        order.reserved_quantity - trade.quantity,
    )
    if is_final_fill:
        if order.reserved_cash > ZERO:
            account.available_cash += order.reserved_cash
        order.reserved_cash = ZERO
        order.reserved_quantity = ZERO
        order.reservation_status = "released"
        order.reservation_released_at = now_china()


def create_order_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    planned_account_id: str | None = None,
    source_type: str,
    source_id: str | None,
    market: str,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    limit_price: Decimal | None,
    transaction_cost_profile: dict[str, object] | None = None,
    ownership_allocation: list[dict[str, object]] | None = None,
    dataset_snapshot_id: str | None = None,
    dataset_release_id: str | None = None,
    dataset_read_mode: str = "legacy_hot_projection",
    dataset_query_summary: dict[str, object] | None = None,
    market_state_dataset_refs: dict[str, object] | None = None,
) -> OrderPlan:
    _validate_order_plan_input(
        side=side,
        order_type=order_type,
        quantity=quantity,
        limit_price=limit_price,
    )
    assert limit_price is not None
    normalized_market = _normalize_order_identifier(market)
    normalized_symbol = _normalize_order_identifier(symbol)
    if not normalized_market or not normalized_symbol:
        raise OrderPlanValidationError("市场和证券代码不能为空。")
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    if planned_account_id is not None:
        planned_account = db.scalar(
            select(Account).where(
                Account.id == planned_account_id,
                Account.portfolio_id == portfolio_id,
            )
        )
        if planned_account is None:
            raise OrderPlanValidationError("订单草稿指定的计划账户不属于当前组合。")
    instrument = _resolve_order_instrument(
        db,
        market=normalized_market,
        symbol=normalized_symbol,
    )
    resolved_ownership_allocation = (
        normalize_ownership_allocation(ownership_allocation)
        if ownership_allocation is not None
        else resolve_signal_ownership_allocation(
            db,
            source_type=source_type,
            source_id=source_id,
            market=instrument.market.code,
            symbol=instrument.symbol,
        )
    )
    cost_profile = (
        dict(transaction_cost_profile)
        if transaction_cost_profile is not None
        else _resolve_order_transaction_cost_profile(
            db,
            portfolio_id=portfolio_id,
            market=instrument.market.code,
        )
    )
    cost_estimate = estimate_transaction_cost(
        side=side,
        quantity=quantity,
        reference_price=limit_price,
        profile=cost_profile,
    )
    estimated_amount = (limit_price * quantity).quantize(MONEY_QUANT)
    estimated_gross_amount = (cost_estimate.execution_price * quantity).quantize(MONEY_QUANT)
    order_plan = OrderPlan(
        user_id=user_id,
        portfolio=portfolio,
        planned_account_id=planned_account_id,
        source_type=source_type,
        source_id=source_id,
        instrument=instrument,
        dataset_snapshot_id=dataset_snapshot_id,
        dataset_release_id=dataset_release_id,
        dataset_read_mode=dataset_read_mode,
        dataset_query_summary=dict(dataset_query_summary or {}),
        market_state_dataset_refs=dict(market_state_dataset_refs or {}),
        market=instrument.market.code,
        symbol=instrument.symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        limit_price=limit_price,
        estimated_amount=estimated_amount,
        cost_model_version=transaction_cost_model_version(cost_profile),
        cost_profile=cost_profile,
        ownership_allocation=resolved_ownership_allocation,
        estimated_execution_price=cost_estimate.execution_price,
        estimated_gross_amount=estimated_gross_amount,
        estimated_commission=cost_estimate.commission,
        estimated_tax=cost_estimate.tax,
        estimated_fee=cost_estimate.fee,
        estimated_fee_breakdown=list(cost_estimate.fee_breakdown),
        estimated_slippage=cost_estimate.slippage,
        estimated_net_cash_effect=cost_estimate.net_cash_effect,
        status="draft",
        risk_status="PENDING",
    )
    db.add(order_plan)
    db.flush()
    db.refresh(order_plan)
    return order_plan


def _resolve_order_transaction_cost_profile(
    db: Session,
    *,
    portfolio_id: str,
    market: str,
) -> dict[str, object]:
    policy = db.scalar(
        select(InvestmentPolicy)
        .where(
            InvestmentPolicy.portfolio_id == portfolio_id,
            InvestmentPolicy.status == "active",
            InvestmentPolicy.effective_from <= now_china().date(),
        )
        .order_by(
            InvestmentPolicy.version.desc(),
            InvestmentPolicy.created_at.desc(),
        )
        .limit(1)
    )
    profiles = transaction_cost_profile_by_market(
        policy.transaction_costs if policy is not None else DEFAULT_TRANSACTION_COSTS
    )
    return dict(profiles.get(market.upper(), {}))


def list_order_plans(
    db: Session,
    *,
    user_id: str,
    limit: int = 50,
    offset: int = 0,
) -> list[OrderPlan]:
    return list(
        db.scalars(
            select(OrderPlan)
            .where(OrderPlan.user_id == user_id)
            .order_by(OrderPlan.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_orders(
    db: Session,
    *,
    user_id: str,
    limit: int = 50,
    offset: int = 0,
) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_trades(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Trade]:
    stmt = (
        select(Trade)
        .options(selectinload(Trade.order).selectinload(Order.order_plan))
        .where(Trade.user_id == user_id)
    )
    if trade_id:
        stmt = stmt.where(Trade.id == trade_id)
    return list(db.scalars(stmt.order_by(Trade.traded_at.desc()).offset(offset).limit(limit)))


def run_order_plan_risk_check(
    db: Session,
    *,
    order_plan: OrderPlan,
    trade_date: date,
    check_type: str = "cash_check",
    dataset_snapshot_id: str | None = None,
    settings: Settings | None = None,
) -> object:
    if order_plan.limit_price is None:
        raise ValueError("限价单需要价格才能执行风控。")
    reference_event_start = _bind_order_plan_trading_dataset(
        db,
        order_plan=order_plan,
        trade_date=trade_date,
        dataset_snapshot_id=dataset_snapshot_id,
        settings=settings or get_settings(),
    )
    _bind_order_plan_reference_event_datasets(
        db,
        order_plan=order_plan,
        start_date=reference_event_start,
        trade_date=trade_date,
        settings=settings or get_settings(),
    )
    _bind_order_plan_market_state_datasets(
        db,
        order_plan=order_plan,
        trade_date=trade_date,
        settings=settings or get_settings(),
    )
    result = execute_risk_check(
        db,
        portfolio=order_plan.portfolio,
        check_type=check_type,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=int(order_plan.quantity),
        price=order_plan.limit_price,
        trade_date=trade_date,
    )
    order_plan.risk_status = result.status
    order_plan.risk_result = result
    if result.status in {"PASS", "WARN"} and order_plan.status == "draft":
        order_plan.status = transition_order_plan(order_plan.status, "risk_checked")
    db.flush()
    db.refresh(order_plan)
    return result


def _bind_order_plan_trading_dataset(
    db: Session,
    *,
    order_plan: OrderPlan,
    trade_date: date,
    dataset_snapshot_id: str | None,
    settings: Settings,
) -> date:
    if (
        order_plan.dataset_snapshot_id is not None
        and dataset_snapshot_id is not None
        and order_plan.dataset_snapshot_id != dataset_snapshot_id
    ):
        raise OrderPlanValidationError(
            "订单草稿已冻结交易 Snapshot，不能在风控检查时切换数据版本。"
        )
    instrument = order_plan.instrument
    if instrument is None or order_plan.instrument_id is None:
        raise OrderPlanValidationError("订单草稿缺少永久证券标识，无法冻结交易数据。")
    selected_snapshot_id = order_plan.dataset_snapshot_id or dataset_snapshot_id
    try:
        reference = resolve_trading_dataset_reference(
            db,
            snapshot_id=selected_snapshot_id,
            as_of=trade_date,
            symbols=[instrument.symbol],
        )
        legacy_bars = list(
            db.scalars(
                select(DailyBarRecord)
                .where(
                    DailyBarRecord.instrument_id == instrument.id,
                    DailyBarRecord.trade_date <= trade_date,
                )
                .order_by(
                    DailyBarRecord.trade_date.desc(),
                    DailyBarRecord.created_at.desc(),
                )
                .limit(2)
            )
        )
        legacy_selected = select_trading_price_bars(
            legacy_bars,
            instrument_ids=[instrument.id],
            as_of=trade_date,
            limit=2,
        )
        if reference.snapshot_id is not None:
            assert reference.query_start is not None
            snapshot_bars, query_evidence = load_trading_daily_bars_from_snapshot(
                db,
                snapshot_id=reference.snapshot_id,
                instruments=[
                    TradingInstrumentReference(
                        instrument_id=instrument.id,
                        market=instrument.market.code,
                        symbol=instrument.symbol,
                    )
                ],
                start_date=reference.query_start,
                end_date=trade_date,
                settings=settings,
            )
            snapshot_selected = select_trading_price_bars(
                snapshot_bars,
                instrument_ids=[instrument.id],
                as_of=trade_date,
                limit=2,
            )
            snapshot_hash = trading_price_bars_hash(snapshot_selected)
            legacy_hash = trading_price_bars_hash(legacy_selected)
            if snapshot_hash != legacy_hash:
                raise OrderPlanValidationError(
                    "交易 production Snapshot 与兼容日线热投影不一致，已阻断订单风控。"
                )
            query_summary: dict[str, object] = {
                **reference.query_summary,
                **query_evidence,
                "dual_read_status": "matched",
                "snapshot_rows_sha256": snapshot_hash,
                "legacy_rows_sha256": legacy_hash,
                "lookback_days": 2,
            }
            selected_for_window = snapshot_selected
        else:
            query_summary = {
                **reference.query_summary,
                "dual_read_status": "legacy_only",
                "lookback_days": 2,
            }
            selected_for_window = legacy_selected
    except TradingDatasetReferenceError as exc:
        raise OrderPlanValidationError(str(exc)) from exc
    order_plan.dataset_snapshot_id = reference.snapshot_id
    order_plan.dataset_release_id = reference.release_id
    order_plan.dataset_read_mode = reference.read_mode
    order_plan.dataset_query_summary = query_summary
    selected_dates = [bar.trade_date for bars in selected_for_window.values() for bar in bars]
    return min(selected_dates) if selected_dates else trade_date


def _bind_order_plan_reference_event_datasets(
    db: Session,
    *,
    order_plan: OrderPlan,
    start_date: date,
    trade_date: date,
    settings: Settings,
) -> None:
    instrument = order_plan.instrument
    if instrument is None:
        raise OrderPlanValidationError("订单草稿缺少证券主数据，无法冻结参考事件数据。")
    current_time = now_china()
    known_at_lte = (
        current_time if current_time.date() == trade_date else end_of_trade_date(trade_date)
    )
    try:
        evidence = freeze_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.id,
                    market=instrument.market.code,
                    symbol=instrument.symbol,
                )
            ],
            start_date=start_date,
            end_date=trade_date,
            known_at_lte=known_at_lte,
            settings=settings,
            adjustment_role="evidence_only_raw_trading_policy",
            corporate_action_role="source_evidence_for_execution_ledger",
            failure_context="已阻断订单风控",
        )
    except ReferenceEventDatasetError as exc:
        raise OrderPlanValidationError(str(exc)) from exc
    order_plan.dataset_query_summary = {
        **order_plan.dataset_query_summary,
        **evidence,
        "price_adjustment_policy": "raw_price_plus_corporate_action_ledger",
    }


def _bind_order_plan_market_state_datasets(
    db: Session,
    *,
    order_plan: OrderPlan,
    trade_date: date,
    settings: Settings,
) -> None:
    instrument = order_plan.instrument
    if instrument is None:
        raise OrderPlanValidationError("订单草稿缺少证券主数据，无法冻结市场状态数据。")
    current_time = now_china()
    try:
        references, evidence_by_instrument = freeze_market_state_dataset_evidence(
            db,
            instruments=[instrument],
            trade_date=trade_date,
            checked_at=(
                current_time if current_time.date() == trade_date else end_of_trade_date(trade_date)
            ),
            settings=settings,
        )
    except MarketStateDatasetReferenceError as exc:
        raise OrderPlanValidationError(str(exc)) from exc
    order_plan.market_state_dataset_refs = {
        **references,
        "evidence": evidence_by_instrument[instrument.id],
    }


def approve_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    warn_reason: str | None = None,
    broker_type: str = "simulated",
    environment: str = "sandbox",
    settings: Settings | None = None,
) -> OrderPlan:
    normalized_warn_reason = warn_reason.strip() if warn_reason is not None else None
    _ensure_order_plan_instrument_identity(db, order_plan)
    if order_plan.risk_status == "BLOCK":
        raise OrderApprovalError("BLOCK 风控结果不允许批准订单草稿。")
    if order_plan.risk_status == "WARN" and not normalized_warn_reason:
        raise OrderApprovalError("WARN 风控结果批准前必须填写说明。")
    if order_plan.risk_status not in {"PASS", "WARN"}:
        raise OrderApprovalError("订单草稿必须先通过风控检查。")
    data_quality_issues = _list_open_data_quality_issues_for_plan(db, order_plan=order_plan)
    if data_quality_issues:
        _write_data_quality_block_audit(
            db,
            order_plan=order_plan,
            action="orders.plan_approve_blocked",
            message="交易计划批准被数据质量问题阻断。",
            data_quality_issues=data_quality_issues,
        )
        raise OrderApprovalError("交易计划批准被数据质量问题阻断。")

    decision = check_broker_submit_safety(
        db,
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        broker_type=broker_type,
        environment=environment,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=order_plan.quantity,
        price=order_plan.limit_price,
        settings=settings,
    )
    if decision.status == "BLOCK":
        raise OrderApprovalError("交易计划批准被交易安全门阻断。")
    _validate_order_plan_production_dataset(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        checked_on=now_china().date(),
    )
    _validate_order_plan_production_market_state(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        checked_at=now_china(),
        settings=settings or get_settings(),
    )
    _validate_order_plan_reference_event_datasets(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        settings=settings or get_settings(),
    )

    order_plan.status = transition_order_plan(order_plan.status, "approved")
    order_plan.warn_reason = normalized_warn_reason
    order_plan.approved_at = now_china()
    write_audit(
        db,
        action="orders.plan_approve",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单草稿已人工批准。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "instrument_id": order_plan.instrument_id,
            "risk_status": order_plan.risk_status,
            "warn_reason": normalized_warn_reason,
        },
    )
    db.flush()
    db.refresh(order_plan)
    return order_plan


def _list_open_data_quality_issues_for_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
) -> list[DataQualityIssue]:
    return list(
        db.scalars(
            select(DataQualityIssue)
            .where(
                DataQualityIssue.status == "OPEN",
                or_(
                    DataQualityIssue.market == order_plan.market,
                    DataQualityIssue.market.is_(None),
                ),
                or_(
                    DataQualityIssue.symbol == order_plan.symbol,
                    DataQualityIssue.symbol.is_(None),
                ),
            )
            .order_by(DataQualityIssue.created_at.desc(), DataQualityIssue.id.asc())
            .limit(20)
        )
    )


def _write_data_quality_block_audit(
    db: Session,
    *,
    order_plan: OrderPlan,
    action: str,
    message: str,
    data_quality_issues: list[DataQualityIssue],
    details: dict[str, object] | None = None,
) -> None:
    write_audit(
        db,
        action=action,
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message=message,
        details={
            "portfolio_id": order_plan.portfolio_id,
            "reason": "data_quality_issue",
            "issue_ids": [issue.id for issue in data_quality_issues],
            "issue_types": sorted({issue.issue_type for issue in data_quality_issues}),
            **(details or {}),
        },
    )
    db.flush()


def reject_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    reason: str,
) -> OrderPlan:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise OrderPlanValidationError("拒绝原因不能为空。")

    order_plan.status = transition_order_plan(order_plan.status, "rejected")
    order_plan.rejected_at = now_china()
    write_audit(
        db,
        action="orders.plan_reject",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单草稿已拒绝。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(order_plan)
    return order_plan


def submit_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    account_id: str,
    idempotency_key: str,
    broker_type: str = "simulated",
    environment: str = "sandbox",
    adapter: BrokerAdapter | None = None,
    settings: Settings | None = None,
) -> Order:
    normalized_idempotency_key = idempotency_key.strip()
    if not normalized_idempotency_key:
        raise OrderApprovalError("订单提交幂等键不能为空。")

    existing_order = db.scalar(
        select(Order).where(
            Order.user_id == order_plan.user_id,
            Order.idempotency_key == normalized_idempotency_key,
        )
    )
    if existing_order is not None:
        return existing_order
    _ensure_order_plan_instrument_identity(db, order_plan)
    if order_plan.status != "approved":
        raise OrderApprovalError("订单草稿必须先批准才能提交。")
    instrument_id = order_plan.instrument_id
    if instrument_id is None:
        raise OrderPlanValidationError("订单草稿缺少永久证券标识，无法继续执行。")
    instrument = order_plan.instrument
    if instrument is None:
        raise OrderPlanValidationError("订单草稿缺少证券主数据关系，无法复核市场状态。")
    checked_at = now_china()
    market_decision = check_market_submission_state(
        db,
        instrument=instrument,
        checked_at=checked_at,
        strict_execution=environment == "production" and broker_type != "simulated",
    )
    if market_decision.status == "BLOCK":
        write_market_submission_block_audits(
            db,
            order_plan=order_plan,
            decision=market_decision,
        )
        raise MarketSubmissionBlocked(market_decision)
    write_audit(
        db,
        action="orders.market_state_check",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单提交时市场状态复核通过。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "status": market_decision.status,
            "rule_codes": market_decision.rule_codes,
            "evidence": market_decision.evidence,
        },
    )
    account = db.get(Account, account_id)
    if account is None or account.portfolio_id != order_plan.portfolio_id:
        raise ValueError("未找到组合账户。")
    if order_plan.planned_account_id is not None and order_plan.planned_account_id != account.id:
        raise OrderApprovalError("订单草稿已冻结计划账户，不能改投其他账户。")
    client_order_id = f"{broker_type}-{normalized_idempotency_key}"

    data_quality_issues = _list_open_data_quality_issues_for_plan(db, order_plan=order_plan)
    if data_quality_issues:
        _write_data_quality_block_audit(
            db,
            order_plan=order_plan,
            action="orders.submit_blocked",
            message="订单提交被数据质量问题阻断。",
            data_quality_issues=data_quality_issues,
            details={
                "broker_type": broker_type,
                "environment": environment,
                "idempotency_key": normalized_idempotency_key,
            },
        )
        raise OrderApprovalError("订单提交被数据质量问题阻断。")

    decision = check_broker_submit_safety(
        db,
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        broker_type=broker_type,
        environment=environment,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=order_plan.quantity,
        price=order_plan.limit_price,
        settings=settings,
        account_id=account.id,
        order_plan=order_plan,
        manual_confirmation=True,
        enforce_live_admission=True,
    )
    if decision.status == "BLOCK":
        write_audit(
            db,
            action="orders.submit_blocked",
            entity_type="order_plan",
            entity_id=order_plan.id,
            user_id=order_plan.user_id,
            message="订单提交被券商安全门阻断。",
            details={
                "portfolio_id": order_plan.portfolio_id,
                "broker_type": broker_type,
                "environment": environment,
                "idempotency_key": normalized_idempotency_key,
                "rule_codes": decision.rule_codes,
                "evidence": decision.evidence,
            },
        )
        db.flush()
        raise OrderApprovalError("订单提交被券商安全门阻断。")
    _validate_order_plan_production_dataset(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        checked_on=checked_at.date(),
    )
    _validate_order_plan_production_market_state(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        checked_at=checked_at,
        settings=settings or get_settings(),
    )
    _validate_order_plan_reference_event_datasets(
        db,
        order_plan=order_plan,
        strict_execution=environment == "production" and broker_type != "simulated",
        settings=settings or get_settings(),
    )

    reserved_cash, reserved_quantity = reserve_order_resources(
        db,
        order_plan=order_plan,
        account=account,
    )

    broker_result = None
    if broker_type != "simulated":
        active_adapter = adapter or _default_broker_adapter(broker_type, environment)
        broker_result = active_adapter.submit_order(
            BrokerOrderRequest(
                user_id=order_plan.user_id,
                portfolio_id=order_plan.portfolio_id,
                account_id=account.id,
                order_id=order_plan.id,
                broker_type=broker_type,
                environment=environment,
                client_order_id=client_order_id,
                instrument_id=instrument_id,
                market=order_plan.market,
                symbol=order_plan.symbol,
                side=order_plan.side,
                order_type=order_plan.order_type,
                quantity=order_plan.quantity,
                limit_price=order_plan.limit_price,
                currency=account.currency,
            )
        )
        if broker_result.status != "accepted":
            raise OrderApprovalError("券商适配器未接受订单提交。")

    order_plan.status = transition_order_plan(order_plan.status, "submitted")
    order_plan.submitted_at = now_china()
    order = Order(
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        account=account,
        order_plan=order_plan,
        broker_type=broker_type,
        environment=environment,
        client_order_id=client_order_id,
        idempotency_key=normalized_idempotency_key,
        broker_order_id=(broker_result.broker_order_id if broker_result is not None else None),
        broker_status=(broker_result.status if broker_result is not None else "submitted"),
        instrument_id=instrument_id,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        order_type=order_plan.order_type,
        quantity=order_plan.quantity,
        filled_quantity=ZERO,
        remaining_quantity=order_plan.quantity,
        average_fill_price=ZERO,
        limit_price=order_plan.limit_price,
        status="pending_submit",
        reserved_cash=reserved_cash,
        reserved_quantity=reserved_quantity,
        reservation_status="active",
        reserved_at=now_china(),
        submission_market_snapshot={
            "status": market_decision.status,
            "rule_codes": market_decision.rule_codes,
            "dataset_snapshot_id": order_plan.dataset_snapshot_id,
            "dataset_release_id": order_plan.dataset_release_id,
            "dataset_read_mode": order_plan.dataset_read_mode,
            "dataset_query_summary": order_plan.dataset_query_summary,
            "market_state_dataset_refs": order_plan.market_state_dataset_refs,
            **market_decision.evidence,
        },
        submission_checked_at=checked_at,
    )
    order.status = transition_order(order.status, "submitted")
    order.submitted_at = order_plan.submitted_at
    db.add(order)
    db.flush()
    write_audit(
        db,
        action="orders.submit",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="订单已提交至券商适配器。",
        details={
            "order_plan_id": order_plan.id,
            "portfolio_id": order_plan.portfolio_id,
            "instrument_id": order.instrument_id,
            "broker_type": broker_type,
            "environment": environment,
            "broker_order_id": order.broker_order_id,
            "broker_status": order.broker_status,
            "idempotency_key": normalized_idempotency_key,
            "reserved_cash": str(order.reserved_cash),
            "reserved_quantity": str(order.reserved_quantity),
        },
    )
    db.flush()
    db.refresh(order)
    return order


def _validate_order_plan_production_dataset(
    db: Session,
    *,
    order_plan: OrderPlan,
    strict_execution: bool,
    checked_on: date,
) -> None:
    if not strict_execution:
        return
    if (
        order_plan.dataset_read_mode != "dataset_snapshot"
        or order_plan.dataset_snapshot_id is None
        or order_plan.dataset_release_id is None
    ):
        raise OrderApprovalError("production 订单必须先通过绑定 production Snapshot 的风控检查。")
    snapshot = db.get(DatasetSnapshot, order_plan.dataset_snapshot_id)
    release = db.get(DatasetRelease, order_plan.dataset_release_id)
    if (
        snapshot is None
        or release is None
        or release.alias != "production"
        or release.product_code != "cn_a_daily_bars"
        or release.snapshot_id != snapshot.id
        or snapshot.status != "ready"
        or snapshot.quality_status != "passed"
    ):
        raise OrderApprovalError("订单冻结的 production Snapshot 引用已失效。")
    as_of = order_plan.dataset_query_summary.get("as_of")
    if as_of != checked_on.isoformat():
        raise OrderApprovalError(
            "订单冻结的 production Snapshot 不属于当前提交日期，请重新执行风控检查。"
        )


def _validate_order_plan_production_market_state(
    db: Session,
    *,
    order_plan: OrderPlan,
    strict_execution: bool,
    checked_at: datetime,
    settings: Settings,
) -> None:
    if not strict_execution:
        return
    instrument = order_plan.instrument
    if instrument is None:
        raise OrderApprovalError("订单缺少证券主数据，无法验证市场状态 Snapshot。")
    refs = order_plan.market_state_dataset_refs
    expected_ids: dict[str, tuple[str, str]] = {}
    checked_on = checked_at.date()
    for product_code in ("cn_a_trade_calendar", "cn_a_trading_statuses"):
        raw_reference = refs.get(product_code)
        if not isinstance(raw_reference, dict):
            raise OrderApprovalError(
                "production 订单必须先通过绑定市场状态 production Snapshot 的风控检查。"
            )
        snapshot_id = raw_reference.get("snapshot_id")
        release_id = raw_reference.get("release_id")
        read_mode = raw_reference.get("read_mode")
        query_summary = raw_reference.get("query_summary")
        if (
            not isinstance(snapshot_id, str)
            or not isinstance(release_id, str)
            or read_mode != "dataset_snapshot"
            or not isinstance(query_summary, dict)
            or query_summary.get("trade_date") != checked_on.isoformat()
        ):
            raise OrderApprovalError("订单冻结的市场状态 production Snapshot 引用不完整。")
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        release = db.get(DatasetRelease, release_id)
        if (
            snapshot is None
            or release is None
            or release.alias != "production"
            or release.product_code != product_code
            or release.snapshot_id != snapshot.id
            or snapshot.status != "ready"
            or snapshot.quality_status != "passed"
        ):
            raise OrderApprovalError("订单冻结的市场状态 production Snapshot 引用已失效。")
        expected_ids[product_code] = (snapshot_id, release_id)
    try:
        current_refs, _ = freeze_market_state_dataset_evidence(
            db,
            instruments=[instrument],
            trade_date=checked_on,
            checked_at=checked_at,
            settings=settings,
        )
    except MarketStateDatasetReferenceError as exc:
        raise OrderApprovalError(str(exc)) from exc
    for product_code, expected in expected_ids.items():
        current = current_refs.get(product_code)
        if (
            not isinstance(current, dict)
            or (
                current.get("snapshot_id"),
                current.get("release_id"),
            )
            != expected
        ):
            raise OrderApprovalError("市场状态 production Release 已更新，请重新执行订单风控检查。")


def _validate_order_plan_reference_event_datasets(
    db: Session,
    *,
    order_plan: OrderPlan,
    strict_execution: bool,
    settings: Settings,
) -> None:
    evidence = order_plan.dataset_query_summary
    has_evidence = "adjustment_factor_dataset" in evidence or "corporate_action_dataset" in evidence
    if not has_evidence and not strict_execution:
        return
    instrument = order_plan.instrument
    if instrument is None:
        raise OrderApprovalError("订单缺少证券主数据，无法验证参考事件 Snapshot。")
    try:
        validate_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.id,
                    market=instrument.market.code,
                    symbol=instrument.symbol,
                )
            ],
            evidence=evidence,
            settings=settings,
            require_production=strict_execution,
            failure_context="请重新执行订单风控检查",
        )
    except ReferenceEventDatasetError as exc:
        raise OrderApprovalError(str(exc)) from exc


def _default_broker_adapter(broker_type: str, environment: str) -> BrokerAdapter:
    if broker_type == "paper":
        return PaperBrokerAdapter(environment=environment)
    raise OrderApprovalError("未配置可用券商适配器。")


def simulate_fill_order(
    db: Session,
    *,
    order: Order,
    fill_quantity: Decimal | None = None,
    broker: SimulatedFillAdapter | None = None,
) -> Trade:
    if order.status not in {"submitted", "partially_filled"}:
        raise ValueError("只有已提交订单可以模拟成交。")
    if order.broker_type != "simulated":
        raise ValueError("只有模拟券商订单可以使用模拟成交。")
    _ensure_order_instrument_identity(db, order)
    instrument_id = order.instrument_id
    if instrument_id is None:
        raise OrderPlanValidationError("订单缺少永久证券标识，无法继续执行。")
    requested_quantity = fill_quantity or order.remaining_quantity
    if requested_quantity <= ZERO:
        raise OrderPlanValidationError("模拟成交数量必须大于 0。")
    if requested_quantity > order.remaining_quantity:
        raise OrderPlanValidationError("模拟成交数量不能超过订单剩余数量。")
    active_broker = broker or SimulatedBrokerAdapter()
    fill = active_broker.simulate_fill(order, requested_quantity)
    if fill.quantity != requested_quantity:
        raise OrderPlanValidationError("模拟券商返回的成交数量与请求不一致。")
    reference_price = order.order_plan.limit_price
    if reference_price is None:
        raise OrderPlanValidationError("订单计划缺少参考价，无法计算成交成本。")
    gross_amount = (fill.quantity * fill.price).quantize(MONEY_QUANT)
    fee_profile = {
        **order.order_plan.cost_profile,
        "slippage_bps": "0",
    }
    cumulative_fee = estimate_transaction_cost(
        side=order.side,
        quantity=order.filled_quantity + fill.quantity,
        reference_price=fill.price,
        profile=fee_profile,
    )
    prior_commission = db.scalar(
        select(func.coalesce(func.sum(Trade.commission), 0)).where(Trade.order_id == order.id)
    )
    prior_tax = db.scalar(
        select(func.coalesce(func.sum(Trade.tax), 0)).where(Trade.order_id == order.id)
    )
    prior_breakdown_rows = list(
        db.scalars(select(Trade.fee_breakdown).where(Trade.order_id == order.id))
    )
    commission = max(
        ZERO,
        cumulative_fee.commission - Decimal(str(prior_commission)),
    ).quantize(MONEY_QUANT)
    tax = max(
        ZERO,
        cumulative_fee.tax - Decimal(str(prior_tax)),
    ).quantize(MONEY_QUANT)
    fee = (commission + tax).quantize(MONEY_QUANT)
    prior_breakdown: dict[str, Decimal] = {}
    for row in prior_breakdown_rows:
        for component in row:
            code = str(component.get("code", "other_fee"))
            prior_breakdown[code] = prior_breakdown.get(code, ZERO) + Decimal(
                str(component.get("amount", "0"))
            )
    fee_breakdown: list[dict[str, object]] = []
    for component in cumulative_fee.fee_breakdown:
        code = str(component["code"])
        incremental_amount = max(
            ZERO,
            Decimal(str(component["amount"])) - prior_breakdown.get(code, ZERO),
        ).quantize(MONEY_QUANT)
        fee_breakdown.append({**component, "amount": str(incremental_amount)})
    reference_amount = fill.quantity * reference_price
    slippage = (
        gross_amount - reference_amount if order.side == "buy" else reference_amount - gross_amount
    ).quantize(MONEY_QUANT)
    net_cash_effect = (
        gross_amount - fee if order.side == "sell" else -(gross_amount + fee)
    ).quantize(MONEY_QUANT)
    trade = Trade(
        user_id=order.user_id,
        portfolio_id=order.portfolio_id,
        account=order.account,
        order=order,
        broker_type=fill.broker_type,
        execution_id=fill.execution_id,
        instrument_id=instrument_id,
        market=order.market,
        symbol=order.symbol,
        side=order.side,
        quantity=fill.quantity,
        reference_price=reference_price,
        price=fill.price,
        amount=gross_amount,
        gross_amount=gross_amount,
        commission=commission,
        tax=tax,
        fee=fee,
        fee_breakdown=fee_breakdown,
        slippage=slippage,
        net_cash_effect=net_cash_effect,
        cost_model_version=order.order_plan.cost_model_version,
        currency=fill.currency,
        traded_at=fill.traded_at,
    )
    validate_trade_position(db, order=order, trade=trade)
    validate_trade_cash_with_reservation(order=order, trade=trade)
    new_filled_quantity = order.filled_quantity + trade.quantity
    remaining_quantity = order.quantity - new_filled_quantity
    is_final_fill = remaining_quantity == ZERO
    consume_order_reservation(
        db,
        order=order,
        trade=trade,
        is_final_fill=is_final_fill,
    )
    validate_trade_cash(order=order, trade=trade)
    db.add(trade)
    db.flush()
    apply_trade_to_lot_ledger(db, order=order, trade=trade)
    apply_trade_to_account(db, order=order, trade=trade)
    apply_trade_to_position(db, order=order, trade=trade)
    previous_filled_quantity = order.filled_quantity
    order.filled_quantity = new_filled_quantity
    order.remaining_quantity = remaining_quantity
    order.average_fill_price = (
        (order.average_fill_price * previous_filled_quantity + trade.price * trade.quantity)
        / new_filled_quantity
    ).quantize(MONEY_QUANT)
    if is_final_fill:
        order.status = transition_order(order.status, "filled")
        order.filled_at = fill.traded_at
        order.order_plan.status = transition_order_plan(
            order.order_plan.status,
            "filled",
        )
    else:
        if order.status == "submitted":
            order.status = transition_order(order.status, "partially_filled")
        if order.order_plan.status == "submitted":
            order.order_plan.status = transition_order_plan(
                order.order_plan.status,
                "partially_filled",
            )
    db.flush()
    write_audit(
        db,
        action="orders.simulated_fill",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="订单已模拟成交。" if is_final_fill else "订单已部分模拟成交。",
        details={
            "trade_id": trade.id,
            "portfolio_id": order.portfolio_id,
            "instrument_id": trade.instrument_id,
            "execution_id": fill.execution_id,
            "reference_price": str(trade.reference_price),
            "price": str(trade.price),
            "gross_amount": str(trade.gross_amount),
            "commission": str(trade.commission),
            "tax": str(trade.tax),
            "fee": str(trade.fee),
            "fee_breakdown": trade.fee_breakdown,
            "slippage": str(trade.slippage),
            "net_cash_effect": str(trade.net_cash_effect),
            "cost_model_version": trade.cost_model_version,
            "filled_quantity": str(order.filled_quantity),
            "remaining_quantity": str(order.remaining_quantity),
            "reservation_status": order.reservation_status,
            "reserved_cash": str(order.reserved_cash),
            "reserved_quantity": str(order.reserved_quantity),
        },
    )
    db.flush()
    db.refresh(trade)
    db.refresh(order)
    return trade


def cancel_order(
    db: Session,
    *,
    order: Order,
    reason: str,
    adapter: BrokerAdapter | None = None,
) -> Order:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise OrderPlanValidationError("撤单原因不能为空。")
    if order.status not in {"submitted", "partially_filled"}:
        raise OrderPlanValidationError("只有活动订单可以撤销。")
    if order.broker_type != "simulated":
        if not order.broker_order_id:
            raise OrderPlanValidationError("订单缺少券商订单号，无法请求撤单。")
        active_adapter = adapter or _default_broker_adapter(
            order.broker_type,
            order.environment,
        )
        cancel_result = active_adapter.cancel_order(
            BrokerCancelRequest(
                user_id=order.user_id,
                account_id=order.account_id,
                order_id=order.id,
                broker_type=order.broker_type,
                environment=order.environment,
                client_order_id=order.client_order_id,
                broker_order_id=order.broker_order_id,
                reason=normalized_reason,
            )
        )
        if cancel_result.status not in {"accepted", "pending"}:
            raise OrderPlanValidationError("券商适配器未接受撤单请求。")
        order.status = transition_order(order.status, "cancel_pending")
        order.order_plan.status = transition_order_plan(
            order.order_plan.status,
            "cancel_pending",
        )
        order.cancel_requested_at = cancel_result.requested_at
        order.cancel_request_reason = normalized_reason
        order.broker_cancel_request_id = cancel_result.cancel_request_id
        order.broker_status = "cancel_pending"
        write_audit(
            db,
            action="orders.cancel_requested",
            entity_type="order",
            entity_id=order.id,
            user_id=order.user_id,
            message="撤单请求已被券商适配器接受，等待最终回报。",
            details={
                "order_plan_id": order.order_plan_id,
                "portfolio_id": order.portfolio_id,
                "account_id": order.account_id,
                "broker_type": order.broker_type,
                "environment": order.environment,
                "broker_order_id": order.broker_order_id,
                "cancel_request_id": cancel_result.cancel_request_id,
                "reason": normalized_reason,
                "reservation_status": order.reservation_status,
                "reserved_cash": str(order.reserved_cash),
                "reserved_quantity": str(order.reserved_quantity),
            },
        )
        db.flush()
        db.refresh(order)
        return order

    release_order_reservation(db, order=order)
    canceled_at = now_china()
    order.status = transition_order(order.status, "canceled")
    order.canceled_at = canceled_at
    order.rejection_reason = normalized_reason
    order.cancel_requested_at = canceled_at
    order.cancel_request_reason = normalized_reason
    order.order_plan.status = transition_order_plan(
        order.order_plan.status,
        "canceled",
    )
    write_audit(
        db,
        action="orders.cancel",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="模拟订单已撤销，活动预占已释放。",
        details={
            "order_plan_id": order.order_plan_id,
            "portfolio_id": order.portfolio_id,
            "account_id": order.account_id,
            "instrument_id": order.instrument_id,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(order)
    return order


def apply_trade_to_account(db: Session, *, order: Order, trade: Trade) -> CashMovement:
    return record_cash_movement(
        db,
        account=order.account,
        movement_date=trade.traded_at.date(),
        occurred_at=trade.traded_at,
        amount=calculate_trade_cash_delta(trade),
        currency=trade.currency,
        movement_type="trade",
        reference_type="order",
        reference_id=order.id,
        note=("模拟成交入账。" if trade.broker_type == "simulated" else "券商成交回报入账。"),
    )


def validate_trade_cash(*, order: Order, trade: Trade) -> None:
    validate_cash_movement(
        order.account,
        amount=calculate_trade_cash_delta(trade),
        currency=trade.currency,
    )


def validate_trade_cash_with_reservation(*, order: Order, trade: Trade) -> None:
    if trade.currency != order.account.currency:
        raise ValueError("现金流水币种必须与账户币种一致。")
    cash_delta = calculate_trade_cash_delta(trade)
    if order.account.cash_balance + cash_delta < ZERO:
        raise ValueError("现金流水会导致账户现金为负。")
    is_final_fill = trade.quantity == order.remaining_quantity
    released_cash = (
        order.reserved_cash if is_final_fill else min(order.reserved_cash, max(-cash_delta, ZERO))
    )
    released_available_cash = order.account.available_cash + released_cash
    if released_available_cash + cash_delta < ZERO:
        raise ValueError("现金流水会导致账户可用现金为负。")


def calculate_trade_cash_delta(trade: Trade) -> Decimal:
    return trade.net_cash_effect


def validate_trade_position(db: Session, *, order: Order, trade: Trade) -> None:
    if trade.side != "sell":
        return

    position = find_order_position(db, order=order)
    if position is None:
        raise ValueError("未找到可卖持仓。")
    if trade.quantity > position.quantity:
        raise ValueError("成交数量超过持仓数量。")


def find_order_position(
    db: Session,
    *,
    order: Order,
    for_update: bool = False,
) -> Position | None:
    if order.instrument_id is not None:
        stmt = select(Position).where(
            Position.account_id == order.account_id,
            Position.instrument_id == order.instrument_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        position = db.scalar(stmt)
        if position is not None:
            return position
    stmt = select(Position).where(
        Position.account_id == order.account_id,
        Position.instrument_id.is_(None),
        Position.market == order.market,
        Position.symbol == order.symbol,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def apply_trade_to_position(db: Session, *, order: Order, trade: Trade) -> Position:
    position = find_order_position(db, order=order)
    if position is None:
        if trade.side == "sell":
            raise ValueError("未找到可卖持仓。")
        position = Position(
            portfolio_id=order.portfolio_id,
            account=order.account,
            instrument_id=order.instrument_id,
            market=order.market,
            symbol=order.symbol,
            quantity=Decimal("0"),
            available_quantity=Decimal("0"),
            average_cost=trade.price,
            last_price=trade.price,
            market_value=Decimal("0"),
        )
        db.add(position)
    elif order.instrument_id is not None and position.instrument_id is None:
        position.instrument_id = order.instrument_id

    if trade.side == "buy":
        position.quantity += trade.quantity
        position.available_quantity += trade.quantity
    else:
        if trade.quantity > position.quantity:
            raise ValueError("成交数量超过持仓数量。")
        position.quantity -= trade.quantity
        position.available_quantity = max(
            Decimal("0"),
            position.available_quantity - trade.quantity,
        )

    if order.instrument_id is None:
        raise ValueError("订单缺少永久证券标识，无法更新持仓成本。")
    remaining_cost = remaining_lot_cost_basis(
        db,
        account_id=order.account_id,
        instrument_id=order.instrument_id,
    )
    position.average_cost = (
        (remaining_cost / position.quantity).quantize(MONEY_QUANT)
        if position.quantity > ZERO
        else ZERO
    )

    position.last_price = trade.price
    position.market_value = position.quantity * trade.price
    position.market = order.market
    position.symbol = order.symbol
    return position
