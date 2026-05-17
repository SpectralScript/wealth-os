from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import BrokerSafetySwitch
from app.services.auth import write_audit


@dataclass(frozen=True)
class BrokerSafetyDecision:
    status: str
    rule_codes: list[str]
    message: str
    evidence: dict[str, object]


def check_broker_submit_safety(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    broker_type: str,
    environment: str,
    market: str,
    symbol: str,
    side: str,
    quantity: Decimal,
    price: Decimal | None,
    settings: Settings | None = None,
    max_order_amount: Decimal | None = None,
    allowed_symbols: Iterable[str] | None = None,
) -> BrokerSafetyDecision:
    active_settings = settings or get_settings()
    order_amount = (price or Decimal("0")) * quantity
    evidence: dict[str, object] = {
        "portfolio_id": portfolio_id,
        "broker_type": broker_type,
        "environment": environment,
        "market": market,
        "symbol": symbol,
        "side": side,
        "quantity": str(quantity),
        "price": str(price) if price is not None else None,
        "order_amount": str(order_amount),
    }
    blockers: list[str] = []

    if broker_type != "simulated" and not active_settings.broker_live_trading_enabled:
        blockers.append("live_trading_disabled")

    emergency_stop = _find_emergency_stop(
        db,
        portfolio_id=portfolio_id,
        broker_type=broker_type,
        environment=environment,
    )
    if emergency_stop is not None:
        blockers.append(_emergency_stop_rule_code(emergency_stop.scope_type))
        evidence["scope_type"] = emergency_stop.scope_type
        evidence["scope_id"] = emergency_stop.scope_id
        evidence["switch_id"] = emergency_stop.id
        evidence["switch_reason"] = emergency_stop.reason

    if max_order_amount is not None and order_amount > max_order_amount:
        blockers.append("max_order_amount")
        evidence["max_order_amount"] = str(max_order_amount)

    if allowed_symbols is not None and symbol not in set(allowed_symbols):
        blockers.append("symbol_allowlist")
        evidence["allowed_symbols"] = sorted(allowed_symbols)

    decision = BrokerSafetyDecision(
        status="BLOCK" if blockers else "PASS",
        rule_codes=blockers,
        message="券商提交安全门阻断。" if blockers else "券商提交安全门通过。",
        evidence=evidence,
    )
    write_audit(
        db,
        action="broker.safety_check",
        entity_type="broker_safety",
        entity_id=portfolio_id,
        user_id=user_id,
        message=decision.message,
        details={
            **evidence,
            "status": decision.status,
            "rule_codes": decision.rule_codes,
        },
    )
    db.flush()
    return decision


def _find_emergency_stop(
    db: Session,
    *,
    portfolio_id: str,
    broker_type: str,
    environment: str,
) -> BrokerSafetySwitch | None:
    active_switches = list(
        db.scalars(
            select(BrokerSafetySwitch)
            .where(
                BrokerSafetySwitch.switch_code == "emergency_stop",
                BrokerSafetySwitch.is_active.is_(True),
            )
            .order_by(BrokerSafetySwitch.created_at.asc())
        )
    )
    for scope_type in ("global", "portfolio", "adapter"):
        for safety_switch in active_switches:
            if safety_switch.scope_type != scope_type:
                continue
            if scope_type == "global":
                return safety_switch
            if scope_type == "portfolio" and safety_switch.scope_id == portfolio_id:
                return safety_switch
            if (
                scope_type == "adapter"
                and safety_switch.broker_type == broker_type
                and safety_switch.environment == environment
            ):
                return safety_switch
    return None


def _emergency_stop_rule_code(scope_type: str) -> str:
    return f"{scope_type}_emergency_stop"
