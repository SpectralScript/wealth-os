from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.models import BrokerOrderEvent, BrokerSafetySwitch, Order, Trade
from app.orders.state_machine import transition_order, transition_order_plan
from app.schemas.broker import BrokerOrderEventCreate
from app.services.auth import write_audit
from app.services.orders import (
    MONEY_QUANT,
    ZERO,
    apply_trade_to_account,
    apply_trade_to_position,
    consume_order_reservation,
    release_order_reservation,
    validate_trade_cash,
    validate_trade_cash_with_reservation,
    validate_trade_position,
)
from app.services.position_lots import apply_trade_to_lot_ledger


class BrokerEventError(ValueError):
    """券商事件无法安全关联或应用到内部账本。"""


def ingest_broker_order_event(
    db: Session,
    *,
    order: Order,
    payload: BrokerOrderEventCreate,
) -> BrokerOrderEvent:
    locked_order = db.scalar(select(Order).where(Order.id == order.id).with_for_update())
    if locked_order is None:
        raise BrokerEventError("未找到券商事件对应的订单。")
    order = locked_order
    if order.broker_type == "simulated":
        raise BrokerEventError("simulated 订单不接收外部券商事件。")
    if not order.broker_order_id:
        raise BrokerEventError("订单缺少券商订单号，无法关联外部事件。")
    _validate_event_shape(order=order, payload=payload)

    payload_hash = _payload_hash(payload)
    existing = db.scalar(
        select(BrokerOrderEvent).where(
            BrokerOrderEvent.user_id == order.user_id,
            BrokerOrderEvent.broker_type == order.broker_type,
            BrokerOrderEvent.environment == order.environment,
            BrokerOrderEvent.broker_order_id == order.broker_order_id,
            BrokerOrderEvent.event_id == payload.event_id,
        )
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise BrokerEventError("相同券商 event_id 的事件内容不一致。")
        return existing

    received_at = now_china()
    event = BrokerOrderEvent(
        user_id=order.user_id,
        portfolio_id=order.portfolio_id,
        account_id=order.account_id,
        order_id=order.id,
        broker_type=order.broker_type,
        environment=order.environment,
        broker_order_id=order.broker_order_id,
        event_id=payload.event_id,
        event_type=payload.event_type,
        broker_status=payload.broker_status,
        execution_id=payload.execution_id,
        cumulative_filled_quantity=payload.cumulative_filled_quantity,
        last_fill_quantity=payload.last_fill_quantity,
        fill_price=payload.fill_price,
        commission=payload.commission,
        tax=payload.tax,
        currency=payload.currency,
        occurred_at=payload.occurred_at,
        received_at=received_at,
        payload_hash=payload_hash,
        raw_payload=payload.raw_payload,
        apply_status="received",
    )
    db.add(event)
    db.flush()

    if _event_waits_for_gap(order=order, event=event):
        event.apply_status = "pending"
        event.apply_error = "券商事件累计成交量领先于内部账本，已持久化并等待前序事件。"
        write_audit(
            db,
            action="orders.broker_event_buffered",
            entity_type="order",
            entity_id=order.id,
            user_id=order.user_id,
            message="券商乱序事件已持久化，等待前序回报。",
            details={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "execution_id": event.execution_id,
                "internal_filled_quantity": str(order.filled_quantity),
                "event_cumulative_filled_quantity": str(event.cumulative_filled_quantity),
            },
        )
        db.flush()
        db.refresh(event)
        return event

    _apply_event(db, order=order, event=event)
    _replay_pending_events(db, order=order)
    db.flush()
    db.refresh(event)
    return event


def _apply_event(
    db: Session,
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> None:
    if event.event_type in {"partial_fill", "filled"}:
        _apply_fill(db, order=order, event=event)
    elif event.event_type == "canceled":
        _apply_cancel(db, order=order, event=event)
    elif event.event_type == "rejected":
        _apply_rejection(db, order=order, event=event)
    else:
        _apply_status(order=order, event=event)

    order.broker_status = event.broker_status
    order.broker_last_event_at = _latest_event_time(
        order.broker_last_event_at,
        event.occurred_at,
    )
    event.apply_status = "applied"
    event.apply_error = None
    event.applied_at = now_china()
    write_audit(
        db,
        action="orders.broker_event_applied",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="券商订单事件已幂等摄取并应用。",
        details={
            "broker_type": order.broker_type,
            "environment": order.environment,
            "broker_order_id": order.broker_order_id,
            "event_id": event.event_id,
            "event_type": event.event_type,
            "broker_status": event.broker_status,
            "execution_id": event.execution_id,
            "filled_quantity": str(order.filled_quantity),
            "remaining_quantity": str(order.remaining_quantity),
            "reservation_status": order.reservation_status,
        },
    )
    db.flush()


def _replay_pending_events(
    db: Session,
    *,
    order: Order,
) -> None:
    while True:
        pending_events = list(
            db.scalars(
                select(BrokerOrderEvent)
                .where(
                    BrokerOrderEvent.order_id == order.id,
                    BrokerOrderEvent.apply_status == "pending",
                )
                .order_by(
                    BrokerOrderEvent.cumulative_filled_quantity.asc(),
                    BrokerOrderEvent.occurred_at.asc(),
                    BrokerOrderEvent.created_at.asc(),
                    BrokerOrderEvent.id.asc(),
                )
            )
        )
        next_event = next(
            (
                pending_event
                for pending_event in pending_events
                if _event_is_next(order=order, event=pending_event)
            ),
            None,
        )
        if next_event is None:
            return
        try:
            with db.begin_nested():
                _apply_event(db, order=order, event=next_event)
        except (BrokerEventError, ValueError) as exc:
            db.refresh(order)
            db.refresh(next_event)
            next_event.apply_status = "failed"
            next_event.apply_error = str(exc)
            _activate_broker_event_block(
                db,
                order=order,
                event=next_event,
                error=str(exc),
            )
            write_audit(
                db,
                action="orders.broker_event_apply_failed",
                entity_type="order",
                entity_id=order.id,
                user_id=order.user_id,
                message="券商乱序事件补齐后仍无法安全应用。",
                details={
                    "event_id": next_event.event_id,
                    "event_type": next_event.event_type,
                    "apply_error": str(exc),
                },
            )
            db.flush()


def _activate_broker_event_block(
    db: Session,
    *,
    order: Order,
    event: BrokerOrderEvent,
    error: str,
) -> None:
    safety_switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == "portfolio",
            BrokerSafetySwitch.scope_id == order.portfolio_id,
            BrokerSafetySwitch.broker_type == order.broker_type,
            BrokerSafetySwitch.environment == order.environment,
            BrokerSafetySwitch.switch_code == "broker_event_block",
        )
    )
    now = now_china()
    reason = f"券商事件 {event.event_id} 补齐后仍无法应用：{error}"
    if safety_switch is None:
        safety_switch = BrokerSafetySwitch(
            portfolio_id=order.portfolio_id,
            scope_type="portfolio",
            scope_id=order.portfolio_id,
            broker_type=order.broker_type,
            environment=order.environment,
            switch_code="broker_event_block",
            is_active=True,
            reason=reason,
            activated_at=now,
        )
        db.add(safety_switch)
        return
    safety_switch.is_active = True
    safety_switch.reason = reason
    safety_switch.activated_at = now
    safety_switch.deactivated_at = None


def _validate_event_shape(
    *,
    order: Order,
    payload: BrokerOrderEventCreate,
) -> None:
    if payload.cumulative_filled_quantity > order.quantity:
        raise BrokerEventError("券商累计成交数量超过订单数量。")
    if payload.event_type in {"partial_fill", "filled"}:
        if payload.execution_id is None or payload.fill_price is None:
            raise BrokerEventError("券商成交事件必须包含 execution_id 和成交价。")
        if payload.last_fill_quantity <= ZERO:
            raise BrokerEventError("券商成交事件的本次成交数量必须大于 0。")
        if payload.cumulative_filled_quantity < payload.last_fill_quantity:
            raise BrokerEventError("券商累计成交数量不能小于本次成交数量。")
    elif payload.last_fill_quantity != ZERO:
        raise BrokerEventError("非成交券商事件的本次成交数量必须为 0。")


def _event_waits_for_gap(
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> bool:
    if event.event_type in {"partial_fill", "filled"}:
        expected_cumulative = order.filled_quantity + event.last_fill_quantity
        return event.cumulative_filled_quantity > expected_cumulative
    return event.cumulative_filled_quantity > order.filled_quantity


def _event_is_next(
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> bool:
    if event.event_type in {"partial_fill", "filled"}:
        return event.cumulative_filled_quantity == order.filled_quantity + event.last_fill_quantity
    return event.cumulative_filled_quantity == order.filled_quantity


def _latest_event_time(
    current: datetime | None,
    candidate: datetime,
) -> datetime:
    if current is None:
        return candidate
    if ensure_china_timezone(candidate) >= ensure_china_timezone(current):
        return candidate
    return current


def _apply_fill(
    db: Session,
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> None:
    if order.status not in {"submitted", "partially_filled", "cancel_pending"}:
        raise BrokerEventError("只有活动订单可以应用券商成交回报。")
    if event.execution_id is None or event.fill_price is None:
        raise BrokerEventError("券商成交事件必须包含 execution_id 和成交价。")
    if event.last_fill_quantity <= ZERO:
        raise BrokerEventError("券商成交事件的本次成交数量必须大于 0。")

    existing_trade = db.scalar(
        select(Trade).where(
            Trade.broker_type == order.broker_type,
            Trade.execution_id == event.execution_id,
        )
    )
    if existing_trade is not None:
        if existing_trade.order_id != order.id:
            raise BrokerEventError("券商 execution_id 已被其它订单使用。")
        if event.cumulative_filled_quantity != order.filled_quantity:
            raise BrokerEventError("重复成交事件的累计成交数量与内部账本不一致。")
        return

    expected_cumulative = order.filled_quantity + event.last_fill_quantity
    if event.cumulative_filled_quantity != expected_cumulative:
        raise BrokerEventError("券商成交事件不是当前内部状态的下一笔连续回报，必须先补齐缺失事件。")
    if expected_cumulative > order.quantity:
        raise BrokerEventError("券商累计成交数量超过订单数量。")

    reference_price = order.limit_price or event.fill_price
    gross_amount = (event.last_fill_quantity * event.fill_price).quantize(MONEY_QUANT)
    fee = (event.commission + event.tax).quantize(MONEY_QUANT)
    reference_amount = event.last_fill_quantity * reference_price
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
        broker_type=order.broker_type,
        execution_id=event.execution_id,
        instrument_id=order.instrument_id,
        market=order.market,
        symbol=order.symbol,
        side=order.side,
        quantity=event.last_fill_quantity,
        reference_price=reference_price,
        price=event.fill_price,
        amount=gross_amount,
        gross_amount=gross_amount,
        commission=event.commission,
        tax=event.tax,
        fee=fee,
        fee_breakdown=[
            {
                "code": "broker_commission",
                "name": "券商回报佣金",
                "category": "commission",
                "basis": "broker_reported",
                "amount": str(event.commission.quantize(MONEY_QUANT)),
            },
            {
                "code": "broker_tax",
                "name": "券商回报税费",
                "category": "tax",
                "basis": "broker_reported",
                "amount": str(event.tax.quantize(MONEY_QUANT)),
            },
        ],
        slippage=slippage,
        net_cash_effect=net_cash_effect,
        cost_model_version="broker-reported-v1",
        currency=event.currency,
        traded_at=event.occurred_at,
    )
    validate_trade_position(db, order=order, trade=trade)
    validate_trade_cash_with_reservation(order=order, trade=trade)
    is_final_fill = expected_cumulative == order.quantity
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
    order.filled_quantity = expected_cumulative
    order.remaining_quantity = order.quantity - expected_cumulative
    order.average_fill_price = (
        (
            order.average_fill_price * previous_filled_quantity
            + event.fill_price * event.last_fill_quantity
        )
        / expected_cumulative
    ).quantize(MONEY_QUANT)
    if is_final_fill:
        order.status = transition_order(order.status, "filled")
        order.filled_at = event.occurred_at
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


def _apply_cancel(
    db: Session,
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> None:
    if event.cumulative_filled_quantity != order.filled_quantity:
        raise BrokerEventError("券商撤单回报的累计成交数量与内部账本不一致。")
    if order.status not in {"submitted", "partially_filled", "cancel_pending"}:
        raise BrokerEventError("只有活动订单可以应用券商撤单回报。")
    release_order_reservation(db, order=order)
    order.status = transition_order(order.status, "canceled")
    order.canceled_at = event.occurred_at
    order.order_plan.status = transition_order_plan(
        order.order_plan.status,
        "canceled",
    )


def _apply_rejection(
    db: Session,
    *,
    order: Order,
    event: BrokerOrderEvent,
) -> None:
    if event.cumulative_filled_quantity != order.filled_quantity:
        raise BrokerEventError("券商拒单回报的累计成交数量与内部账本不一致。")
    if order.filled_quantity > ZERO:
        _apply_cancel(db, order=order, event=event)
        order.rejection_reason = "券商拒绝剩余未成交数量。"
        return
    if order.status not in {"submitted", "cancel_pending"}:
        raise BrokerEventError("只有已提交订单可以应用券商拒单回报。")
    release_order_reservation(db, order=order)
    order.status = transition_order(order.status, "rejected")
    order.order_plan.status = transition_order_plan(
        order.order_plan.status,
        "rejected",
    )
    order.rejection_reason = "券商拒绝订单。"


def _apply_status(*, order: Order, event: BrokerOrderEvent) -> None:
    if event.cumulative_filled_quantity != order.filled_quantity:
        raise BrokerEventError("券商状态回报的累计成交数量与内部账本不一致。")


def _payload_hash(payload: BrokerOrderEventCreate) -> str:
    canonical = json.dumps(
        payload.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
