from datetime import date
from decimal import Decimal

from app.risk.base import PositionSnapshot, RiskCheck, RiskRuleSnapshot, TradeIntent

RATIO_QUANT = Decimal("0.00000001")
MONEY_QUANT = Decimal("0.01")
ZERO = Decimal("0")


def check_single_position_limit(
    *,
    position: PositionSnapshot,
    total_equity: Decimal,
    rule: RiskRuleSnapshot,
) -> RiskCheck:
    max_weight = parse_decimal(rule.parameters.get("max_weight"), default=Decimal("1"))
    weight = ZERO if total_equity <= ZERO else (position.market_value / total_equity)
    status = "BLOCK" if weight > max_weight else "PASS"
    return RiskCheck(
        check_type=rule.rule_code,
        status=status,
        severity=rule.severity,
        subject_type="position",
        subject_id=f"{position.market}:{position.symbol}",
        evidence={
            "market": position.market,
            "symbol": position.symbol,
            "market_value": format_money(position.market_value),
            "total_equity": format_money(total_equity),
            "weight": format_ratio(weight),
            "max_weight": str(max_weight),
        },
        message="单票仓位超过上限。" if status == "BLOCK" else "单票仓位未超过上限。",
    )


def check_cash_available(
    *,
    intent: TradeIntent,
    available_cash: Decimal,
    rule: RiskRuleSnapshot,
) -> RiskCheck:
    required_cash = intent.price * Decimal(intent.quantity)
    should_block = intent.side == "buy" and required_cash > available_cash
    return RiskCheck(
        check_type=rule.rule_code,
        status="BLOCK" if should_block else "PASS",
        severity=rule.severity,
        subject_type="trade_intent",
        subject_id=f"{intent.market}:{intent.symbol}",
        evidence={
            "side": intent.side,
            "quantity": intent.quantity,
            "price": format_money(intent.price),
            "required_cash": format_money(required_cash),
            "available_cash": format_money(available_cash),
        },
        message="可用现金不足。" if should_block else "可用现金充足。",
    )


def check_t_plus_sellable(
    *,
    intent: TradeIntent,
    position: PositionSnapshot | None,
    rule: RiskRuleSnapshot,
) -> RiskCheck:
    available_quantity = position.available_quantity if position is not None else ZERO
    should_block = intent.side == "sell" and Decimal(intent.quantity) > available_quantity
    return RiskCheck(
        check_type=rule.rule_code,
        status="BLOCK" if should_block else "PASS",
        severity=rule.severity,
        subject_type="trade_intent",
        subject_id=f"{intent.market}:{intent.symbol}",
        evidence={
            "side": intent.side,
            "sell_quantity": intent.quantity,
            "available_quantity": format_decimal(available_quantity),
        },
        message="卖出数量超过 T+1 可卖数量。" if should_block else "可卖数量充足。",
    )


def check_lot_size(
    *,
    intent: TradeIntent,
    lot_size: int,
    rule: RiskRuleSnapshot,
) -> RiskCheck:
    should_block = lot_size > 0 and intent.quantity % lot_size != 0
    return RiskCheck(
        check_type=rule.rule_code,
        status="BLOCK" if should_block else "PASS",
        severity=rule.severity,
        subject_type="trade_intent",
        subject_id=f"{intent.market}:{intent.symbol}",
        evidence={
            "quantity": intent.quantity,
            "lot_size": lot_size,
        },
        message="交易数量不满足手数要求。" if should_block else "交易数量满足手数要求。",
    )


def check_data_freshness(
    *,
    market: str,
    symbol: str,
    latest_trade_date: date | None,
    required_date: date,
    rule: RiskRuleSnapshot,
) -> RiskCheck:
    stale_status = str(rule.parameters.get("stale_status", "WARN"))
    is_stale = latest_trade_date is None or latest_trade_date < required_date
    status = stale_status if is_stale else "PASS"
    return RiskCheck(
        check_type=rule.rule_code,
        status=status,
        severity=rule.severity,
        subject_type="market_data",
        subject_id=f"{market}:{symbol}",
        evidence={
            "market": market,
            "symbol": symbol,
            "latest_trade_date": latest_trade_date.isoformat() if latest_trade_date else None,
            "required_date": required_date.isoformat(),
        },
        message="行情数据已过期。" if is_stale else "行情数据新鲜度满足要求。",
    )


def parse_decimal(value: object, *, default: Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int | str):
        return Decimal(str(value))
    return default


def format_ratio(value: Decimal) -> str:
    return str(value.quantize(RATIO_QUANT))


def format_money(value: Decimal) -> str:
    return str(value.quantize(MONEY_QUANT))


def format_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")
