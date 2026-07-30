from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.base import BacktestConfig, BacktestResult, EquitySnapshot, ExecutedTrade
from app.backtesting.execution import (
    calculate_fee,
    calculate_slippage,
    quantity_for_cash,
    quantize_money,
    to_decimal,
)
from app.backtesting.rules import (
    get_instrument_rule_snapshot,
    get_open_trade_dates,
    is_price_limited,
)
from app.core.time import CHINA_TZ
from app.models import CorporateAction, Signal, StrategyVersion


class DailyBarLike(Protocol):
    @property
    def instrument_id(self) -> str | None: ...

    @property
    def trade_date(self) -> date: ...

    @property
    def open(self) -> Decimal: ...

    @property
    def high(self) -> Decimal: ...

    @property
    def low(self) -> Decimal: ...

    @property
    def close(self) -> Decimal: ...

    @property
    def volume(self) -> int: ...

    @property
    def amount(self) -> Decimal: ...


class CorporateActionLike(Protocol):
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    status: str
    terms: dict[str, object]


def run_backtest_engine(
    db: Session,
    strategy_version: StrategyVersion,
    config: BacktestConfig,
    *,
    corporate_action_rows: list[CorporateActionLike] | None = None,
    daily_bar_rows: Mapping[str, Sequence[DailyBarLike]],
) -> BacktestResult:
    trade_dates = get_open_trade_dates(db, config.market, config.start_date, config.end_date)
    bars = load_bars(config=config, frozen_rows=daily_bar_rows)
    corporate_actions = load_corporate_actions(
        db,
        config=config,
        bars=bars,
        frozen_rows=corporate_action_rows,
    )
    signals = load_signals(db, strategy_version=strategy_version, config=config)
    intents = build_signal_intents(signals, trade_dates)

    cash = quantize_money(config.initial_cash)
    lots: dict[str, list[dict[str, object]]] = {symbol: [] for symbol in config.symbols}
    trades: list[ExecutedTrade] = []
    skipped_orders: list[dict[str, object]] = []
    equity_points: list[EquitySnapshot] = []
    high_water_mark = cash
    previous_equity = cash
    entitlement_basis: dict[str, int] = {}
    cash_receivables: dict[str, Decimal] = {}
    share_receivables: dict[str, tuple[str, int]] = {}
    accrued_action_ids: set[str] = set()
    paid_action_ids: set[str] = set()
    delivered_action_ids: set[str] = set()

    for trade_date in trade_dates:
        accrue_corporate_actions(
            trade_date=trade_date,
            actions=corporate_actions,
            entitlement_basis=entitlement_basis,
            cash_receivables=cash_receivables,
            share_receivables=share_receivables,
            accrued_action_ids=accrued_action_ids,
            skipped_orders=skipped_orders,
        )
        cash = settle_corporate_action_cash(
            trade_date=trade_date,
            cash=cash,
            actions=corporate_actions,
            cash_receivables=cash_receivables,
            paid_action_ids=paid_action_ids,
        )
        deliver_corporate_action_shares(
            trade_date=trade_date,
            actions=corporate_actions,
            lots=lots,
            share_receivables=share_receivables,
            delivered_action_ids=delivered_action_ids,
        )
        for intent in intents.get(trade_date, []):
            symbol_bars = bars.get(intent.symbol, {})
            today_bar = symbol_bars.get(trade_date)
            previous_bar = previous_bar_for(symbol_bars, trade_date)
            if today_bar is None or previous_bar is None:
                skipped_orders.append(skipped_order(intent, "missing_bar"))
                continue

            rule_snapshot = get_instrument_rule_snapshot(
                db,
                config.market,
                intent.symbol,
                trade_date,
            )
            price_limit_pct = to_decimal(rule_snapshot.get("price_limit_pct"), "0.10")
            if is_price_limited(previous_bar.close, today_bar.open, intent.side, price_limit_pct):
                skipped_orders.append(skipped_order(intent, "price_limit_blocked"))
                continue

            if intent.side == "buy":
                lot_size = parse_int(rule_snapshot.get("lot_size"), default=100)
                quantity = quantity_for_cash(
                    cash,
                    today_bar.open,
                    lot_size,
                    config.fee_model,
                    config.slippage_model,
                )
                if quantity <= 0:
                    skipped_orders.append(skipped_order(intent, "insufficient_cash"))
                    continue

                gross_amount = quantize_money(today_bar.open * quantity)
                fee = calculate_fee(
                    gross_amount,
                    config.fee_model,
                    side="buy",
                    quantity=quantity,
                )
                slippage = calculate_slippage(gross_amount, config.slippage_model)
                net_amount = quantize_money(gross_amount + fee + slippage)
                cash = quantize_money(cash - net_amount)
                t_plus = parse_int(rule_snapshot.get("t_plus"), default=1)
                lots.setdefault(intent.symbol, []).append(
                    {
                        "quantity": quantity,
                        "available_from": trade_date + timedelta(days=t_plus),
                    }
                )
                trades.append(
                    ExecutedTrade(
                        market=intent.market,
                        symbol=intent.symbol,
                        side="buy",
                        trade_date=trade_date,
                        price=quantize_money(today_bar.open),
                        quantity=quantity,
                        gross_amount=gross_amount,
                        fee=fee,
                        slippage=slippage,
                        net_amount=net_amount,
                        reason=intent.reason,
                        signal_id=intent.signal_id,
                    )
                )
                continue

            if intent.side == "sell":
                available_quantity = available_position(lots.get(intent.symbol, []), trade_date)
                if available_quantity <= 0:
                    skipped_orders.append(skipped_order(intent, "no_available_position"))
                    continue

                gross_amount = quantize_money(today_bar.open * available_quantity)
                fee = calculate_fee(
                    gross_amount,
                    config.fee_model,
                    side="sell",
                    quantity=available_quantity,
                )
                slippage = calculate_slippage(gross_amount, config.slippage_model)
                net_amount = quantize_money(gross_amount - fee - slippage)
                cash = quantize_money(cash + net_amount)
                consume_position(lots.get(intent.symbol, []), available_quantity, trade_date)
                trades.append(
                    ExecutedTrade(
                        market=intent.market,
                        symbol=intent.symbol,
                        side="sell",
                        trade_date=trade_date,
                        price=quantize_money(today_bar.open),
                        quantity=available_quantity,
                        gross_amount=gross_amount,
                        fee=fee,
                        slippage=slippage,
                        net_amount=net_amount,
                        reason=intent.reason,
                        signal_id=intent.signal_id,
                    )
                )

        capture_corporate_action_entitlements(
            trade_date=trade_date,
            actions=corporate_actions,
            lots=lots,
            entitlement_basis=entitlement_basis,
        )
        snapshot = build_equity_snapshot(
            trade_date=trade_date,
            cash=cash,
            lots=lots,
            bars=bars,
            previous_equity=previous_equity,
            high_water_mark=high_water_mark,
            cash_receivable=sum(cash_receivables.values(), Decimal("0")),
            pending_share_quantities=_pending_share_quantities(share_receivables),
        )
        equity_points.append(snapshot)
        previous_equity = snapshot.total_equity
        high_water_mark = max(high_water_mark, snapshot.total_equity)

    final_equity = equity_points[-1].total_equity if equity_points else cash
    metrics = build_metrics(
        final_equity=final_equity,
        initial_cash=config.initial_cash,
        equity_points=equity_points,
        trades=trades,
    )
    metrics["ending_corporate_action_receivable"] = str(
        quantize_money(sum(cash_receivables.values(), Decimal("0")))
    )
    metrics["price_adjustment_mode"] = "raw"
    metrics["corporate_action_policy"] = "raw-corporate-action-ledger-v1"
    return BacktestResult(
        equity_points=equity_points,
        trades=trades,
        metrics=metrics,
        summary=f"回测完成，交易 {len(trades)} 笔，最终权益 {metrics['final_equity']}。",
        final_cash=cash,
        final_holdings=summarize_lots(lots),
        skipped_orders=skipped_orders,
    )


class SignalIntent:
    def __init__(
        self,
        *,
        market: str,
        symbol: str,
        side: str,
        trade_date: date,
        reason: str,
        signal_id: str,
    ) -> None:
        self.market = market
        self.symbol = symbol
        self.side = side
        self.trade_date = trade_date
        self.reason = reason
        self.signal_id = signal_id


def load_bars(
    *,
    config: BacktestConfig,
    frozen_rows: Mapping[str, Sequence[DailyBarLike]],
) -> dict[str, dict[date, DailyBarLike]]:
    bars: dict[str, dict[date, DailyBarLike]] = {
        symbol: {} for symbol in config.symbols
    }
    for symbol, rows in frozen_rows.items():
        if symbol not in bars:
            raise ValueError(f"日线 Snapshot 返回未请求标的：{symbol}")
        for row in rows:
            if config.start_date <= row.trade_date <= config.end_date:
                bars[symbol][row.trade_date] = row
    return bars


def load_corporate_actions(
    db: Session,
    *,
    config: BacktestConfig,
    bars: dict[str, dict[date, DailyBarLike]],
    frozen_rows: list[CorporateActionLike] | None = None,
) -> dict[str, list[CorporateActionLike]]:
    instrument_to_symbol = {
        row.instrument_id: symbol
        for symbol, symbol_rows in bars.items()
        for row in symbol_rows.values()
        if row.instrument_id is not None
    }
    if not instrument_to_symbol:
        return {}
    knowledge_cutoff = datetime.combine(
        config.end_date,
        time.max,
        tzinfo=CHINA_TZ,
    )
    if frozen_rows is None:
        rows: list[CorporateActionLike] = list(
            db.scalars(
                select(CorporateAction)
                .where(
                    CorporateAction.instrument_id.in_(list(instrument_to_symbol)),
                    CorporateAction.ex_date >= config.start_date,
                    CorporateAction.ex_date <= config.end_date,
                    CorporateAction.known_at <= knowledge_cutoff,
                    CorporateAction.status == "implemented",
                )
                .order_by(
                    CorporateAction.known_at,
                    CorporateAction.ingested_at,
                    CorporateAction.created_at,
                )
            )
        )
    else:
        rows = sorted(
            (
                action
                for action in frozen_rows
                if action.instrument_id in instrument_to_symbol
                and config.start_date <= action.ex_date <= config.end_date
                and action.known_at.replace(tzinfo=None) <= knowledge_cutoff.replace(tzinfo=None)
                and action.status == "implemented"
            ),
            key=lambda action: (
                action.known_at,
                action.ingested_at,
                action.source_hash,
            ),
        )
    latest_before_ex_date: dict[tuple[str, str], CorporateActionLike] = {}
    for action in rows:
        if action.known_at.date() <= action.ex_date:
            latest_before_ex_date[(action.provider_code, action.source_event_id)] = action
    result: dict[str, list[CorporateActionLike]] = {}
    for action in latest_before_ex_date.values():
        symbol = instrument_to_symbol.get(action.instrument_id)
        if symbol is not None:
            result.setdefault(symbol, []).append(action)
    for actions in result.values():
        actions.sort(key=lambda item: (item.ex_date, item.source_event_id))
    return result


def capture_corporate_action_entitlements(
    *,
    trade_date: date,
    actions: dict[str, list[CorporateActionLike]],
    lots: dict[str, list[dict[str, object]]],
    entitlement_basis: dict[str, int],
) -> None:
    for symbol, symbol_actions in actions.items():
        quantity = sum(parse_int(lot.get("quantity"), default=0) for lot in lots.get(symbol, []))
        for action in symbol_actions:
            if action.record_date == trade_date:
                entitlement_basis.setdefault(action.id, quantity)


def accrue_corporate_actions(
    *,
    trade_date: date,
    actions: dict[str, list[CorporateActionLike]],
    entitlement_basis: dict[str, int],
    cash_receivables: dict[str, Decimal],
    share_receivables: dict[str, tuple[str, int]],
    accrued_action_ids: set[str],
    skipped_orders: list[dict[str, object]],
) -> None:
    for symbol, symbol_actions in actions.items():
        for action in symbol_actions:
            if action.id in accrued_action_ids or action.ex_date > trade_date:
                continue
            quantity_basis = entitlement_basis.get(action.id)
            if quantity_basis is None or quantity_basis <= 0:
                accrued_action_ids.add(action.id)
                continue
            cash_rate = _corporate_action_cash_rate(action)
            if cash_rate > 0:
                cash_receivables[action.id] = quantize_money(Decimal(quantity_basis) * cash_rate)
            share_rate = _corporate_action_share_rate(action)
            if share_rate != 0:
                exact_quantity = Decimal(quantity_basis) * share_rate
                delivered_quantity = int(exact_quantity.to_integral_value(rounding=ROUND_HALF_UP))
                if Decimal(delivered_quantity) != exact_quantity:
                    skipped_orders.append(
                        {
                            "market": "corporate_action",
                            "symbol": symbol,
                            "side": "entitlement",
                            "trade_date": trade_date.isoformat(),
                            "reason": "fractional_share_entitlement_requires_cash_in_lieu",
                            "corporate_action_id": action.id,
                            "exact_share_quantity": str(exact_quantity),
                        }
                    )
                elif delivered_quantity != 0:
                    share_receivables[action.id] = (symbol, delivered_quantity)
            accrued_action_ids.add(action.id)


def settle_corporate_action_cash(
    *,
    trade_date: date,
    cash: Decimal,
    actions: dict[str, list[CorporateActionLike]],
    cash_receivables: dict[str, Decimal],
    paid_action_ids: set[str],
) -> Decimal:
    next_cash = cash
    for symbol_actions in actions.values():
        for action in symbol_actions:
            if (
                action.id in paid_action_ids
                or action.id not in cash_receivables
                or action.payable_date is None
                or action.payable_date > trade_date
            ):
                continue
            next_cash = quantize_money(next_cash + cash_receivables.pop(action.id))
            paid_action_ids.add(action.id)
    return next_cash


def deliver_corporate_action_shares(
    *,
    trade_date: date,
    actions: dict[str, list[CorporateActionLike]],
    lots: dict[str, list[dict[str, object]]],
    share_receivables: dict[str, tuple[str, int]],
    delivered_action_ids: set[str],
) -> None:
    for symbol_actions in actions.values():
        for action in symbol_actions:
            if action.id in delivered_action_ids:
                continue
            receivable = share_receivables.get(action.id)
            if receivable is None:
                continue
            delivery_date = _corporate_action_delivery_date(action)
            if delivery_date > trade_date:
                continue
            symbol, quantity = share_receivables.pop(action.id)
            if quantity > 0:
                lots.setdefault(symbol, []).append(
                    {
                        "quantity": quantity,
                        "available_from": trade_date,
                        "source": "corporate_action",
                        "corporate_action_id": action.id,
                    }
                )
            else:
                _apply_negative_corporate_action_quantity(
                    lots=lots.setdefault(symbol, []),
                    quantity_delta=quantity,
                )
            delivered_action_ids.add(action.id)


def _pending_share_quantities(
    share_receivables: dict[str, tuple[str, int]],
) -> dict[str, int]:
    pending: dict[str, int] = {}
    for symbol, quantity in share_receivables.values():
        pending[symbol] = pending.get(symbol, 0) + quantity
    return pending


def _corporate_action_cash_rate(action: CorporateActionLike) -> Decimal:
    gross = _term_decimal(
        action.terms,
        "cash_dividend_before_tax_per_share",
    )
    return _term_decimal(
        action.terms,
        "cash_dividend_after_tax_per_share",
        fallback=gross,
    )


def _corporate_action_share_rate(action: CorporateActionLike) -> Decimal:
    split_ratio_value = action.terms.get("split_ratio")
    if split_ratio_value not in (None, ""):
        split_ratio = _term_decimal(action.terms, "split_ratio")
        return split_ratio - Decimal("1") if split_ratio > 0 else Decimal("0")
    total = _term_decimal(action.terms, "stock_dividend_per_share")
    if total > 0:
        return total
    return _term_decimal(
        action.terms,
        "bonus_share_per_share",
    ) + _term_decimal(
        action.terms,
        "capitalization_share_per_share",
    )


def _corporate_action_delivery_date(action: CorporateActionLike) -> date:
    value = action.terms.get("listing_date")
    if value not in (None, ""):
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            pass
    return action.ex_date


def _apply_negative_corporate_action_quantity(
    *,
    lots: list[dict[str, object]],
    quantity_delta: int,
) -> None:
    current_quantity = sum(parse_int(lot.get("quantity"), default=0) for lot in lots)
    target_quantity = current_quantity + quantity_delta
    if quantity_delta >= 0 or target_quantity < 0:
        return
    remaining_target = target_quantity
    active_lots = [lot for lot in lots if parse_int(lot.get("quantity"), default=0) > 0]
    for index, lot in enumerate(active_lots):
        before = parse_int(lot.get("quantity"), default=0)
        after = (
            remaining_target
            if index == len(active_lots) - 1
            else int(
                (
                    Decimal(target_quantity) * Decimal(before) / Decimal(current_quantity)
                ).to_integral_value(rounding=ROUND_HALF_UP)
            )
        )
        lot["quantity"] = after
        remaining_target -= after


def _term_decimal(
    terms: dict[str, object],
    key: str,
    *,
    fallback: Decimal = Decimal("0"),
) -> Decimal:
    value = terms.get(key)
    if value in (None, ""):
        return fallback
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return fallback
    return max(result, Decimal("0"))


def load_signals(
    db: Session,
    *,
    strategy_version: StrategyVersion,
    config: BacktestConfig,
) -> list[Signal]:
    return list(
        db.scalars(
            select(Signal)
            .where(
                Signal.strategy_version_id == strategy_version.id,
                Signal.market == config.market,
                Signal.symbol.in_(config.symbols),
                Signal.signal_date >= config.start_date,
                Signal.signal_date < config.end_date,
                Signal.status == "active",
                Signal.direction.in_(["buy", "sell"]),
            )
            .order_by(Signal.signal_date, Signal.direction, Signal.created_at)
        )
    )


def build_signal_intents(
    signals: list[Signal],
    trade_dates: list[date],
) -> dict[date, list[SignalIntent]]:
    by_date: dict[date, list[SignalIntent]] = {}
    for signal in signals:
        trade_date = next_trade_date(trade_dates, signal.signal_date)
        if trade_date is None:
            continue
        by_date.setdefault(trade_date, []).append(
            SignalIntent(
                market=signal.market,
                symbol=signal.symbol,
                side=signal.direction,
                trade_date=trade_date,
                reason=signal.reason,
                signal_id=signal.id,
            )
        )
    for date_key in by_date:
        by_date[date_key].sort(key=lambda intent: 0 if intent.side == "buy" else 1)
    return by_date


def next_trade_date(trade_dates: list[date], signal_date: date) -> date | None:
    for trade_date in trade_dates:
        if trade_date > signal_date:
            return trade_date
    return None


def previous_bar_for(
    symbol_bars: dict[date, DailyBarLike],
    trade_date: date,
) -> DailyBarLike | None:
    previous_dates = [bar_date for bar_date in symbol_bars if bar_date < trade_date]
    if not previous_dates:
        return None
    return symbol_bars[max(previous_dates)]


def skipped_order(intent: SignalIntent, reason: str) -> dict[str, object]:
    return {
        "market": intent.market,
        "symbol": intent.symbol,
        "side": intent.side,
        "trade_date": intent.trade_date.isoformat(),
        "reason": reason,
    }


def available_position(lots: list[dict[str, object]], trade_date: date) -> int:
    quantity = 0
    for lot in lots:
        available_from = lot["available_from"]
        if isinstance(available_from, date) and available_from <= trade_date:
            quantity += parse_int(lot.get("quantity"), default=0)
    return quantity


def consume_position(lots: list[dict[str, object]], quantity: int, trade_date: date) -> None:
    remaining = quantity
    for lot in lots:
        available_from = lot["available_from"]
        if not isinstance(available_from, date) or available_from > trade_date:
            continue
        lot_quantity = parse_int(lot.get("quantity"), default=0)
        consumed = min(lot_quantity, remaining)
        lot["quantity"] = lot_quantity - consumed
        remaining -= consumed
        if remaining == 0:
            break
    lots[:] = [lot for lot in lots if parse_int(lot.get("quantity"), default=0) > 0]


def build_equity_snapshot(
    *,
    trade_date: date,
    cash: Decimal,
    lots: dict[str, list[dict[str, object]]],
    bars: dict[str, dict[date, DailyBarLike]],
    previous_equity: Decimal,
    high_water_mark: Decimal,
    cash_receivable: Decimal = Decimal("0"),
    pending_share_quantities: dict[str, int] | None = None,
) -> EquitySnapshot:
    pending_share_quantities = pending_share_quantities or {}
    market_value = Decimal("0")
    positions: dict[str, object] = {}
    for symbol, symbol_lots in lots.items():
        settled_quantity = sum(parse_int(lot.get("quantity"), default=0) for lot in symbol_lots)
        pending_quantity = pending_share_quantities.get(symbol, 0)
        quantity = settled_quantity + pending_quantity
        if quantity <= 0:
            continue
        close = close_bar_for(bars.get(symbol, {}), trade_date)
        if close is None:
            continue
        value = quantize_money(close.close * quantity)
        market_value += value
        position_snapshot: dict[str, object] = {
            "quantity": settled_quantity,
            "close": str(quantize_money(close.close)),
            "market_value": str(value),
        }
        if pending_quantity != 0:
            position_snapshot["pending_corporate_action_quantity"] = pending_quantity
        positions[symbol] = position_snapshot
    market_value = quantize_money(market_value)
    total_equity = quantize_money(cash + cash_receivable + market_value)
    daily_return = Decimal("0")
    if previous_equity > 0:
        daily_return = ((total_equity / previous_equity) - Decimal("1")).quantize(
            Decimal("0.00000001")
        )
    peak = max(high_water_mark, total_equity)
    drawdown = Decimal("0")
    if peak > 0:
        drawdown = ((total_equity / peak) - Decimal("1")).quantize(Decimal("0.00000001"))
    return EquitySnapshot(
        trade_date=trade_date,
        cash=cash,
        market_value=market_value,
        total_equity=total_equity,
        daily_return=daily_return,
        drawdown=drawdown,
        positions=positions,
    )


def close_bar_for(
    symbol_bars: dict[date, DailyBarLike],
    trade_date: date,
) -> DailyBarLike | None:
    close_dates = [bar_date for bar_date in symbol_bars if bar_date <= trade_date]
    if not close_dates:
        return None
    return symbol_bars[max(close_dates)]


def build_metrics(
    *,
    final_equity: Decimal,
    initial_cash: Decimal,
    equity_points: list[EquitySnapshot],
    trades: list[ExecutedTrade],
) -> dict[str, object]:
    total_return = Decimal("0")
    if initial_cash > 0:
        total_return = ((final_equity / initial_cash) - Decimal("1")).quantize(
            Decimal("0.00000001")
        )
    max_drawdown = min((point.drawdown for point in equity_points), default=Decimal("0"))
    return {
        "total_return": str(total_return),
        "annualized_return": str(total_return),
        "max_drawdown": str(max_drawdown),
        "trade_count": len(trades),
        "win_rate": "0.0000",
        "final_equity": str(quantize_money(final_equity)),
    }


def summarize_lots(lots: dict[str, list[dict[str, object]]]) -> dict[str, object]:
    summary: dict[str, object] = {}
    for symbol, symbol_lots in lots.items():
        quantity = sum(parse_int(lot.get("quantity"), default=0) for lot in symbol_lots)
        if quantity > 0:
            summary[symbol] = {"quantity": quantity}
    return summary


def parse_int(value: object, *, default: int) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float | str | Decimal):
        try:
            return int(value)
        except ValueError:
            return default
    return default
