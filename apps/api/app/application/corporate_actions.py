from datetime import date

from sqlalchemy.orm import Session

from app.core.time import now_china
from app.schemas.corporate_action import (
    CorporateActionBrokerSettlementRead,
    CorporateActionBrokerSettlementResolve,
    CorporateActionEntitlementRead,
    CorporateActionProcessRequest,
    CorporateActionSymbolChangeCreate,
    CorporateActionTerminalSettlementCreate,
    InstrumentLifecycleEventApplicationRead,
    InstrumentLifecycleProcessRequest,
)
from app.schemas.market import CorporateActionRead
from app.services.corporate_actions import (
    CorporateActionProcessingError,
    list_corporate_action_entitlements,
    process_portfolio_corporate_actions,
    register_terminal_cash_settlement,
    resolve_broker_corporate_action_settlement,
)
from app.services.instrument_lifecycle import (
    InstrumentLifecycleError,
    list_instrument_lifecycle_applications,
    process_due_instrument_lifecycle_events,
    process_instrument_lifecycle_application,
    register_symbol_change,
)

__all__ = ["CorporateActionProcessingError", "InstrumentLifecycleError"]


def create_symbol_change_use_case(
    db: Session,
    *,
    user_id: str,
    payload: CorporateActionSymbolChangeCreate,
) -> InstrumentLifecycleEventApplicationRead:
    application = register_symbol_change(db, user_id=user_id, payload=payload)
    today = now_china().date()
    if application.effective_date <= today:
        application = process_instrument_lifecycle_application(
            db,
            application_id=application.id,
            as_of=today,
            actor_user_id=user_id,
        )
    db.commit()
    db.refresh(application)
    return InstrumentLifecycleEventApplicationRead.model_validate(application)


def query_instrument_lifecycle_events(
    db: Session,
    *,
    lifecycle_status: str | None,
    limit: int,
) -> list[InstrumentLifecycleEventApplicationRead]:
    return [
        InstrumentLifecycleEventApplicationRead.model_validate(row)
        for row in list_instrument_lifecycle_applications(
            db,
            status=lifecycle_status,
            limit=limit,
        )
    ]


def process_instrument_lifecycle_events_use_case(
    db: Session,
    *,
    user_id: str,
    payload: InstrumentLifecycleProcessRequest,
) -> list[InstrumentLifecycleEventApplicationRead]:
    rows = process_due_instrument_lifecycle_events(
        db,
        as_of=payload.as_of,
        actor_user_id=user_id,
    )
    db.commit()
    return [InstrumentLifecycleEventApplicationRead.model_validate(row) for row in rows]


def process_due_lifecycle_events_use_case(
    db: Session,
    *,
    as_of: date,
    actor_user_id: str | None = None,
) -> list[InstrumentLifecycleEventApplicationRead]:
    rows = process_due_instrument_lifecycle_events(
        db,
        as_of=as_of,
        actor_user_id=actor_user_id,
    )
    db.commit()
    return [InstrumentLifecycleEventApplicationRead.model_validate(row) for row in rows]


def create_terminal_cash_settlement_use_case(
    db: Session,
    *,
    user_id: str,
    payload: CorporateActionTerminalSettlementCreate,
) -> CorporateActionRead:
    action = register_terminal_cash_settlement(db, user_id=user_id, payload=payload)
    db.commit()
    db.refresh(action)
    return CorporateActionRead.model_validate(action)


def query_corporate_action_entitlements(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    account_id: str | None,
    status: str | None,
    limit: int,
) -> list[CorporateActionEntitlementRead]:
    rows = list_corporate_action_entitlements(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        account_id=account_id,
        status=status,
        limit=limit,
    )
    return [CorporateActionEntitlementRead.model_validate(row) for row in rows]


def process_corporate_actions_use_case(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    payload: CorporateActionProcessRequest,
) -> list[CorporateActionEntitlementRead]:
    rows = process_portfolio_corporate_actions(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        as_of=payload.as_of,
    )
    db.commit()
    return [CorporateActionEntitlementRead.model_validate(row) for row in rows]


def resolve_broker_settlement_use_case(
    db: Session,
    *,
    user_id: str,
    settlement_id: str,
    payload: CorporateActionBrokerSettlementResolve,
) -> CorporateActionBrokerSettlementRead:
    settlement = resolve_broker_corporate_action_settlement(
        db,
        user_id=user_id,
        settlement_id=settlement_id,
        expected_review_version=payload.expected_review_version,
        resolution=payload.resolution,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(settlement)
    return CorporateActionBrokerSettlementRead.model_validate(settlement)
