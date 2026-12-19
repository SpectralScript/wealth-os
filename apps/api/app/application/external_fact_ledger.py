"""真实账本对账影像、已核对成本批次和结清投影。"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone
from app.domain.external_facts import FactRow, LedgerImage, LedgerLot, LedgerPosition
from app.domain.portfolio_opening import MONEY_STEP, UNIT_COST_STEP
from app.models import Account, Position, PositionLot
from app.services.position_lots import PositionLotError, plan_fifo_consumption

ZERO = Decimal(0)
SOURCE = "external_fact_import"


def read_ledger(
    db: Session, account: Account, *, max_positions: int | None = None, max_lots: int | None = None
) -> LedgerImage:
    position_query = (
        select(Position)
        .where(Position.account_id == account.id, Position.quantity != ZERO)
        .order_by(Position.instrument_id, Position.id)
    )
    rows = db.scalars(
        position_query.limit(max_positions + 1 if max_positions is not None else None)
    ).all()
    if max_positions is not None and len(rows) > max_positions:
        raise PositionLotError(f"当前估值最多支持 {max_positions} 项非零持仓。")
    if any(row.instrument_id is None for row in rows):
        raise PositionLotError("当前持仓存在缺少正式证券身份的记录，请先核对账本。")
    lot_query = (
        select(PositionLot)
        .where(PositionLot.account_id == account.id, PositionLot.status == "open")
        .order_by(PositionLot.opened_at, PositionLot.created_at, PositionLot.id)
    )
    lots = db.scalars(lot_query.limit(max_lots + 1 if max_lots is not None else None)).all()
    if max_lots is not None and len(lots) > max_lots:
        raise PositionLotError(f"当前估值最多读取 {max_lots} 个开放成本批次。")
    return LedgerImage(
        cash_balance=account.cash_balance,
        available_cash=account.available_cash,
        positions=[LedgerPosition.model_validate(row, from_attributes=True) for row in rows],
        lots=[
            LedgerLot(
                id=row.id,
                instrument_id=row.instrument_id,
                opened_at=ensure_china_timezone(row.opened_at),
                created_at=ensure_china_timezone(row.created_at),
                original_quantity=row.original_quantity,
                original_cost_basis=row.original_cost_basis,
                remaining_quantity=row.remaining_quantity,
                remaining_cost_basis=row.remaining_cost_basis,
            )
            for row in lots
        ],
    )


def position_quantities(image: LedgerImage) -> dict[str, tuple[Decimal, Decimal]]:
    return {row.instrument_id: (row.quantity, row.available_quantity) for row in image.positions}


@dataclass(frozen=True)
class LedgerPlan:
    after: LedgerImage
    allocations: list[dict[str, object]]
    bought: list[LedgerLot]


def apply_confirmed_shares(
    db: Session, before: LedgerImage, rows: list[FactRow]
) -> list[dict[str, object]]:
    """仅复核同日到账、登记日批次未变的现金加送转权益。保留原总成本与可卖数。"""
    from app.models.ledger import PositionLotLedgerSnapshot

    changes = []
    for row in rows:
        data = row.normalized_data
        if row.record_type != "corporate_action" or not data.get("share_snapshot"):
            continue
        instrument = str(data["instrument_id"])
        if any(
            r.record_type == "trade" and r.normalized_data["instrument_id"] == instrument
            for r in rows
        ):
            raise PositionLotError("送转到账日该证券同时有成交，请先核对批次。")
        original = {
            lot_id: quantity
            for lot_id, quantity in db.execute(
                select(
                    PositionLotLedgerSnapshot.source_position_lot_id,
                    PositionLotLedgerSnapshot.remaining_quantity,
                ).where(
                    PositionLotLedgerSnapshot.ledger_snapshot_id == data["share_snapshot"],
                    PositionLotLedgerSnapshot.source_account_id == data["share_account"],
                    PositionLotLedgerSnapshot.instrument_id == instrument,
                    PositionLotLedgerSnapshot.remaining_quantity > 0,
                )
            )
        }
        lots = [lot for lot in before.lots if lot.instrument_id == instrument]
        basis = Decimal(str(data["share_basis"]))
        if (
            not lots
            or sum(original.values()) != basis
            or original != {lot.id: lot.remaining_quantity for lot in lots}
        ):
            raise PositionLotError("登记日至到账日持仓批次已变化，暂停送转入账。")
        shares = Decimal(str(data["actual_share_quantity"]))
        pos = next(p for p in before.positions if p.instrument_id == instrument)
        if pos.quantity != basis or basis + shares > 10**8:
            raise PositionLotError("登记日持仓与到账前数量不符或送转后数量超限。")
        left = shares
        for i, lot in enumerate(lots):
            delta = (
                left
                if i == len(lots) - 1
                else (shares * lot.remaining_quantity / basis).quantize(Decimal(".0001"))
            )
            if delta < 0 or delta > left:
                raise PositionLotError("送转数量无法按登记日批次分配。")
            lot.original_quantity += delta
            lot.remaining_quantity += delta
            left -= delta
            changes.append(
                {
                    "row_number": row.row_number,
                    "source_row_hash": row.source_row_hash,
                    "lot_id": lot.id,
                    "side": "share_delivery",
                    "quantity": str(delta),
                    "cost_basis": "0",
                }
            )
        pos.quantity += shares
        pos.average_cost = (sum(lot.remaining_cost_basis for lot in lots) / pos.quantity).quantize(
            MONEY_STEP
        )
        pos.market_value = (pos.quantity * pos.last_price).quantize(MONEY_STEP)
        if pos.average_cost <= 0 or pos.market_value > 10**12:
            raise PositionLotError("送转后的成本或市值超出支持范围。")
    return changes


def same_day_trading(symbol: str) -> bool:
    return symbol.upper().split(".")[0] == "511010"


def sellable_on(image: LedgerImage, day: date) -> dict[str, Decimal]:
    """按剩余批次计算，日内卖出已由先进先出扣除。"""
    locked: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for lot in image.lots:
        if ensure_china_timezone(lot.opened_at).date() >= day:
            locked[lot.instrument_id] += lot.remaining_quantity
    return {
        p.instrument_id: p.quantity
        if same_day_trading(p.symbol)
        else p.quantity - locked[p.instrument_id]
        for p in image.positions
    }


def plan_bookkeeping(
    before: LedgerImage,
    *,
    identity: str,
    cash_balance: Decimal,
    available_cash: Decimal,
    trades: list[FactRow],
    closing: list[LedgerPosition] | None = None,
    origins: dict[int, str] | None = None,
) -> LedgerPlan:
    lots = [lot.model_copy() for lot in before.lots]
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for lot in lots:
        totals[lot.instrument_id] += lot.remaining_quantity
    if dict(totals) != {key: value[0] for key, value in position_quantities(before).items()}:
        raise PositionLotError("当前持仓与开放成本批次的数量不一致。")
    allocations: list[dict[str, object]] = []
    bought: list[LedgerLot] = []
    automatic = {
        str(t.normalized_data["instrument_id"])
        for t in trades
        if t.normalized_data.get("auto_sellable") and id(t) not in (origins or {})
    }
    ordered_trades = sorted(trades, key=lambda item: (_trade_time(item), item.row_number))
    for trade in ordered_trades:
        origin = (origins or {}).get(id(trade), identity)
        data = trade.normalized_data
        instrument = str(data["instrument_id"])
        quantity = Decimal(str(data["quantity"]))
        if data["side"] == "buy":
            cost = Decimal(str(data["gross_amount"])) + Decimal(str(data["fee"]))
            traded_at = _trade_time(trade)
            lot = LedgerLot(
                id=str(uuid5(NAMESPACE_URL, f"wealth-os:{origin}:{trade.source_row_hash}")),
                instrument_id=instrument,
                opened_at=traded_at,
                created_at=traded_at,
                original_quantity=quantity,
                original_cost_basis=cost,
                remaining_quantity=quantity,
                remaining_cost_basis=cost,
            )
            lots.append(lot)
            if origin == identity:
                bought.append(lot)
            quantity_costs = [(lot, quantity, cost)]
        else:
            inventory = sorted(
                (
                    lot
                    for lot in lots
                    if lot.instrument_id == instrument and lot.remaining_quantity > ZERO
                ),
                key=lambda lot: (lot.opened_at, lot.created_at, lot.id),
            )
            if instrument in automatic and not same_day_trading(str(data["symbol"])):
                inventory = [
                    lot
                    for lot in inventory
                    if ensure_china_timezone(lot.opened_at).date() < trade.record_date
                ]
                if sum(lot.remaining_quantity for lot in inventory) < quantity:
                    raise PositionLotError(
                        f"{data['symbol']} 卖出超过当日可卖数量，当日买入的股票下一交易日才可卖出。"
                    )
            quantity_costs = plan_fifo_consumption(inventory, quantity)
            for lot, consumed, cost in quantity_costs:
                lot.remaining_quantity -= consumed
                lot.remaining_cost_basis -= cost
        allocations.extend(
            {
                **({"applies_to": origin} if origin != identity else {}),
                "row_number": trade.row_number,
                "source_row_hash": trade.source_row_hash,
                "lot_id": lot.id,
                "side": data["side"],
                "quantity": str(units),
                "cost_basis": str(cost),
            }
            for lot, units, cost in quantity_costs
        )
    open_lots = sorted(
        (lot for lot in lots if lot.remaining_quantity > ZERO),
        key=lambda lot: (lot.opened_at, lot.created_at, lot.id),
    )
    quantity_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cost_by_instrument: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for lot in open_lots:
        quantity_by_instrument[lot.instrument_id] += lot.remaining_quantity
        cost_by_instrument[lot.instrument_id] += lot.remaining_cost_basis
    if closing is None:
        closing = _manual_positions(
            before, ordered_trades, quantity_by_instrument, cost_by_instrument
        )
    if dict(quantity_by_instrument) != {row.instrument_id: row.quantity for row in closing}:
        raise PositionLotError("账单期末持仓与复核后的成本批次数量不一致。")
    for row in closing:
        expected = (cost_by_instrument[row.instrument_id] / row.quantity).quantize(MONEY_STEP)
        if row.average_cost != expected:
            raise PositionLotError(
                f"{row.market}:{row.symbol} 的期末单位成本与批次及费用明细不一致，"
                f"账本为 {expected}，请核对成交费用和期末成本。"
            )
    return LedgerPlan(
        LedgerImage(
            cash_balance=cash_balance,
            available_cash=available_cash,
            positions=sorted(closing, key=lambda row: row.instrument_id),
            lots=open_lots,
        ),
        allocations,
        bought,
    )


def _manual_positions(
    before: LedgerImage,
    trades: list[FactRow],
    quantities: dict[str, Decimal],
    costs: dict[str, Decimal],
) -> list[LedgerPosition]:
    previous = {row.instrument_id: row for row in before.positions}
    latest_trade = {
        str(row.normalized_data["instrument_id"]): row.normalized_data for row in trades
    }
    rows = []
    for instrument, trade_data in latest_trade.items():
        available = Decimal(str(trade_data["available_quantity"]))
        if available > quantities.get(instrument, ZERO):
            raise PositionLotError(
                f"{trade_data['symbol']} 的可卖数量高于账本持仓，请核对券商可卖数量。"
            )
    for instrument, quantity in quantities.items():
        prior = previous.get(instrument)
        data = latest_trade.get(instrument)
        if data is None:
            assert prior is not None
            rows.append(prior.model_copy())
            continue
        price = Decimal(str(data["price"]))
        if quantity > 10**8 or costs[instrument] > 10**12 or quantity * price > 10**12:
            raise PositionLotError(f"{data['symbol']} 的持仓金额或数量超出支持范围。")
        rows.append(
            LedgerPosition(
                instrument_id=instrument,
                market=str(data["market"]),
                symbol=str(data["symbol"]),
                quantity=quantity,
                available_quantity=Decimal(str(data["available_quantity"])),
                average_cost=(costs[instrument] / quantity).quantize(MONEY_STEP),
                last_price=price,
                market_value=(quantity * price).quantize(MONEY_STEP),
                industry=prior.industry if prior else None,
            )
        )
    return rows


def _trade_time(trade: FactRow) -> datetime:
    return ensure_china_timezone(datetime.fromisoformat(str(trade.normalized_data["traded_at"])))


def project_ledger(
    db: Session,
    account: Account,
    before: LedgerImage,
    after: LedgerImage,
    *,
    origin_id: str,
    bought: list[LedgerLot],
    reverse: bool = False,
) -> None:
    positions = {
        row.instrument_id: row
        for row in db.scalars(select(Position).where(Position.account_id == account.id))
    }
    for row in after.positions:
        existing = positions.pop(row.instrument_id, None)
        if existing is None:
            db.add(
                Position(
                    portfolio_id=account.portfolio_id, account_id=account.id, **row.model_dump()
                )
            )
        else:
            for field, value in row.model_dump(exclude={"instrument_id"}).items():
                setattr(existing, field, value)
    for item in positions.values():
        db.delete(item)

    fact_lots = {lot.id: lot for lot in after.lots}
    involved = {lot.id for lot in before.lots} | set(fact_lots)
    current = {
        lot.id: lot
        for lot in db.scalars(
            select(PositionLot).where(
                PositionLot.account_id == account.id, PositionLot.id.in_(involved)
            )
        )
    }
    if reverse:
        current.update(
            {
                lot.id: lot
                for lot in db.scalars(
                    select(PositionLot).where(
                        PositionLot.account_id == account.id,
                        PositionLot.source_type == SOURCE,
                        PositionLot.source_id == origin_id,
                    )
                )
            }
        )
    for identity, lot_row in current.items():
        state = fact_lots.pop(identity, None)
        if state is None:
            lot_row.remaining_quantity = ZERO
            lot_row.remaining_cost_basis = ZERO
            lot_row.status = (
                "reversed"
                if reverse and lot_row.source_type == SOURCE and lot_row.source_id == origin_id
                else "closed"
            )
        else:
            if lot_row.original_quantity != state.original_quantity:
                lot_row.original_quantity = state.original_quantity
                lot_row.unit_cost = (state.original_cost_basis / state.original_quantity).quantize(
                    UNIT_COST_STEP
                )
            lot_row.remaining_quantity = state.remaining_quantity
            lot_row.remaining_cost_basis = state.remaining_cost_basis
            lot_row.status = "open"
    if reverse and fact_lots:
        raise PositionLotError("部分原批次不存在，无法安全冲销。")
    for lot in bought:
        db.add(
            PositionLot(
                id=lot.id,
                portfolio_id=account.portfolio_id,
                account_id=account.id,
                instrument_id=lot.instrument_id,
                source_type=SOURCE,
                source_id=origin_id,
                opened_at=lot.opened_at,
                created_at=lot.created_at,
                original_quantity=lot.original_quantity,
                remaining_quantity=lot.remaining_quantity,
                unit_cost=(lot.original_cost_basis / lot.original_quantity).quantize(
                    UNIT_COST_STEP
                ),
                original_cost_basis=lot.original_cost_basis,
                remaining_cost_basis=lot.remaining_cost_basis,
                currency=account.currency,
                status="open" if lot.remaining_quantity else "closed",
                provenance={"external_fact_import_id": origin_id},
            )
        )
