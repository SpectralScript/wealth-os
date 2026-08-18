import hashlib
import json
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, now_china
from app.models import (
    Account,
    AccountLedgerSnapshot,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    CorporateActionLotAllocation,
    FxRateLedgerSnapshot,
    Instrument,
    Market,
    Portfolio,
    PortfolioLedgerSnapshot,
    Position,
    PositionLedgerSnapshot,
    PositionLot,
    PositionLotLedgerSnapshot,
    Trade,
    TradeLotAllocation,
)
from app.services.auth import write_audit
from app.services.fx_rates import (
    FxRateError,
    FxRateSelection,
    resolve_fx_rate_selection,
)
from app.services.portfolio import get_portfolio

LEDGER_SNAPSHOT_MODEL_VERSION = "portfolio-ledger-eod-v3"
ONE = Decimal("1")


class LedgerSnapshotError(ValueError):
    pass


def capture_portfolio_ledger_snapshot(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    snapshot_date: date,
) -> PortfolioLedgerSnapshot:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise LedgerSnapshotError("未找到组合。")
    if snapshot_date != now_china().date():
        raise LedgerSnapshotError("只能从当前账本生成当日快照，不能把现状写成历史事实。")

    locked_portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio.id).with_for_update()
    )
    if locked_portfolio is None:
        raise LedgerSnapshotError("未找到组合。")

    accounts = list(
        db.scalars(select(Account).where(Account.portfolio_id == portfolio.id).order_by(Account.id))
    )
    if not accounts:
        raise LedgerSnapshotError("组合尚未建立账户。")

    positions = list(
        db.scalars(
            select(Position)
            .where(Position.portfolio_id == portfolio.id)
            .order_by(Position.instrument_id, Position.id)
        )
    )
    if any(position.instrument_id is None for position in positions):
        raise LedgerSnapshotError("持仓缺少永久证券标识，不能生成正式账本快照。")
    instrument_ids = [
        position.instrument_id for position in positions if position.instrument_id is not None
    ]
    position_currency_by_instrument = {
        instrument_id: currency
        for instrument_id, currency in db.execute(
            select(Instrument.id, Market.currency)
            .join(Market, Market.id == Instrument.market_id)
            .where(Instrument.id.in_(instrument_ids))
        )
    }
    if len(position_currency_by_instrument) != len(set(instrument_ids)):
        raise LedgerSnapshotError("持仓证券缺少市场币种，不能生成正式账本快照。")

    day_start = datetime.combine(snapshot_date, time.min, tzinfo=CHINA_TZ)
    day_end = datetime.combine(snapshot_date, time.max, tzinfo=CHINA_TZ)
    lots_with_day_activity = (
        select(TradeLotAllocation.position_lot_id)
        .join(Trade, Trade.id == TradeLotAllocation.trade_id)
        .where(
            Trade.portfolio_id == portfolio.id,
            Trade.traded_at >= day_start,
            Trade.traded_at <= day_end,
        )
    )
    corporate_action_allocations = list(
        db.scalars(
            select(CorporateActionLotAllocation)
            .join(CorporateActionLedgerEvent)
            .join(CorporateActionEntitlement)
            .where(
                CorporateActionEntitlement.portfolio_id == portfolio.id,
                CorporateActionLedgerEvent.effective_date == snapshot_date,
                CorporateActionLedgerEvent.applied_at.is_not(None),
            )
            .order_by(CorporateActionLotAllocation.id)
        )
    )
    lots_with_corporate_action_activity = {
        allocation.position_lot_id
        for allocation in corporate_action_allocations
    }
    position_lots = list(
        db.scalars(
            select(PositionLot)
            .where(
                PositionLot.portfolio_id == portfolio.id,
                or_(
                    PositionLot.status == "open",
                    PositionLot.id.in_(lots_with_day_activity),
                    PositionLot.id.in_(lots_with_corporate_action_activity),
                ),
            )
            .order_by(PositionLot.opened_at, PositionLot.id)
        )
    )

    source_account_ids = {account.id for account in accounts}
    if any(position.account_id not in source_account_ids for position in positions):
        raise LedgerSnapshotError("持仓引用了组合范围外的账户。")
    if any(lot.account_id not in source_account_ids for lot in position_lots):
        raise LedgerSnapshotError("持仓批次引用了组合范围外的账户。")

    capture_time = now_china()
    required_currencies = (
        {account.currency for account in accounts}
        | {
            position_currency_by_instrument[position.instrument_id]
            for position in positions
            if position.instrument_id is not None
        }
        | {lot.currency for lot in position_lots}
    )
    fx_by_currency: dict[str, FxRateSelection] = {}
    try:
        for currency in sorted(required_currencies):
            selection = resolve_fx_rate_selection(
                db,
                currency=currency,
                base_currency=portfolio.base_currency,
                as_of=snapshot_date,
                known_at=capture_time,
            )
            if selection is not None:
                fx_by_currency[currency] = selection
    except FxRateError as exc:
        raise LedgerSnapshotError(str(exc)) from exc

    payload = _snapshot_payload(
        portfolio=portfolio,
        snapshot_date=snapshot_date,
        accounts=accounts,
        positions=positions,
        position_lots=position_lots,
        corporate_action_lot_allocation_ids=[
            allocation.id for allocation in corporate_action_allocations
        ],
        position_currency_by_instrument=position_currency_by_instrument,
        fx_by_currency=fx_by_currency,
    )
    input_hash = hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    existing = db.scalar(
        select(PortfolioLedgerSnapshot).where(
            PortfolioLedgerSnapshot.portfolio_id == portfolio.id,
            PortfolioLedgerSnapshot.snapshot_date == snapshot_date,
            PortfolioLedgerSnapshot.input_hash == input_hash,
        )
    )
    if existing is not None:
        return existing

    latest_generation = db.scalar(
        select(func.max(PortfolioLedgerSnapshot.generation)).where(
            PortfolioLedgerSnapshot.portfolio_id == portfolio.id,
            PortfolioLedgerSnapshot.snapshot_date == snapshot_date,
        )
    )
    generation = (latest_generation or 0) + 1
    snapshot = PortfolioLedgerSnapshot(
        portfolio_id=portfolio.id,
        snapshot_date=snapshot_date,
        status="ready",
        model_version=LEDGER_SNAPSHOT_MODEL_VERSION,
        input_hash=input_hash,
        generation=generation,
        base_currency=portfolio.base_currency,
        account_count=len(accounts),
        position_count=len(positions),
        lot_count=len(position_lots),
        fx_rate_count=len(fx_by_currency),
        data_lineage={
            "source_account_ids": [account.id for account in accounts],
            "source_position_ids": [position.id for position in positions],
            "source_position_lot_ids": [lot.id for lot in position_lots],
            "corporate_action_lot_allocation_ids": [
                allocation.id for allocation in corporate_action_allocations
            ],
            "fx_rate_record_ids": sorted(
                {
                    record_id
                    for selection in fx_by_currency.values()
                    for record_id in (
                        selection.current_record.id,
                        selection.previous_record.id,
                    )
                }
            ),
        },
    )
    db.add(snapshot)
    db.flush()

    for selection in fx_by_currency.values():
        db.add(
            FxRateLedgerSnapshot(
                ledger_snapshot_id=snapshot.id,
                currency=selection.currency,
                base_currency=selection.base_currency,
                current_rate=selection.current_rate,
                previous_rate=selection.previous_rate,
                current_record_id=selection.current_record.id,
                previous_record_id=selection.previous_record.id,
                current_rate_date=selection.current_rate_date,
                previous_rate_date=selection.previous_rate_date,
                conversion_method=selection.conversion_method,
            )
        )

    account_snapshots: dict[str, AccountLedgerSnapshot] = {}
    for account in accounts:
        selection = fx_by_currency.get(account.currency)
        fx_rate = selection.current_rate if selection is not None else ONE
        previous_fx_rate = selection.previous_rate if selection is not None else ONE
        account_snapshot = AccountLedgerSnapshot(
            ledger_snapshot_id=snapshot.id,
            source_account_id=account.id,
            name=account.name,
            account_type=account.account_type,
            currency=account.currency,
            cash_balance=account.cash_balance,
            available_cash=account.available_cash,
            fx_rate=fx_rate,
            previous_fx_rate=previous_fx_rate,
            fx_rate_record_id=(selection.current_record.id if selection is not None else None),
            previous_fx_rate_record_id=(
                selection.previous_record.id if selection is not None else None
            ),
            cash_balance_base=account.cash_balance * fx_rate,
            available_cash_base=account.available_cash * fx_rate,
            source_updated_at=account.updated_at,
        )
        db.add(account_snapshot)
        db.flush()
        account_snapshots[account.id] = account_snapshot

    for position in positions:
        assert position.instrument_id is not None
        currency = position_currency_by_instrument[position.instrument_id]
        selection = fx_by_currency.get(currency)
        fx_rate = selection.current_rate if selection is not None else ONE
        previous_fx_rate = selection.previous_rate if selection is not None else ONE
        db.add(
            PositionLedgerSnapshot(
                ledger_snapshot_id=snapshot.id,
                account_snapshot_id=account_snapshots[position.account_id].id,
                source_position_id=position.id,
                source_account_id=position.account_id,
                instrument_id=position.instrument_id,
                market=position.market,
                symbol=position.symbol,
                currency=currency,
                quantity=position.quantity,
                available_quantity=position.available_quantity,
                average_cost=position.average_cost,
                last_price=position.last_price,
                market_value=position.market_value,
                fx_rate=fx_rate,
                previous_fx_rate=previous_fx_rate,
                fx_rate_record_id=(selection.current_record.id if selection is not None else None),
                previous_fx_rate_record_id=(
                    selection.previous_record.id if selection is not None else None
                ),
                market_value_base=position.market_value * fx_rate,
                industry=position.industry,
                source_updated_at=position.updated_at,
            )
        )

    for lot in position_lots:
        retired_lineage = lot.provenance.get("retired_quant_lineage")
        quant_lineage = retired_lineage if isinstance(retired_lineage, dict) else {}
        db.add(
            PositionLotLedgerSnapshot(
                ledger_snapshot_id=snapshot.id,
                account_snapshot_id=account_snapshots[lot.account_id].id,
                source_position_lot_id=lot.id,
                source_account_id=lot.account_id,
                instrument_id=lot.instrument_id,
                opened_by_trade_id=lot.opened_by_trade_id,
                source_type=lot.source_type,
                source_id=lot.source_id,
                strategy_id=_optional_text(quant_lineage.get("strategy_id")),
                strategy_version_id=_optional_text(
                    quant_lineage.get("strategy_version_id")
                ),
                strategy_run_id=_optional_text(quant_lineage.get("strategy_run_id")),
                strategy_code=_optional_text(quant_lineage.get("strategy_code")),
                strategy_version=_optional_text(quant_lineage.get("strategy_version")),
                opened_at=lot.opened_at,
                original_quantity=lot.original_quantity,
                remaining_quantity=lot.remaining_quantity,
                unit_cost=lot.unit_cost,
                original_cost_basis=lot.original_cost_basis,
                remaining_cost_basis=lot.remaining_cost_basis,
                currency=lot.currency,
                status=lot.status,
                provenance=lot.provenance,
                source_updated_at=lot.updated_at,
            )
        )

    write_audit(
        db,
        action="reviews.ledger_snapshot_captured",
        entity_type="portfolio_ledger_snapshot",
        entity_id=snapshot.id,
        user_id=user_id,
        message="已生成不可变的每日组合账本快照。",
        details={
            "portfolio_id": portfolio.id,
            "snapshot_date": snapshot_date.isoformat(),
            "generation": generation,
            "model_version": LEDGER_SNAPSHOT_MODEL_VERSION,
            "input_hash": input_hash,
            "account_count": len(accounts),
            "position_count": len(positions),
            "lot_count": len(position_lots),
            "fx_rate_count": len(fx_by_currency),
        },
    )
    db.flush()
    db.refresh(snapshot)
    return snapshot


def get_latest_portfolio_ledger_snapshot(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    snapshot_date: date,
) -> PortfolioLedgerSnapshot | None:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise LedgerSnapshotError("未找到组合。")
    return db.scalar(
        select(PortfolioLedgerSnapshot)
        .where(
            PortfolioLedgerSnapshot.portfolio_id == portfolio.id,
            PortfolioLedgerSnapshot.snapshot_date == snapshot_date,
            PortfolioLedgerSnapshot.status == "ready",
        )
        .order_by(PortfolioLedgerSnapshot.generation.desc())
        .limit(1)
    )


def list_portfolio_ledger_snapshots(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    limit: int = 100,
    offset: int = 0,
) -> list[PortfolioLedgerSnapshot]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise LedgerSnapshotError("未找到组合。")
    return list(
        db.scalars(
            select(PortfolioLedgerSnapshot)
            .where(PortfolioLedgerSnapshot.portfolio_id == portfolio.id)
            .order_by(
                PortfolioLedgerSnapshot.snapshot_date.desc(),
                PortfolioLedgerSnapshot.generation.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
    )


def _snapshot_payload(
    *,
    portfolio: Portfolio,
    snapshot_date: date,
    accounts: list[Account],
    positions: list[Position],
    position_lots: list[PositionLot],
    corporate_action_lot_allocation_ids: list[str],
    position_currency_by_instrument: dict[str, str],
    fx_by_currency: dict[str, FxRateSelection],
) -> dict[str, object]:
    account_rows: list[dict[str, object]] = []
    for account in accounts:
        selection = fx_by_currency.get(account.currency)
        current_rate = selection.current_rate if selection is not None else ONE
        previous_rate = selection.previous_rate if selection is not None else ONE
        account_rows.append(
            {
                "id": account.id,
                "name": account.name,
                "account_type": account.account_type,
                "currency": account.currency,
                "cash_balance": _decimal_text(account.cash_balance),
                "available_cash": _decimal_text(account.available_cash),
                "fx_rate": _decimal_text(current_rate),
                "previous_fx_rate": _decimal_text(previous_rate),
                "cash_balance_base": _decimal_text(
                    account.cash_balance * current_rate
                ),
                "available_cash_base": _decimal_text(
                    account.available_cash * current_rate
                ),
            }
        )
    position_rows: list[dict[str, object]] = []
    for position in positions:
        assert position.instrument_id is not None
        currency = position_currency_by_instrument[position.instrument_id]
        selection = fx_by_currency.get(currency)
        current_rate = selection.current_rate if selection is not None else ONE
        previous_rate = selection.previous_rate if selection is not None else ONE
        position_rows.append(
            {
                "id": position.id,
                "account_id": position.account_id,
                "instrument_id": position.instrument_id,
                "market": position.market,
                "symbol": position.symbol,
                "currency": currency,
                "quantity": _decimal_text(position.quantity),
                "available_quantity": _decimal_text(position.available_quantity),
                "average_cost": _decimal_text(position.average_cost),
                "last_price": _decimal_text(position.last_price),
                "market_value": _decimal_text(position.market_value),
                "fx_rate": _decimal_text(current_rate),
                "previous_fx_rate": _decimal_text(previous_rate),
                "market_value_base": _decimal_text(
                    position.market_value * current_rate
                ),
                "industry": position.industry,
            }
        )
    return {
        "portfolio_id": portfolio.id,
        "snapshot_date": snapshot_date.isoformat(),
        "base_currency": portfolio.base_currency,
        "model_version": LEDGER_SNAPSHOT_MODEL_VERSION,
        "fx_rates": [
            {
                "currency": selection.currency,
                "base_currency": selection.base_currency,
                "current_rate": _decimal_text(selection.current_rate),
                "previous_rate": _decimal_text(selection.previous_rate),
                "current_record_id": selection.current_record.id,
                "previous_record_id": selection.previous_record.id,
                "current_rate_date": selection.current_rate_date.isoformat(),
                "previous_rate_date": selection.previous_rate_date.isoformat(),
                "conversion_method": selection.conversion_method,
                "provider_code": selection.provider_code,
            }
            for selection in sorted(
                fx_by_currency.values(),
                key=lambda item: item.currency,
            )
        ],
        "accounts": account_rows,
        "positions": position_rows,
        "corporate_action_lot_allocation_ids": (
            corporate_action_lot_allocation_ids
        ),
        "position_lots": [
            {
                "id": lot.id,
                "account_id": lot.account_id,
                "instrument_id": lot.instrument_id,
                "opened_by_trade_id": lot.opened_by_trade_id,
                "source_type": lot.source_type,
                "source_id": lot.source_id,
                "retired_quant_lineage": lot.provenance.get("retired_quant_lineage"),
                "opened_at": _datetime_text(lot.opened_at),
                "original_quantity": _decimal_text(lot.original_quantity),
                "remaining_quantity": _decimal_text(lot.remaining_quantity),
                "unit_cost": _decimal_text(lot.unit_cost),
                "original_cost_basis": _decimal_text(lot.original_cost_basis),
                "remaining_cost_basis": _decimal_text(lot.remaining_cost_basis),
                "currency": lot.currency,
                "status": lot.status,
                "provenance": lot.provenance,
            }
            for lot in position_lots
        ],
    }


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _optional_text(value: object) -> str | None:
    return str(value) if value is not None else None


def _datetime_text(value: datetime) -> str:
    aware = value if value.tzinfo is not None else value.replace(tzinfo=CHINA_TZ)
    return aware.astimezone(UTC).isoformat()
