from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import BrokerConnection, BrokerSafetySwitch, Portfolio
from app.schemas.broker import (
    BrokerAccountBindingRead,
    BrokerConnectionRead,
    BrokerSafetySwitchRead,
    BrokerStatusRead,
)
from app.services.broker_accounts import list_broker_account_bindings


def build_broker_status(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
) -> BrokerStatusRead:
    switches = list_visible_safety_switches(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
    )
    connections = list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == user_id)
            .order_by(BrokerConnection.created_at.desc(), BrokerConnection.id.asc())
        )
    )
    bindings = [
        binding
        for binding in list_broker_account_bindings(db, user_id=user_id)
        if portfolio_id is None or binding.portfolio_id == portfolio_id
    ]
    return BrokerStatusRead(
        live_trading_enabled=get_settings().broker_live_trading_enabled,
        emergency_stop_active=any(
            switch.switch_code == "emergency_stop" and switch.is_active for switch in switches
        ),
        connections=[BrokerConnectionRead.model_validate(connection) for connection in connections],
        safety_switches=[BrokerSafetySwitchRead.model_validate(switch) for switch in switches],
        account_bindings=[BrokerAccountBindingRead.model_validate(binding) for binding in bindings],
    )


def list_visible_safety_switches(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
) -> list[BrokerSafetySwitch]:
    portfolio_ids = select(Portfolio.id).where(Portfolio.user_id == user_id)
    statement = select(BrokerSafetySwitch).where(
        or_(
            BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
            BrokerSafetySwitch.portfolio_id.in_(portfolio_ids),
        )
    )
    if portfolio_id is not None:
        statement = statement.where(
            or_(
                BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
                BrokerSafetySwitch.portfolio_id == portfolio_id,
            )
        )
    return list(
        db.scalars(
            statement.order_by(
                BrokerSafetySwitch.created_at.desc(),
                BrokerSafetySwitch.id.asc(),
            )
        )
    )
