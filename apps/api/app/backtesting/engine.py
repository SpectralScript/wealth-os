from datetime import date, timedelta
from decimal import Decimal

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
from app.models import DailyBarRecord, Signal, StrategyVersion


def run_backtest_engine(
    db: Session,
    strategy_version: StrategyVersion,
    config: BacktestConfig,
) -> BacktestResult:
    trade_dates = get_open_trade_dates(db, config.market, config.start_date, config.end_date)
    bars = load_bars(db, config=config)
    signals = load_signals(db, strategy_version=strategy_version, config=config)
    intents = build_signal_intents(signals, trade_dates)

    cash = quantize_money(config.initial_cash)
    lots: dict[str, list[dict[str, object]]] = {symbol: [] for symbol in config.symbols}
    trades: list[ExecutedTrade] = []
    skipped_orders: list[dict[str, object]] = []
    equity_points: list[EquitySnapshot] = []
    high_water_mark = cash
    previous_equity = cash

    for trade_date in trade_dates:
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
                fee = calculate_fee(gross_amount, config.fee_model)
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
                fee = calculate_fee(gross_amount, config.fee_model)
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

        snapshot = build_equity_snapshot(
            trade_date=trade_date,
            cash=cash,
            lots=lots,
            bars=bars,
            previous_equity=previous_equity,
            high_water_mark=high_water_mark,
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


def load_bars(db: Session, *, config: BacktestConfig) -> dict[str, dict[date, DailyBarRecord]]:
    rows = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.market == config.market,
                DailyBarRecord.symbol.in_(config.symbols),
                DailyBarRecord.trade_date >= config.start_date,
                DailyBarRecord.trade_date <= config.end_date,
            )
            .order_by(DailyBarRecord.symbol, DailyBarRecord.trade_date)
        )
    )
    bars: dict[str, dict[date, DailyBarRecord]] = {symbol: {} for symbol in config.symbols}
    for row in rows:
        bars.setdefault(row.symbol, {})[row.trade_date] = row
    return bars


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
    symbol_bars: dict[date, DailyBarRecord],
    trade_date: date,
) -> DailyBarRecord | None:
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
    bars: dict[str, dict[date, DailyBarRecord]],
    previous_equity: Decimal,
    high_water_mark: Decimal,
) -> EquitySnapshot:
    market_value = Decimal("0")
    positions: dict[str, object] = {}
    for symbol, symbol_lots in lots.items():
        quantity = sum(parse_int(lot.get("quantity"), default=0) for lot in symbol_lots)
        if quantity <= 0:
            continue
        close = close_bar_for(bars.get(symbol, {}), trade_date)
        if close is None:
            continue
        value = quantize_money(close.close * quantity)
        market_value += value
        positions[symbol] = {
            "quantity": quantity,
            "close": str(quantize_money(close.close)),
            "market_value": str(value),
        }
    market_value = quantize_money(market_value)
    total_equity = quantize_money(cash + market_value)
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
    symbol_bars: dict[date, DailyBarRecord],
    trade_date: date,
) -> DailyBarRecord | None:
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
