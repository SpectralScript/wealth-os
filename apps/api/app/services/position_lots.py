from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Order,
    Position,
    PositionLot,
    Signal,
    StrategyVersion,
    Trade,
    TradeLotAllocation,
)

LOT_MODEL_VERSION = "position-lot-fifo-v1"
MONEY_QUANT = Decimal("0.0001")
QUANTITY_QUANT = Decimal("0.0001")
UNIT_COST_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")


class PositionLotError(ValueError):
    """持仓批次账本无法与成交或汇总持仓保持一致。"""


def resolve_signal_ownership_allocation(
    db: Session,
    *,
    source_type: str,
    source_id: str | None,
    market: str,
    symbol: str,
) -> list[dict[str, object]]:
    if source_type not in {"strategy_signal", "signal"} or source_id is None:
        return []
    signal = db.scalar(
        select(Signal)
        .options(selectinload(Signal.strategy_version).selectinload(StrategyVersion.strategy))
        .where(Signal.id == source_id)
    )
    if signal is None or signal.market != market or signal.symbol != symbol:
        return []
    strategy_version = signal.strategy_version
    return [
        {
            "weight": "1",
            "source_type": "strategy_signal",
            "source_id": signal.id,
            "strategy_id": strategy_version.strategy_id,
            "strategy_version_id": strategy_version.id,
            "strategy_run_id": signal.strategy_run_id,
            "strategy_code": strategy_version.strategy.code,
            "strategy_version": strategy_version.version,
        }
    ]


def normalize_ownership_allocation(
    allocation: list[dict[str, object]] | None,
) -> list[dict[str, object]]:
    if not allocation:
        return []
    result: list[dict[str, object]] = []
    total_weight = ZERO
    for item in allocation:
        weight = Decimal(str(item.get("weight", "0")))
        if weight <= ZERO:
            continue
        total_weight += weight
        result.append(
            {
                "weight": str(weight),
                "source_type": str(item.get("source_type") or "strategy"),
                "source_id": _optional_string(item.get("source_id")),
                "strategy_id": _optional_string(item.get("strategy_id")),
                "strategy_version_id": _optional_string(item.get("strategy_version_id")),
                "strategy_run_id": _optional_string(item.get("strategy_run_id")),
                "strategy_code": _optional_string(item.get("strategy_code")),
                "strategy_version": _optional_string(item.get("strategy_version")),
            }
        )
    if total_weight > Decimal("1.00000001"):
        raise PositionLotError("持仓归属权重合计不能超过 100%。")
    return result


def list_position_lots(
    db: Session,
    *,
    portfolio_id: str,
    account_id: str | None = None,
    instrument_id: str | None = None,
    status: str | None = "open",
) -> list[PositionLot]:
    query = select(PositionLot).where(PositionLot.portfolio_id == portfolio_id)
    if account_id is not None:
        query = query.where(PositionLot.account_id == account_id)
    if instrument_id is not None:
        query = query.where(PositionLot.instrument_id == instrument_id)
    if status is not None:
        query = query.where(PositionLot.status == status)
    return list(
        db.scalars(
            query.order_by(
                PositionLot.opened_at.asc(),
                PositionLot.created_at.asc(),
                PositionLot.id.asc(),
            )
        )
    )


def apply_trade_to_lot_ledger(
    db: Session,
    *,
    order: Order,
    trade: Trade,
) -> list[TradeLotAllocation]:
    if trade.instrument_id is None:
        raise PositionLotError("成交缺少永久证券标识，无法更新持仓批次账本。")
    db.flush()
    if trade.side == "buy":
        allocations = _open_trade_lots(db, order=order, trade=trade)
    elif trade.side == "sell":
        allocations = _close_trade_lots_fifo(db, order=order, trade=trade)
    else:
        raise PositionLotError("持仓批次账本只支持买入或卖出成交。")
    db.flush()
    return allocations


def remaining_lot_cost_basis(
    db: Session,
    *,
    account_id: str,
    instrument_id: str,
) -> Decimal:
    value = db.scalar(
        select(func.coalesce(func.sum(PositionLot.remaining_cost_basis), 0)).where(
            PositionLot.account_id == account_id,
            PositionLot.instrument_id == instrument_id,
            PositionLot.status == "open",
        )
    )
    return Decimal(str(value)).quantize(MONEY_QUANT)


def _open_trade_lots(
    db: Session,
    *,
    order: Order,
    trade: Trade,
) -> list[TradeLotAllocation]:
    plan = order.order_plan
    ownership = normalize_ownership_allocation(plan.ownership_allocation)
    total_weight = sum((Decimal(str(item["weight"])) for item in ownership), ZERO)
    if total_weight < Decimal("0.99999999"):
        ownership.append(
            {
                "weight": str(Decimal("1") - total_weight),
                "source_type": plan.source_type,
                "source_id": plan.source_id,
                "strategy_id": None,
                "strategy_version_id": None,
                "strategy_run_id": None,
                "strategy_code": None,
                "strategy_version": None,
            }
        )
    total_cost_basis = (trade.gross_amount + trade.fee).quantize(MONEY_QUANT)
    allocations: list[TradeLotAllocation] = []
    remaining_quantity = trade.quantity
    remaining_cost_basis = total_cost_basis
    remaining_fee = trade.fee
    effective_items = [item for item in ownership if Decimal(str(item["weight"])) > ZERO]
    for index, item in enumerate(effective_items):
        is_last = index == len(effective_items) - 1
        weight = Decimal(str(item["weight"]))
        quantity = (
            remaining_quantity
            if is_last
            else min(
                remaining_quantity,
                (trade.quantity * weight).quantize(QUANTITY_QUANT),
            )
        )
        if quantity <= ZERO:
            continue
        cost_basis = (
            remaining_cost_basis
            if is_last
            else (total_cost_basis * quantity / trade.quantity).quantize(MONEY_QUANT)
        )
        fee = (
            remaining_fee
            if is_last
            else (trade.fee * quantity / trade.quantity).quantize(MONEY_QUANT)
        )
        lot = PositionLot(
            portfolio_id=trade.portfolio_id,
            account_id=trade.account_id,
            instrument_id=trade.instrument_id,
            opened_by_trade_id=trade.id,
            source_type=str(item["source_type"]),
            source_id=_optional_string(item.get("source_id")),
            strategy_id=_optional_string(item.get("strategy_id")),
            strategy_version_id=_optional_string(item.get("strategy_version_id")),
            strategy_run_id=_optional_string(item.get("strategy_run_id")),
            strategy_code=_optional_string(item.get("strategy_code")),
            strategy_version=_optional_string(item.get("strategy_version")),
            opened_at=trade.traded_at,
            original_quantity=quantity,
            remaining_quantity=quantity,
            unit_cost=(cost_basis / quantity).quantize(UNIT_COST_QUANT),
            original_cost_basis=cost_basis,
            remaining_cost_basis=cost_basis,
            currency=trade.currency,
            status="open",
            provenance={
                "model_version": LOT_MODEL_VERSION,
                "order_id": order.id,
                "order_plan_id": plan.id,
                "plan_source_type": plan.source_type,
                "plan_source_id": plan.source_id,
                "ownership_weight": str(weight),
            },
        )
        allocation = TradeLotAllocation(
            trade=trade,
            position_lot=lot,
            allocation_type="open",
            quantity=quantity,
            cost_basis=cost_basis,
            proceeds=ZERO,
            fee=fee,
            realized_pnl=ZERO,
            provenance={
                "model_version": LOT_MODEL_VERSION,
                "method": "ownership_weight",
            },
        )
        db.add(lot)
        db.add(allocation)
        allocations.append(allocation)
        remaining_quantity -= quantity
        remaining_cost_basis -= cost_basis
        remaining_fee -= fee
    if remaining_quantity != ZERO or remaining_cost_basis != ZERO:
        raise PositionLotError("买入成交的持仓归属拆分未能守恒。")
    return allocations


def _close_trade_lots_fifo(
    db: Session,
    *,
    order: Order,
    trade: Trade,
) -> list[TradeLotAllocation]:
    assert trade.instrument_id is not None
    _ensure_position_lot_coverage(db, order=order)
    lots = list(
        db.scalars(
            select(PositionLot)
            .where(
                PositionLot.account_id == trade.account_id,
                PositionLot.instrument_id == trade.instrument_id,
                PositionLot.status == "open",
                PositionLot.remaining_quantity > ZERO,
            )
            .order_by(
                PositionLot.opened_at.asc(),
                PositionLot.created_at.asc(),
                PositionLot.id.asc(),
            )
            .with_for_update()
        )
    )
    available = sum((lot.remaining_quantity for lot in lots), ZERO)
    if available < trade.quantity:
        raise PositionLotError("持仓批次数量不足，无法按 FIFO 核销卖出成交。")

    allocations: list[TradeLotAllocation] = []
    remaining_quantity = trade.quantity
    remaining_proceeds = trade.gross_amount
    remaining_fee = trade.fee
    for lot in lots:
        if remaining_quantity <= ZERO:
            break
        quantity = min(remaining_quantity, lot.remaining_quantity)
        is_last = quantity == remaining_quantity
        prior_lot_quantity = lot.remaining_quantity
        cost_basis = (
            lot.remaining_cost_basis
            if quantity == prior_lot_quantity
            else (lot.remaining_cost_basis * quantity / prior_lot_quantity).quantize(MONEY_QUANT)
        )
        proceeds = (
            remaining_proceeds
            if is_last
            else (trade.gross_amount * quantity / trade.quantity).quantize(MONEY_QUANT)
        )
        fee = (
            remaining_fee
            if is_last
            else (trade.fee * quantity / trade.quantity).quantize(MONEY_QUANT)
        )
        realized_pnl = (proceeds - fee - cost_basis).quantize(MONEY_QUANT)
        lot.remaining_quantity -= quantity
        lot.remaining_cost_basis -= cost_basis
        if lot.remaining_quantity == ZERO:
            lot.remaining_cost_basis = ZERO
            lot.status = "closed"
        allocation = TradeLotAllocation(
            trade=trade,
            position_lot=lot,
            allocation_type="close",
            quantity=quantity,
            cost_basis=cost_basis,
            proceeds=proceeds,
            fee=fee,
            realized_pnl=realized_pnl,
            provenance={
                "model_version": LOT_MODEL_VERSION,
                "method": "FIFO",
                "disposition_source_type": order.order_plan.source_type,
                "disposition_source_id": order.order_plan.source_id,
            },
        )
        db.add(allocation)
        allocations.append(allocation)
        remaining_quantity -= quantity
        remaining_proceeds -= proceeds
        remaining_fee -= fee
    if remaining_quantity != ZERO or remaining_proceeds != ZERO or remaining_fee != ZERO:
        raise PositionLotError("卖出成交的持仓批次核销未能守恒。")
    return allocations


def _ensure_position_lot_coverage(db: Session, *, order: Order) -> None:
    if order.instrument_id is None:
        raise PositionLotError("订单缺少永久证券标识。")
    position = db.scalar(
        select(Position).where(
            Position.account_id == order.account_id,
            Position.instrument_id == order.instrument_id,
        )
    )
    if position is None:
        position = db.scalar(
            select(Position).where(
                Position.account_id == order.account_id,
                Position.instrument_id.is_(None),
                Position.market == order.market,
                Position.symbol == order.symbol,
            )
        )
        if position is not None:
            position.instrument_id = order.instrument_id
            db.flush()
    if position is None or position.quantity <= ZERO:
        return
    open_quantity = db.scalar(
        select(func.coalesce(func.sum(PositionLot.remaining_quantity), 0)).where(
            PositionLot.account_id == order.account_id,
            PositionLot.instrument_id == order.instrument_id,
            PositionLot.status == "open",
        )
    )
    covered_quantity = Decimal(str(open_quantity))
    if covered_quantity > position.quantity:
        raise PositionLotError("持仓批次数量大于汇总持仓，请先完成账本对账。")
    gap = position.quantity - covered_quantity
    if gap <= ZERO:
        return
    cost_basis = (gap * position.average_cost).quantize(MONEY_QUANT)
    db.add(
        PositionLot(
            portfolio_id=position.portfolio_id,
            account_id=position.account_id,
            instrument_id=order.instrument_id,
            opened_by_trade_id=None,
            source_type="unassigned_position",
            source_id=position.id,
            opened_at=position.created_at,
            original_quantity=gap,
            remaining_quantity=gap,
            unit_cost=position.average_cost.quantize(UNIT_COST_QUANT),
            original_cost_basis=cost_basis,
            remaining_cost_basis=cost_basis,
            currency=order.account.currency,
            status="open",
            provenance={
                "model_version": LOT_MODEL_VERSION,
                "backfill": "runtime_position_gap",
                "position_id": position.id,
            },
        )
    )
    db.flush()


def _optional_string(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None
