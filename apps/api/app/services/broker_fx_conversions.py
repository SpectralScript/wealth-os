from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.time import ensure_china_timezone, now_china
from app.models import (
    Account,
    BrokerAccountBinding,
    BrokerConnection,
    BrokerLiveAdmission,
    BrokerSafetySwitch,
    FxConversionBrokerEvent,
    FxConversionExecution,
    FxConversionPlan,
    FxConversionSubmission,
    RebalanceFxRequirement,
)
from app.orders.fx_connector import BrokerFxConnector, BrokerFxConnectorError
from app.schemas.broker_fx import (
    BrokerFxConfirmationCreate,
    BrokerFxConversionCreate,
    BrokerFxStatusRead,
    BrokerFxSubmissionRead,
)
from app.services.auth import write_audit
from app.services.portfolio import record_cash_movement

MONEY_QUANT = Decimal("0.0001")
RATE_QUANT = Decimal("0.0000000001")
ZERO = Decimal("0")
ACTIVE_PROCESSING_STATUSES = {
    "pending_submission",
    "submission_unknown",
    "confirmation_pending",
    "submitted",
    "awaiting_settlement",
}


class BrokerFxConversionError(ValueError):
    """真实券商换汇未满足提交或结算约束。"""


class BrokerFxConversionConflictError(BrokerFxConversionError):
    """真实券商换汇状态或幂等键发生冲突。"""


class BrokerFxAdapter(Protocol):
    def submit(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConversionCreate,
    ) -> BrokerFxSubmissionRead: ...

    def confirm(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConfirmationCreate,
    ) -> BrokerFxSubmissionRead: ...

    def status(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        client_order_id: str,
        broker_order_id: str,
        source_currency: str,
        destination_currency: str,
    ) -> BrokerFxStatusRead: ...


def create_broker_fx_submission(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    plan_id: str,
    expected_version: int,
    idempotency_key: str,
    settings: Settings | None = None,
) -> FxConversionSubmission:
    normalized_key = idempotency_key.strip()
    if not normalized_key:
        raise BrokerFxConversionError("真实换汇提交必须提供非空幂等键。")
    existing = db.scalar(
        select(FxConversionSubmission)
        .options(
            selectinload(FxConversionSubmission.plan),
            selectinload(FxConversionSubmission.events),
        )
        .where(
            FxConversionSubmission.user_id == user_id,
            FxConversionSubmission.idempotency_key == normalized_key,
        )
    )
    if existing is not None:
        if existing.plan_id != plan_id or existing.plan.portfolio_id != portfolio_id:
            raise BrokerFxConversionConflictError("相同提交幂等键已用于另一笔换汇计划。")
        return existing

    plan = _lock_plan(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        plan_id=plan_id,
    )
    _require_version(plan, expected_version)
    if plan.execution_mode != "broker":
        raise BrokerFxConversionError("模拟账户换汇不能创建真实券商提交。")
    if plan.status != "approved":
        raise BrokerFxConversionError("只有已审批的真实换汇计划可以提交券商。")
    _require_quote_current(plan)
    source, destination = _lock_accounts(db, plan)
    if source.available_cash < plan.estimated_source_debit:
        raise BrokerFxConversionError("来源账户可用现金不足，真实换汇未提交。")
    source_binding, destination_binding, connection = _resolve_bindings(
        db,
        plan=plan,
    )
    _require_broker_safety(
        db,
        plan=plan,
        connection=connection,
        source_binding=source_binding,
        destination_binding=destination_binding,
        settings=settings or get_settings(),
    )

    client_order_id = _client_order_id(plan.id, normalized_key)
    request_payload = {
        "source_currency": plan.source_currency,
        "destination_currency": plan.destination_currency,
        "sell_amount": str(plan.sell_amount),
        "expected_source_settled_cash": str(source.cash_balance),
        "expected_destination_settled_cash": str(destination.cash_balance),
        "client_order_id": client_order_id,
    }
    submission = FxConversionSubmission(
        plan_id=plan.id,
        user_id=user_id,
        connection_id=connection.id,
        source_binding_id=source_binding.id,
        destination_binding_id=destination_binding.id,
        external_account_id=source_binding.external_account_id,
        broker_type=connection.broker_type,
        environment=connection.environment,
        client_order_id=client_order_id,
        idempotency_key=normalized_key,
        request_hash=_canonical_hash(request_payload),
        request_payload=request_payload,
        reserved_source_cash=plan.estimated_source_debit,
        reservation_status="active",
        status="pending_submission",
        baseline_ledger={},
        latest_ledger={},
        execution_evidence={},
        broker_response={},
    )
    source.available_cash -= plan.estimated_source_debit
    plan.status = "pending_submission"
    plan.review_version += 1
    try:
        with db.begin_nested():
            db.add(submission)
            db.flush()
    except IntegrityError:
        db.refresh(source)
        db.refresh(plan)
        existing = db.scalar(
            select(FxConversionSubmission)
            .options(
                selectinload(FxConversionSubmission.plan),
                selectinload(FxConversionSubmission.events),
            )
            .where(
                FxConversionSubmission.user_id == user_id,
                FxConversionSubmission.idempotency_key == normalized_key,
            )
        )
        if existing is None or existing.plan_id != plan_id:
            raise BrokerFxConversionConflictError(
                "真实换汇提交幂等冲突，请刷新后重试。"
            ) from None
        return existing
    write_audit(
        db,
        action="fx_conversion.broker_submission_created",
        entity_type="fx_conversion_submission",
        entity_id=submission.id,
        user_id=user_id,
        message="真实换汇已冻结预计资金并进入独立券商提交队列。",
        details={
            "plan_id": plan.id,
            "connection_id": connection.id,
            "source_binding_id": source_binding.id,
            "destination_binding_id": destination_binding.id,
            "external_account_id": source_binding.external_account_id,
            "broker_type": connection.broker_type,
            "environment": connection.environment,
            "client_order_id": client_order_id,
            "request_hash": submission.request_hash,
            "reserved_source_cash": str(submission.reserved_source_cash),
            "review_version": plan.review_version,
        },
    )
    db.flush()
    return _get_submission(db, user_id=user_id, submission_id=submission.id)


def request_broker_fx_confirmation(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    submission_id: str,
    expected_version: int,
    confirmation_id: str,
) -> FxConversionSubmission:
    submission = _lock_submission(
        db,
        user_id=user_id,
        submission_id=submission_id,
    )
    plan = submission.plan
    if plan.portfolio_id != portfolio_id:
        raise BrokerFxConversionError("未找到该真实换汇提交。")
    _require_version(plan, expected_version)
    if submission.status != "confirmation_required":
        raise BrokerFxConversionError("当前真实换汇不处于券商警告确认状态。")
    if submission.confirmation_id != confirmation_id:
        raise BrokerFxConversionConflictError("券商确认 ID 已变化，请刷新后重试。")
    submission.status = "confirmation_pending"
    plan.status = "confirmation_pending"
    plan.review_version += 1
    write_audit(
        db,
        action="fx_conversion.broker_confirmation_requested",
        entity_type="fx_conversion_submission",
        entity_id=submission.id,
        user_id=user_id,
        message="用户已明确接受当前券商警告，等待独立 connector 确认。",
        details={
            "plan_id": plan.id,
            "confirmation_id": confirmation_id,
            "confirmation_message": submission.confirmation_message,
            "review_version": plan.review_version,
        },
    )
    db.flush()
    return _get_submission(db, user_id=user_id, submission_id=submission.id)


def process_broker_fx_submission(
    db: Session,
    *,
    submission_id: str,
    adapter: BrokerFxAdapter | None = None,
) -> FxConversionSubmission:
    submission = _lock_submission(db, user_id=None, submission_id=submission_id)
    if submission.status not in ACTIVE_PROCESSING_STATUSES:
        return submission
    active_adapter = adapter or BrokerFxConnector()
    try:
        if submission.status in {"pending_submission"}:
            result = active_adapter.submit(
                connection_id=submission.connection_id,
                external_account_id=submission.external_account_id,
                payload=BrokerFxConversionCreate.model_validate(
                    submission.request_payload
                ),
            )
            _apply_submission_result(db, submission=submission, result=result)
        elif submission.status == "confirmation_pending":
            if submission.confirmation_id is None:
                raise BrokerFxConversionError("真实换汇缺少待确认的券商 reply ID。")
            result = active_adapter.confirm(
                connection_id=submission.connection_id,
                external_account_id=submission.external_account_id,
                payload=BrokerFxConfirmationCreate(
                    confirmation_id=submission.confirmation_id,
                    confirmed=True,
                ),
            )
            submission.confirmed_at = now_china()
            _apply_submission_result(db, submission=submission, result=result)
        else:
            _poll_and_apply_status(
                db,
                submission=submission,
                adapter=active_adapter,
            )
    except BrokerFxConnectorError as exc:
        submission.error = str(exc)
        submission.last_checked_at = now_china()
        if submission.status == "pending_submission":
            submission.status = "submission_unknown"
            submission.plan.status = "submission_unknown"
            submission.plan.review_version += 1
        _record_event(
            db,
            submission=submission,
            source_event_id=f"connector-error:{submission.status}:{submission.last_checked_at.isoformat()}",
            event_type="connector_error",
            occurred_at=submission.last_checked_at,
            evidence={"error": str(exc), "status": submission.status},
        )
        write_audit(
            db,
            action="fx_conversion.broker_connector_error",
            entity_type="fx_conversion_submission",
            entity_id=submission.id,
            user_id=submission.user_id,
            message="券商 FX connector 调用失败；资金预占保留，等待按 client order ID 恢复核验。",
            details={
                "plan_id": submission.plan_id,
                "status": submission.status,
                "error": str(exc),
            },
        )
    db.flush()
    return _get_submission(
        db,
        user_id=submission.user_id,
        submission_id=submission.id,
    )


def process_due_broker_fx_submissions(
    db: Session,
    *,
    checked_at: datetime | None = None,
    limit: int = 50,
    adapter: BrokerFxAdapter | None = None,
) -> list[FxConversionSubmission]:
    timestamp = checked_at or now_china()
    submissions = list(
        db.scalars(
            select(FxConversionSubmission)
            .where(
                FxConversionSubmission.status.in_(ACTIVE_PROCESSING_STATUSES),
                (
                    FxConversionSubmission.last_checked_at.is_(None)
                    | (
                        FxConversionSubmission.last_checked_at
                        <= timestamp - timedelta(seconds=15)
                    )
                ),
            )
            .order_by(
                FxConversionSubmission.updated_at.asc(),
                FxConversionSubmission.id.asc(),
            )
            .limit(limit)
        )
    )
    results: list[FxConversionSubmission] = []
    for item in submissions:
        results.append(
            process_broker_fx_submission(
                db,
                submission_id=item.id,
                adapter=adapter,
            )
        )
    return results


def _apply_submission_result(
    db: Session,
    *,
    submission: FxConversionSubmission,
    result: BrokerFxSubmissionRead,
) -> None:
    submission.baseline_ledger = (
        result.model_dump(mode="json")["ledger"]
        if not submission.baseline_ledger
        else submission.baseline_ledger
    )
    submission.latest_ledger = result.model_dump(mode="json")["ledger"]
    submission.broker_response = result.raw_response
    submission.last_checked_at = now_china()
    submission.error = None
    event_hash = _canonical_hash(result.model_dump(mode="json"))
    if result.status == "confirmation_required":
        submission.status = "confirmation_required"
        submission.confirmation_id = result.confirmation_id
        submission.confirmation_message = result.confirmation_message
        submission.plan.status = "confirmation_required"
        submission.plan.review_version += 1
        event_type = "confirmation_required"
        message = "券商要求额外确认，未自动接受警告。"
    else:
        if result.broker_order_id is None:
            raise BrokerFxConversionError("券商接受换汇时未返回订单号。")
        submission.status = "submitted"
        submission.broker_order_id = result.broker_order_id
        submission.broker_status = result.broker_status
        submission.confirmation_id = None
        submission.confirmation_message = None
        submission.submitted_at = result.occurred_at
        submission.plan.status = "submitted"
        submission.plan.review_version += 1
        event_type = "submitted"
        message = "真实换汇已被券商接受，等待成交和 settled cash 回报。"
    _record_event(
        db,
        submission=submission,
        source_event_id=f"{event_type}:{event_hash}",
        event_type=event_type,
        occurred_at=result.occurred_at,
        evidence=result.model_dump(mode="json"),
    )
    write_audit(
        db,
        action=f"fx_conversion.broker_{event_type}",
        entity_type="fx_conversion_submission",
        entity_id=submission.id,
        user_id=submission.user_id,
        message=message,
        details={
            "plan_id": submission.plan_id,
            "broker_order_id": submission.broker_order_id,
            "broker_status": submission.broker_status,
            "confirmation_id": submission.confirmation_id,
            "review_version": submission.plan.review_version,
        },
    )


def _poll_and_apply_status(
    db: Session,
    *,
    submission: FxConversionSubmission,
    adapter: BrokerFxAdapter,
) -> None:
    status_result = adapter.status(
        connection_id=submission.connection_id,
        external_account_id=submission.external_account_id,
        client_order_id=submission.client_order_id,
        broker_order_id=submission.broker_order_id or "",
        source_currency=submission.plan.source_currency,
        destination_currency=submission.plan.destination_currency,
    )
    submission.broker_order_id = status_result.broker_order_id
    submission.broker_status = status_result.broker_status
    submission.latest_ledger = status_result.model_dump(mode="json")["ledger"]
    submission.execution_evidence = {
        "executions": [
            item.model_dump(mode="json") for item in status_result.executions
        ],
        "raw_response": status_result.raw_response,
    }
    submission.last_checked_at = now_china()
    submission.error = None
    status_hash = _canonical_hash(status_result.model_dump(mode="json"))
    _record_event(
        db,
        submission=submission,
        source_event_id=f"status:{status_hash}",
        event_type="broker_status",
        occurred_at=status_result.occurred_at,
        evidence=status_result.model_dump(mode="json"),
    )
    if status_result.status in {"canceled", "rejected"}:
        submission.status = "failed"
        submission.plan.status = "failed"
        submission.plan.review_version += 1
        submission.error = f"券商换汇订单状态为 {status_result.broker_status}。"
        _release_reservation(db, submission=submission)
        return
    if status_result.status == "submitted":
        submission.status = "submitted"
        return
    _settle_if_reconciled(
        db,
        submission=submission,
        status_result=status_result,
    )


def _settle_if_reconciled(
    db: Session,
    *,
    submission: FxConversionSubmission,
    status_result: BrokerFxStatusRead,
) -> None:
    plan = submission.plan
    source_before = _ledger_amount(
        submission.baseline_ledger,
        plan.source_currency,
    )
    destination_before = _ledger_amount(
        submission.baseline_ledger,
        plan.destination_currency,
    )
    source_after = _ledger_amount(
        submission.latest_ledger,
        plan.source_currency,
    )
    destination_after = _ledger_amount(
        submission.latest_ledger,
        plan.destination_currency,
    )
    source_debit = (source_before - source_after).quantize(MONEY_QUANT)
    destination_credit = (destination_after - destination_before).quantize(MONEY_QUANT)
    if source_debit <= ZERO or destination_credit <= ZERO:
        submission.status = "awaiting_settlement"
        plan.status = "awaiting_settlement"
        return
    if not status_result.executions:
        _mark_reconciliation_required(
            db,
            submission=submission,
            reason="settled cash 已变化，但未找到与 client order ID 匹配的 CASH 成交。",
        )
        return

    executed_destination = sum(
        (item.quantity for item in status_result.executions),
        ZERO,
    )
    executed_source = sum(
        (item.quantity * item.price for item in status_result.executions),
        ZERO,
    )
    destination_tolerance = max(Decimal("0.01"), executed_destination * Decimal("0.0001"))
    source_tolerance = max(Decimal("1"), plan.sell_amount * Decimal("0.01"))
    fee_tolerance = max(
        Decimal("10"),
        plan.fee_amount * Decimal("5"),
        plan.sell_amount * Decimal("0.005"),
    )
    if (
        abs(executed_destination - destination_credit) > destination_tolerance
        or abs(executed_source - plan.sell_amount) > source_tolerance
        or source_debit < executed_source - Decimal("0.01")
        or source_debit - executed_source > fee_tolerance
    ):
        _mark_reconciliation_required(
            db,
            submission=submission,
            reason="券商 CASH 成交与双币种 settled cash 变化无法在容差内对账。",
        )
        return

    source, destination = _lock_accounts(db, plan)
    if source.cash_balance != source_before or destination.cash_balance != destination_before:
        _mark_reconciliation_required(
            db,
            submission=submission,
            reason="内部现金账本在券商换汇等待期间发生变化，不能自动应用结算。",
        )
        return
    _release_reservation(db, submission=submission)
    fee_amount = max(source_debit - executed_source, ZERO).quantize(MONEY_QUANT)
    execution_rate = (destination_credit / plan.sell_amount).quantize(
        RATE_QUANT,
        rounding=ROUND_HALF_UP,
    )
    occurred_at = max(
        ensure_china_timezone(item.traded_at)
        for item in status_result.executions
    )
    execution = FxConversionExecution(
        plan_id=plan.id,
        user_id=plan.user_id,
        settlement_date=occurred_at.date(),
        execution_mode="broker",
        sell_amount=plan.sell_amount,
        execution_rate=execution_rate,
        fee_amount=fee_amount,
        source_debit=source_debit,
        destination_credit=destination_credit,
        idempotency_key=f"broker-settlement:{submission.id}",
        settlement_evidence={
            "mode": "broker_settled_cash_reconciliation",
            "submission_id": submission.id,
            "connection_id": submission.connection_id,
            "broker_order_id": submission.broker_order_id,
            "client_order_id": submission.client_order_id,
            "execution_ids": [
                item.execution_id for item in status_result.executions
            ],
            "baseline_ledger": submission.baseline_ledger,
            "settled_ledger": submission.latest_ledger,
            "executed_source_notional": str(executed_source),
            "executed_destination_quantity": str(executed_destination),
            "source_debit": str(source_debit),
            "destination_credit": str(destination_credit),
            "execution_rate": str(execution_rate),
            "fee_amount": str(fee_amount),
            "reconciliation_policy": "ibkr-fx-settled-cash-v1",
        },
    )
    db.add(execution)
    db.flush()
    source_movement = record_cash_movement(
        db,
        account=source,
        movement_date=execution.settlement_date,
        occurred_at=occurred_at,
        amount=-source_debit,
        currency=source.currency,
        movement_type="fx_debit",
        reference_type="fx_conversion_execution",
        reference_id=execution.id,
        note=f"IBKR 换汇结算，券商订单 {submission.broker_order_id}。",
    )
    destination_movement = record_cash_movement(
        db,
        account=destination,
        movement_date=execution.settlement_date,
        occurred_at=occurred_at,
        amount=destination_credit,
        currency=destination.currency,
        movement_type="fx_credit",
        reference_type="fx_conversion_execution",
        reference_id=execution.id,
        note=f"IBKR 换汇结算，券商订单 {submission.broker_order_id}。",
    )
    execution.source_cash_movement_id = source_movement.id
    execution.destination_cash_movement_id = destination_movement.id
    submission.status = "settled"
    submission.settled_at = now_china()
    plan.status = "executed"
    plan.executed_at = occurred_at
    plan.review_version += 1
    if plan.rebalance_fx_requirement_id is not None:
        requirement = db.get(RebalanceFxRequirement, plan.rebalance_fx_requirement_id)
        if requirement is not None:
            requirement.status = "settled"
    _record_event(
        db,
        submission=submission,
        source_event_id=f"settled:{execution.id}",
        event_type="settled",
        occurred_at=occurred_at,
        evidence=execution.settlement_evidence,
    )
    write_audit(
        db,
        action="fx_conversion.broker_settled",
        entity_type="fx_conversion_execution",
        entity_id=execution.id,
        user_id=plan.user_id,
        message="真实换汇已按成交与双币种 settled cash 回报核对并入账。",
        details={
            "plan_id": plan.id,
            "submission_id": submission.id,
            "broker_order_id": submission.broker_order_id,
            "execution_ids": [
                item.execution_id for item in status_result.executions
            ],
            "source_cash_movement_id": source_movement.id,
            "destination_cash_movement_id": destination_movement.id,
            "source_debit": str(source_debit),
            "destination_credit": str(destination_credit),
            "fee_amount": str(fee_amount),
            "review_version": plan.review_version,
        },
    )


def _resolve_bindings(
    db: Session,
    *,
    plan: FxConversionPlan,
) -> tuple[BrokerAccountBinding, BrokerAccountBinding, BrokerConnection]:
    bindings = list(
        db.scalars(
            select(BrokerAccountBinding)
            .options(
                selectinload(BrokerAccountBinding.connection),
                selectinload(BrokerAccountBinding.account),
            )
            .where(
                BrokerAccountBinding.user_id == plan.user_id,
                BrokerAccountBinding.portfolio_id == plan.portfolio_id,
                BrokerAccountBinding.account_id.in_(
                    [plan.source_account_id, plan.destination_account_id]
                ),
                BrokerAccountBinding.status == "active",
            )
        )
    )
    by_account = {item.account_id: item for item in bindings}
    source_binding = by_account.get(plan.source_account_id)
    destination_binding = by_account.get(plan.destination_account_id)
    if source_binding is None or destination_binding is None:
        raise BrokerFxConversionError("真实换汇两端账户都必须具有启用中的券商绑定。")
    if (
        source_binding.connection_id != destination_binding.connection_id
        or source_binding.external_account_id != destination_binding.external_account_id
    ):
        raise BrokerFxConversionError(
            "真实换汇两端必须属于同一券商连接和同一外部多币种账户。"
        )
    connection = source_binding.connection
    if (
        connection.status != "connected"
        or connection.broker_type != "ibkr"
        or connection.capabilities.get("fx_conversion") is not True
        or connection.capabilities.get("multi_currency_ledger") is not True
    ):
        raise BrokerFxConversionError(
            "券商连接必须启用 IBKR FX conversion 和多币种 ledger 能力。"
        )
    return source_binding, destination_binding, connection


def _require_broker_safety(
    db: Session,
    *,
    plan: FxConversionPlan,
    connection: BrokerConnection,
    source_binding: BrokerAccountBinding,
    destination_binding: BrokerAccountBinding,
    settings: Settings,
) -> None:
    if not settings.broker_live_trading_enabled:
        raise BrokerFxConversionError("真实券商交易总开关未开启，换汇提交已阻断。")
    for binding in (source_binding, destination_binding):
        if binding.last_error is not None:
            raise BrokerFxConversionError("币种子账户最近一次券商对账存在阻断差异。")
    switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.is_active.is_(True),
            BrokerSafetySwitch.switch_code.in_(
                ["emergency_stop", "reconciliation_block", "broker_event_block"]
            ),
            (
                (BrokerSafetySwitch.scope_type == "global")
                | (
                    (BrokerSafetySwitch.scope_type == "portfolio")
                    & (BrokerSafetySwitch.scope_id == plan.portfolio_id)
                    & (BrokerSafetySwitch.broker_type.in_(["*", connection.broker_type]))
                    & (BrokerSafetySwitch.environment.in_(["*", connection.environment]))
                )
                | (
                    (BrokerSafetySwitch.scope_type == "adapter")
                    & (BrokerSafetySwitch.broker_type == connection.broker_type)
                    & (BrokerSafetySwitch.environment == connection.environment)
                )
            ),
        )
    )
    if switch is not None:
        raise BrokerFxConversionError("券商安全开关处于阻断状态，真实换汇未提交。")
    if connection.environment != "production":
        return
    now = now_china()
    admissions: dict[str, BrokerLiveAdmission] = {}
    for binding in (source_binding, destination_binding):
        admission = db.scalar(
            select(BrokerLiveAdmission)
            .where(
                BrokerLiveAdmission.binding_id == binding.id,
                BrokerLiveAdmission.status == "active",
            )
            .order_by(BrokerLiveAdmission.version.desc())
        )
        if admission is None or ensure_china_timezone(admission.expires_at) <= now:
            raise BrokerFxConversionError(
                "production 换汇要求两个币种子账户都具有未过期的实盘准入。"
            )
        if admission.requires_manual_confirmation is not True:
            raise BrokerFxConversionError("production 换汇准入必须要求人工确认。")
        admissions[binding.id] = admission

    source_admission = admissions[source_binding.id]
    if plan.estimated_source_debit > source_admission.max_order_notional:
        raise BrokerFxConversionError("production 换汇预计来源支出超过单笔准入上限。")
    timezone = ZoneInfo(source_admission.window_timezone)
    local_now = now.astimezone(timezone)
    if not _time_in_window(
        local_now.timetz().replace(tzinfo=None),
        start=source_admission.window_start,
        end=source_admission.window_end,
    ):
        raise BrokerFxConversionError("production 换汇不在来源账户准入时段内。")
    start_of_day = datetime.combine(local_now.date(), datetime.min.time(), tzinfo=timezone)
    end_of_day = start_of_day + timedelta(days=1)
    submitted_notional = db.scalar(
        select(func.coalesce(func.sum(FxConversionSubmission.reserved_source_cash), 0)).where(
            FxConversionSubmission.source_binding_id == source_binding.id,
            FxConversionSubmission.created_at >= start_of_day,
            FxConversionSubmission.created_at < end_of_day,
            FxConversionSubmission.status != "failed",
        )
    )
    daily_notional = Decimal(str(submitted_notional or 0)) + plan.estimated_source_debit
    if daily_notional > source_admission.max_daily_notional:
        raise BrokerFxConversionError("production 换汇将超过来源账户单日准入上限。")


def _time_in_window(
    current: time,
    *,
    start: time,
    end: time,
) -> bool:
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def _mark_reconciliation_required(
    db: Session,
    *,
    submission: FxConversionSubmission,
    reason: str,
) -> None:
    submission.status = "reconciliation_required"
    submission.plan.status = "reconciliation_required"
    submission.plan.review_version += 1
    submission.error = reason
    now = now_china()
    switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == "portfolio",
            BrokerSafetySwitch.scope_id == submission.plan.portfolio_id,
            BrokerSafetySwitch.broker_type == submission.broker_type,
            BrokerSafetySwitch.environment == submission.environment,
            BrokerSafetySwitch.switch_code == "reconciliation_block",
        )
    )
    if switch is None:
        switch = BrokerSafetySwitch(
            portfolio_id=submission.plan.portfolio_id,
            scope_type="portfolio",
            scope_id=submission.plan.portfolio_id,
            broker_type=submission.broker_type,
            environment=submission.environment,
            switch_code="reconciliation_block",
            is_active=True,
            reason=reason,
            activated_at=now,
        )
        db.add(switch)
    else:
        switch.is_active = True
        switch.reason = reason
        switch.activated_at = now
        switch.deactivated_at = None
    write_audit(
        db,
        action="fx_conversion.broker_reconciliation_blocked",
        entity_type="fx_conversion_submission",
        entity_id=submission.id,
        user_id=submission.user_id,
        message="真实换汇成交与双币种 settled cash 无法自动对账，已激活安全阻断。",
        details={
            "plan_id": submission.plan_id,
            "broker_order_id": submission.broker_order_id,
            "reason": reason,
            "reservation_retained": submission.reservation_status == "active",
        },
    )


def _release_reservation(
    db: Session,
    *,
    submission: FxConversionSubmission,
) -> None:
    if submission.reservation_status != "active":
        return
    source = db.scalar(
        select(Account)
        .where(Account.id == submission.plan.source_account_id)
        .with_for_update()
    )
    if source is None:
        raise BrokerFxConversionError("来源账户不存在，无法释放真实换汇资金预占。")
    source.available_cash += submission.reserved_source_cash
    submission.reservation_status = "released"
    submission.reservation_released_at = now_china()


def _record_event(
    db: Session,
    *,
    submission: FxConversionSubmission,
    source_event_id: str,
    event_type: str,
    occurred_at: datetime,
    evidence: dict[str, object],
) -> FxConversionBrokerEvent:
    payload_hash = _canonical_hash(evidence)
    existing = db.scalar(
        select(FxConversionBrokerEvent).where(
            FxConversionBrokerEvent.submission_id == submission.id,
            FxConversionBrokerEvent.source_event_id == source_event_id,
        )
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise BrokerFxConversionConflictError("相同券商换汇事件 ID 的内容不一致。")
        return existing
    event = FxConversionBrokerEvent(
        submission=submission,
        user_id=submission.user_id,
        source_event_id=source_event_id[:180],
        event_type=event_type,
        payload_hash=payload_hash,
        evidence=evidence,
        occurred_at=occurred_at,
        received_at=now_china(),
        applied_at=now_china(),
    )
    db.add(event)
    db.flush()
    return event


def _ledger_amount(ledger: dict[str, object], currency: str) -> Decimal:
    entry = ledger.get(currency)
    if not isinstance(entry, dict):
        raise BrokerFxConversionError(f"券商 ledger 缺少 {currency} 记录。")
    value = entry.get("settled_cash")
    try:
        amount = Decimal(str(value))
    except (ValueError, TypeError) as exc:
        raise BrokerFxConversionError(f"券商 {currency} settled cash 无效。") from exc
    if not amount.is_finite():
        raise BrokerFxConversionError(f"券商 {currency} settled cash 不是有限值。")
    return amount.quantize(MONEY_QUANT)


def _lock_accounts(
    db: Session,
    plan: FxConversionPlan,
) -> tuple[Account, Account]:
    accounts = list(
        db.scalars(
            select(Account)
            .where(
                Account.portfolio_id == plan.portfolio_id,
                Account.id.in_([plan.source_account_id, plan.destination_account_id]),
            )
            .order_by(Account.id.asc())
            .with_for_update()
        )
    )
    by_id = {item.id: item for item in accounts}
    source = by_id.get(plan.source_account_id)
    destination = by_id.get(plan.destination_account_id)
    if source is None or destination is None:
        raise BrokerFxConversionError("真实换汇币种子账户不存在。")
    return source, destination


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
        raise BrokerFxConversionError("未找到该真实换汇计划。")
    return plan


def _lock_submission(
    db: Session,
    *,
    user_id: str | None,
    submission_id: str,
) -> FxConversionSubmission:
    statement = (
        select(FxConversionSubmission)
        .options(
            selectinload(FxConversionSubmission.plan),
            selectinload(FxConversionSubmission.events),
        )
        .where(FxConversionSubmission.id == submission_id)
    )
    if user_id is not None:
        statement = statement.where(FxConversionSubmission.user_id == user_id)
    submission = db.scalar(statement.with_for_update())
    if submission is None:
        raise BrokerFxConversionError("未找到该真实换汇提交。")
    return submission


def _get_submission(
    db: Session,
    *,
    user_id: str,
    submission_id: str,
) -> FxConversionSubmission:
    submission = db.scalar(
        select(FxConversionSubmission)
        .options(
            selectinload(FxConversionSubmission.plan),
            selectinload(FxConversionSubmission.events),
        )
        .where(
            FxConversionSubmission.id == submission_id,
            FxConversionSubmission.user_id == user_id,
        )
    )
    if submission is None:
        raise BrokerFxConversionError("未找到该真实换汇提交。")
    return submission


def _require_version(plan: FxConversionPlan, expected_version: int) -> None:
    if plan.review_version != expected_version:
        raise BrokerFxConversionConflictError("换汇计划状态已变化，请刷新后重试。")


def _require_quote_current(plan: FxConversionPlan) -> None:
    if ensure_china_timezone(plan.quote_expires_at) < now_china():
        raise BrokerFxConversionError("换汇报价已过期，请取消并创建新的换汇计划。")


def _client_order_id(plan_id: str, idempotency_key: str) -> str:
    suffix = hashlib.sha256(idempotency_key.encode()).hexdigest()[:20]
    return f"wqfx-{plan_id.replace('-', '')[:12]}-{suffix}"


def _canonical_hash(payload: Mapping[str, object]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
