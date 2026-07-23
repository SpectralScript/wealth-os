from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import BrokerSafetySwitch, OrderPlan
from app.orders.provider_policy import is_supported_live_broker
from app.services.auth import write_audit
from app.services.broker_admissions import check_live_admission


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
    account_id: str | None = None,
    order_plan: OrderPlan | None = None,
    manual_confirmation: bool = False,
    enforce_live_admission: bool = False,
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

    if not is_supported_live_broker(
        broker_type=broker_type,
        environment=environment,
    ):
        blockers.append("unsupported_live_broker")
    if broker_type != "simulated" and not active_settings.broker_live_trading_enabled:
        blockers.append("live_trading_disabled")
    elif broker_type != "simulated" and environment == "production" and enforce_live_admission:
        if account_id is None or order_plan is None:
            blockers.append("live_admission_context_missing")
        else:
            admission_decision = check_live_admission(
                db,
                user_id=user_id,
                portfolio_id=portfolio_id,
                account_id=account_id,
                broker_type=broker_type,
                environment=environment,
                order_plan=order_plan,
                manual_confirmation=manual_confirmation,
            )
            blockers.extend(admission_decision.rule_codes)
            evidence["live_admission"] = admission_decision.evidence

    blocking_switch = _find_blocking_switch(
        db,
        portfolio_id=portfolio_id,
        broker_type=broker_type,
        environment=environment,
    )
    if blocking_switch is not None:
        blockers.append(_blocking_switch_rule_code(blocking_switch))
        evidence["scope_type"] = blocking_switch.scope_type
        evidence["scope_id"] = blocking_switch.scope_id
        evidence["switch_id"] = blocking_switch.id
        evidence["switch_code"] = blocking_switch.switch_code
        evidence["switch_reason"] = blocking_switch.reason

    if max_order_amount is not None and order_amount > max_order_amount:
        blockers.append("max_order_amount")
        evidence["max_order_amount"] = str(max_order_amount)

    if allowed_symbols is not None and symbol not in set(allowed_symbols):
        blockers.append("symbol_allowlist")
        evidence["allowed_symbols"] = sorted(allowed_symbols)

    blockers = list(dict.fromkeys(blockers))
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


def _find_blocking_switch(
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
                BrokerSafetySwitch.switch_code.in_(
                    [
                        "emergency_stop",
                        "reconciliation_block",
                        "broker_event_block",
                    ]
                ),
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
            if (
                scope_type == "portfolio"
                and safety_switch.scope_id == portfolio_id
                and safety_switch.broker_type in {"*", broker_type}
                and safety_switch.environment in {"*", environment}
            ):
                return safety_switch
            if (
                scope_type == "adapter"
                and safety_switch.broker_type == broker_type
                and safety_switch.environment == environment
            ):
                return safety_switch
    return None


def _blocking_switch_rule_code(safety_switch: BrokerSafetySwitch) -> str:
    return f"{safety_switch.scope_type}_{safety_switch.switch_code}"
