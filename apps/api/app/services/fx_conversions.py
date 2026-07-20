from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.time import ensure_china_timezone, now_china
from app.models import (
    Account,
    FxConversionExecution,
    FxConversionPlan,
    FxConversionSubmission,
    Portfolio,
    RebalanceFxRequirement,
)
from app.services.auth import write_audit
from app.services.fx_rates import FxRateSelection, resolve_fx_rate_selection
from app.services.portfolio import record_cash_movement

MONEY_QUANT = Decimal("0.0001")
RATE_QUANT = Decimal("0.0000000001")
BPS_DENOMINATOR = Decimal("10000")
ZERO = Decimal("0")
SUPPORTED_CURRENCIES = {"CNY", "HKD", "USD"}
FX_COST_POLICY_VERSION = "personal-simulated-fx-v1"
FX_SPREAD_BPS = Decimal("15")
FX_FEE_BPS = Decimal("2")
FX_QUOTE_TTL = timedelta(minutes=30)
FX_MINIMUM_FEE = {
    "CNY": Decimal("5"),
    "HKD": Decimal("5"),
    "USD": Decimal("1"),
}
BROKER_ACCOUNT_TYPES = {"brokerage", "paper"}


class FxConversionError(ValueError):
    """换汇计划不满足业务或结算约束。"""


class FxConversionConflictError(FxConversionError):
    """换汇计划版本或幂等键发生冲突。"""


@dataclass(frozen=True)
class FxConversionCreation:
    plan: FxConversionPlan
    created: bool


@dataclass(frozen=True)
class FxConversionPricing:
    execution_rate: Decimal
    fee_amount: Decimal
    source_debit: Decimal
    destination_credit: Decimal


def estimate_fx_conversion(
    *,
    source_currency: str,
    sell_amount: Decimal,
    reference_rate: Decimal,
) -> FxConversionPricing:
    normalized_currency = source_currency.strip().upper()
    if normalized_currency not in FX_MINIMUM_FEE:
        raise FxConversionError("当前仅支持 CNY、HKD 和 USD 之间的换汇。")
    amount = sell_amount.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if amount <= ZERO or reference_rate <= ZERO:
        raise FxConversionError("换汇卖出金额和参考汇率必须大于 0。")
    execution_rate = (reference_rate * (Decimal("1") - FX_SPREAD_BPS / BPS_DENOMINATOR)).quantize(
        RATE_QUANT, rounding=ROUND_HALF_UP
    )
    proportional_fee = amount * FX_FEE_BPS / BPS_DENOMINATOR
    fee_amount = max(
        proportional_fee,
        FX_MINIMUM_FEE[normalized_currency],
    ).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    source_debit = (amount + fee_amount).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    destination_credit = (amount * execution_rate).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    if execution_rate <= ZERO or destination_credit <= ZERO:
        raise FxConversionError("换汇金额过小，无法形成可结算的目标币种金额。")
    return FxConversionPricing(
        execution_rate=execution_rate,
        fee_amount=fee_amount,
        source_debit=source_debit,
        destination_credit=destination_credit,
    )


def create_fx_conversion_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    source_account_id: str,
    destination_account_id: str,
    sell_amount: Decimal,
    pricing_date: date,
    reason: str,
    idempotency_key: str,
) -> FxConversionCreation:
    normalized_reason = reason.strip()
    normalized_key = idempotency_key.strip()
    amount = sell_amount.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if amount <= ZERO:
        raise FxConversionError("卖出金额必须大于 0。")
    if not normalized_reason:
        raise FxConversionError("请填写本次换汇的投资或资金用途。")
    if not normalized_key:
        raise FxConversionError("换汇计划必须提供非空幂等键。")

    input_hash = _canonical_hash(
        {
            "portfolio_id": portfolio_id,
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "sell_amount": str(amount),
            "pricing_date": pricing_date.isoformat(),
            "reason": normalized_reason,
        }
    )
    existing = _find_plan_by_idempotency(
        db,
        user_id=user_id,
        idempotency_key=normalized_key,
    )
    if existing is not None:
        if existing.input_hash != input_hash:
            raise FxConversionConflictError("相同幂等键已用于不同的换汇输入，请生成新的幂等键。")
        return FxConversionCreation(plan=existing, created=False)

    current_time = now_china()
    if pricing_date > current_time.date():
        raise FxConversionError("换汇定价日期不能晚于当前日期。")
    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    if portfolio is None:
        raise FxConversionError("未找到该投资组合。")
    if portfolio.status != "active":
        raise FxConversionError("只有生效中的组合可以创建换汇计划。")
    source, destination = _load_and_validate_accounts(
        db,
        portfolio_id=portfolio.id,
        source_account_id=source_account_id,
        destination_account_id=destination_account_id,
        lock=False,
    )
    execution_mode = _execution_mode_for_accounts(source, destination)
    selection = resolve_fx_rate_selection(
        db,
        currency=source.currency,
        base_currency=destination.currency,
        as_of=pricing_date,
        known_at=current_time,
    )
    if selection is None:
        raise FxConversionError("换汇账户必须使用不同币种。")
    pricing = estimate_fx_conversion(
        source_currency=source.currency,
        sell_amount=amount,
        reference_rate=selection.current_rate,
    )
    if source.available_cash < pricing.source_debit:
        raise FxConversionError("来源账户可用现金不足以覆盖卖出金额和预计换汇费用。")

    plan = FxConversionPlan(
        user_id=user_id,
        portfolio_id=portfolio.id,
        source_account_id=source.id,
        destination_account_id=destination.id,
        source_currency=source.currency,
        destination_currency=destination.currency,
        sell_amount=amount,
        reference_rate=selection.current_rate.quantize(RATE_QUANT),
        spread_bps=FX_SPREAD_BPS,
        estimated_execution_rate=pricing.execution_rate,
        fee_amount=pricing.fee_amount,
        estimated_source_debit=pricing.source_debit,
        estimated_destination_credit=pricing.destination_credit,
        fx_rate_record_id=selection.current_record.id,
        pricing_date=pricing_date,
        quote_expires_at=current_time + FX_QUOTE_TTL,
        cost_policy_version=FX_COST_POLICY_VERSION,
        execution_mode=execution_mode,
        rate_evidence=_rate_evidence(selection, known_at=current_time),
        status="draft",
        review_version=1,
        reason=normalized_reason,
        idempotency_key=normalized_key,
        input_hash=input_hash,
    )
    try:
        with db.begin_nested():
            db.add(plan)
            db.flush()
    except IntegrityError:
        existing = _find_plan_by_idempotency(
            db,
            user_id=user_id,
            idempotency_key=normalized_key,
        )
        if existing is None:
            raise
        if existing.input_hash != input_hash:
            raise FxConversionConflictError(
                "相同幂等键已用于不同的换汇输入，请生成新的幂等键。"
            ) from None
        return FxConversionCreation(plan=existing, created=False)

    write_audit(
        db,
        action="fx_conversion.plan_created",
        entity_type="fx_conversion_plan",
        entity_id=plan.id,
        user_id=user_id,
        message="显式换汇计划已创建，等待人工审批。",
        details={
            "portfolio_id": portfolio.id,
            "source_account_id": source.id,
            "destination_account_id": destination.id,
            "currency_pair": f"{source.currency}/{destination.currency}",
            "sell_amount": str(plan.sell_amount),
            "reference_rate": str(plan.reference_rate),
            "estimated_source_debit": str(plan.estimated_source_debit),
            "estimated_destination_credit": str(plan.estimated_destination_credit),
            "fx_rate_record_id": plan.fx_rate_record_id,
            "cost_policy_version": plan.cost_policy_version,
        },
    )
    db.flush()
    db.refresh(plan)
    return FxConversionCreation(plan=plan, created=True)


def list_fx_conversion_plans(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    limit: int = 100,
) -> list[FxConversionPlan]:
    return list(
        db.scalars(
            select(FxConversionPlan)
            .options(
                selectinload(FxConversionPlan.execution),
                selectinload(FxConversionPlan.submission).selectinload(
                    FxConversionSubmission.events
                ),
            )
            .where(
                FxConversionPlan.user_id == user_id,
                FxConversionPlan.portfolio_id == portfolio_id,
            )
            .order_by(FxConversionPlan.created_at.desc())
            .limit(limit)
        )
    )


def approve_fx_conversion_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    plan_id: str,
    expected_version: int,
    approval_reason: str,
) -> FxConversionPlan:
    plan = _lock_plan(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        plan_id=plan_id,
    )
    _require_version(plan, expected_version)
    if plan.status != "draft":
        raise FxConversionError("只有草稿状态的换汇计划可以审批。")
    normalized_reason = approval_reason.strip()
    if len(normalized_reason) < 5:
        raise FxConversionError("审批说明至少需要 5 个字符。")
    _require_quote_valid(db, plan)
    source, _ = _load_and_validate_accounts(
        db,
        portfolio_id=plan.portfolio_id,
        source_account_id=plan.source_account_id,
        destination_account_id=plan.destination_account_id,
        lock=True,
    )
    if source.available_cash < plan.estimated_source_debit:
        raise FxConversionError("来源账户可用现金已不足，请取消后重新定价。")

    changed_at = now_china()
    plan.status = "approved"
    plan.approval_reason = normalized_reason
    plan.approved_at = changed_at
    plan.review_version += 1
    write_audit(
        db,
        action="fx_conversion.plan_approved",
        entity_type="fx_conversion_plan",
        entity_id=plan.id,
        user_id=user_id,
        message="换汇计划已人工审批，尚未扣减资金。",
        details={
            "review_version": plan.review_version,
            "approval_reason": normalized_reason,
            "quote_expires_at": plan.quote_expires_at.isoformat(),
        },
    )
    db.flush()
    db.refresh(plan)
    return plan


def execute_fx_conversion_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    plan_id: str,
    expected_version: int,
    idempotency_key: str,
) -> FxConversionExecution:
    normalized_key = idempotency_key.strip()
    if not normalized_key:
        raise FxConversionError("换汇执行必须提供非空幂等键。")
    existing = db.scalar(
        select(FxConversionExecution)
        .options(selectinload(FxConversionExecution.plan))
        .where(
            FxConversionExecution.user_id == user_id,
            FxConversionExecution.idempotency_key == normalized_key,
        )
    )
    if existing is not None:
        if existing.plan_id != plan_id or existing.plan.portfolio_id != portfolio_id:
            raise FxConversionConflictError("相同执行幂等键已用于另一笔换汇计划。")
        return existing

    plan = _lock_plan(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        plan_id=plan_id,
    )
    _require_version(plan, expected_version)
    if plan.status != "approved":
        raise FxConversionError("只有已审批的换汇计划可以执行。")
    if plan.execution_mode != "simulated":
        raise FxConversionError("真实券商换汇必须通过券商提交与结算回报流程执行。")
    _require_quote_valid(db, plan)
    source, destination = _load_and_validate_accounts(
        db,
        portfolio_id=plan.portfolio_id,
        source_account_id=plan.source_account_id,
        destination_account_id=plan.destination_account_id,
        lock=True,
    )
    if source.available_cash < plan.estimated_source_debit:
        raise FxConversionError("来源账户可用现金不足，换汇未执行。")

    executed_at = now_china()
    execution = FxConversionExecution(
        plan_id=plan.id,
        user_id=user_id,
        settlement_date=executed_at.date(),
        execution_mode="simulated",
        sell_amount=plan.sell_amount,
        execution_rate=plan.estimated_execution_rate,
        fee_amount=plan.fee_amount,
        source_debit=plan.estimated_source_debit,
        destination_credit=plan.estimated_destination_credit,
        idempotency_key=normalized_key,
        settlement_evidence={
            "mode": "simulated_atomic_cash_settlement",
            "cost_policy_version": plan.cost_policy_version,
            "fx_rate_record_id": plan.fx_rate_record_id,
            "reference_rate": str(plan.reference_rate),
            "spread_bps": str(plan.spread_bps),
            "execution_rate": str(plan.estimated_execution_rate),
            "approved_at": (plan.approved_at.isoformat() if plan.approved_at is not None else None),
            "executed_at": executed_at.isoformat(),
        },
    )
    try:
        with db.begin_nested():
            db.add(execution)
            db.flush()
    except IntegrityError:
        existing = db.scalar(
            select(FxConversionExecution)
            .options(selectinload(FxConversionExecution.plan))
            .where(
                FxConversionExecution.user_id == user_id,
                FxConversionExecution.idempotency_key == normalized_key,
            )
        )
        if existing is None:
            raise
        if existing.plan_id != plan_id:
            raise FxConversionConflictError("相同执行幂等键已用于另一笔换汇计划。") from None
        return existing

    source_movement = record_cash_movement(
        db,
        account=source,
        movement_date=execution.settlement_date,
        occurred_at=executed_at,
        amount=-execution.source_debit,
        currency=source.currency,
        movement_type="fx_debit",
        reference_type="fx_conversion_execution",
        reference_id=execution.id,
        note=(
            f"换汇卖出 {plan.sell_amount} {source.currency}，"
            f"其中费用 {plan.fee_amount} {source.currency}。"
        ),
    )
    destination_movement = record_cash_movement(
        db,
        account=destination,
        movement_date=execution.settlement_date,
        occurred_at=executed_at,
        amount=execution.destination_credit,
        currency=destination.currency,
        movement_type="fx_credit",
        reference_type="fx_conversion_execution",
        reference_id=execution.id,
        note=(f"按模拟执行汇率 {plan.estimated_execution_rate} 换入 {plan.destination_currency}。"),
    )
    execution.source_cash_movement_id = source_movement.id
    execution.destination_cash_movement_id = destination_movement.id
    plan.status = "executed"
    plan.executed_at = executed_at
    plan.review_version += 1
    if plan.rebalance_fx_requirement_id is not None:
        requirement = db.get(
            RebalanceFxRequirement,
            plan.rebalance_fx_requirement_id,
        )
        if requirement is not None:
            requirement.status = "settled"
    write_audit(
        db,
        action="fx_conversion.executed",
        entity_type="fx_conversion_execution",
        entity_id=execution.id,
        user_id=user_id,
        message="模拟换汇已在两个币种账户间原子结算。",
        details={
            "plan_id": plan.id,
            "source_cash_movement_id": source_movement.id,
            "destination_cash_movement_id": destination_movement.id,
            "source_debit": str(execution.source_debit),
            "destination_credit": str(execution.destination_credit),
            "execution_rate": str(execution.execution_rate),
            "fee_amount": str(execution.fee_amount),
            "review_version": plan.review_version,
        },
    )
    db.flush()
    db.refresh(execution)
    return execution


def cancel_fx_conversion_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    plan_id: str,
    expected_version: int,
    reason: str,
) -> FxConversionPlan:
    plan = _lock_plan(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        plan_id=plan_id,
    )
    _require_version(plan, expected_version)
    if plan.status not in {"draft", "approved"}:
        raise FxConversionError("只有草稿或已审批的换汇计划可以取消。")
    normalized_reason = reason.strip()
    if len(normalized_reason) < 5:
        raise FxConversionError("取消说明至少需要 5 个字符。")
    previous_status = plan.status
    plan.status = "cancelled"
    plan.cancellation_reason = normalized_reason
    plan.cancelled_at = now_china()
    plan.review_version += 1
    if plan.rebalance_fx_requirement_id is not None:
        requirement = db.get(
            RebalanceFxRequirement,
            plan.rebalance_fx_requirement_id,
        )
        if requirement is not None and requirement.fx_conversion_plan_id == plan.id:
            requirement.fx_conversion_plan_id = None
            requirement.status = "required"
    write_audit(
        db,
        action="fx_conversion.plan_cancelled",
        entity_type="fx_conversion_plan",
        entity_id=plan.id,
        user_id=user_id,
        message="换汇计划已取消，未发生新的资金变动。",
        details={
            "from_status": previous_status,
            "review_version": plan.review_version,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(plan)
    return plan


def _find_plan_by_idempotency(
    db: Session,
    *,
    user_id: str,
    idempotency_key: str,
) -> FxConversionPlan | None:
    return db.scalar(
        select(FxConversionPlan)
        .options(selectinload(FxConversionPlan.execution))
        .where(
            FxConversionPlan.user_id == user_id,
            FxConversionPlan.idempotency_key == idempotency_key,
        )
    )


def _lock_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    plan_id: str,
) -> FxConversionPlan:
    plan = db.scalar(
        select(FxConversionPlan)
        .where(
            FxConversionPlan.id == plan_id,
            FxConversionPlan.user_id == user_id,
            FxConversionPlan.portfolio_id == portfolio_id,
        )
        .with_for_update()
    )
    if plan is None:
        raise FxConversionError("未找到该换汇计划。")
    return plan


def _require_version(plan: FxConversionPlan, expected_version: int) -> None:
    if plan.review_version != expected_version:
        raise FxConversionConflictError("换汇计划状态已变化，请刷新后重试。")


def _load_and_validate_accounts(
    db: Session,
    *,
    portfolio_id: str,
    source_account_id: str,
    destination_account_id: str,
    lock: bool,
) -> tuple[Account, Account]:
    if source_account_id == destination_account_id:
        raise FxConversionError("来源账户和目标账户不能相同。")
    statement = (
        select(Account)
        .where(
            Account.portfolio_id == portfolio_id,
            Account.id.in_([source_account_id, destination_account_id]),
        )
        .order_by(Account.id.asc())
    )
    if lock:
        statement = statement.with_for_update()
    accounts = list(db.scalars(statement))
    by_id = {account.id: account for account in accounts}
    source = by_id.get(source_account_id)
    destination = by_id.get(destination_account_id)
    if source is None or destination is None:
        raise FxConversionError("来源账户或目标账户不属于该投资组合。")
    if source.currency == destination.currency:
        raise FxConversionError("来源账户和目标账户必须使用不同币种。")
    if (
        source.currency not in SUPPORTED_CURRENCIES
        or destination.currency not in SUPPORTED_CURRENCIES
    ):
        raise FxConversionError("当前仅支持 CNY、HKD 和 USD 之间的换汇。")
    return source, destination


def _execution_mode_for_accounts(source: Account, destination: Account) -> str:
    if source.account_type == "simulated" and destination.account_type == "simulated":
        return "simulated"
    if (
        source.account_type in BROKER_ACCOUNT_TYPES
        and destination.account_type in BROKER_ACCOUNT_TYPES
    ):
        return "broker"
    raise FxConversionError("换汇两端必须同时为模拟账户或同时为券商币种子账户。")


def _require_quote_valid(db: Session, plan: FxConversionPlan) -> None:
    current_time = now_china()
    if ensure_china_timezone(plan.quote_expires_at) < current_time:
        raise FxConversionError("换汇报价已过期，请取消并创建新的换汇计划。")
    selection = resolve_fx_rate_selection(
        db,
        currency=plan.source_currency,
        base_currency=plan.destination_currency,
        as_of=current_time.date(),
        known_at=current_time,
    )
    if selection is None:
        raise FxConversionError("换汇账户币种无效。")
    if (
        selection.current_record.id != plan.fx_rate_record_id
        or selection.current_rate.quantize(RATE_QUANT) != plan.reference_rate
    ):
        raise FxConversionError("正式汇率版本已更新，请取消并重新创建换汇计划后再操作。")


def _rate_evidence(
    selection: FxRateSelection,
    *,
    known_at: datetime,
) -> dict[str, object]:
    current = selection.current_record
    previous = selection.previous_record
    return {
        "provider_code": selection.provider_code,
        "conversion_method": selection.conversion_method,
        "resolved_pair": f"{selection.currency}/{selection.base_currency}",
        "resolved_rate": str(selection.current_rate),
        "known_at": known_at.isoformat(),
        "max_age_days": selection.max_age_days,
        "pricing_mode": "official_reference_with_conservative_simulated_cost",
        "current_record": {
            "id": current.id,
            "base_currency": current.base_currency,
            "quote_currency": current.quote_currency,
            "rate_date": current.rate_date.isoformat(),
            "rate": str(current.rate),
            "known_at": current.known_at.isoformat(),
            "source_hash": current.source_hash,
        },
        "previous_record": {
            "id": previous.id,
            "base_currency": previous.base_currency,
            "quote_currency": previous.quote_currency,
            "rate_date": previous.rate_date.isoformat(),
            "rate": str(previous.rate),
            "known_at": previous.known_at.isoformat(),
            "source_hash": previous.source_hash,
        },
    }


def _canonical_hash(payload: dict[str, str]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
