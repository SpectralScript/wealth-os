from __future__ import annotations

import hashlib
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CorporateActionBrokerSettlement,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    CorporateActionLotAllocation,
    InstrumentLifecycleEventApplication,
    Position,
)

CORPORATE_ACTION_STATE_MODEL_VERSION = "corporate-action-state-v2"


def freeze_corporate_action_state(
    db: Session,
    *,
    portfolio_id: str,
    account_ids: list[str],
    as_of: date,
    instrument_ids: list[str] | None = None,
) -> dict[str, object]:
    """冻结已进入账户状态或仍待处理的公司行动证据。"""

    selected_account_ids = sorted(set(account_ids))
    covered_instrument_ids = set(instrument_ids or [])
    if selected_account_ids:
        covered_instrument_ids.update(
            instrument_id
            for instrument_id in db.scalars(
                select(Position.instrument_id).where(
                    Position.portfolio_id == portfolio_id,
                    Position.account_id.in_(selected_account_ids),
                    Position.instrument_id.is_not(None),
                    Position.quantity != 0,
                )
            )
            if instrument_id is not None
        )
    entitlements = list(
        db.scalars(
            select(CorporateActionEntitlement)
            .where(
                CorporateActionEntitlement.portfolio_id == portfolio_id,
                CorporateActionEntitlement.account_id.in_(selected_account_ids),
                CorporateActionEntitlement.record_date <= as_of,
            )
            .order_by(CorporateActionEntitlement.id.asc())
        )
    )
    entitlement_ids = [entitlement.id for entitlement in entitlements]
    events = (
        list(
            db.scalars(
                select(CorporateActionLedgerEvent)
                .where(
                    CorporateActionLedgerEvent.entitlement_id.in_(entitlement_ids),
                    CorporateActionLedgerEvent.effective_date <= as_of,
                    CorporateActionLedgerEvent.applied_at.is_not(None),
                )
                .order_by(CorporateActionLedgerEvent.id.asc())
            )
        )
        if entitlement_ids
        else []
    )
    event_ids = [event.id for event in events]
    allocation_ids = (
        list(
            db.scalars(
                select(CorporateActionLotAllocation.id)
                .where(CorporateActionLotAllocation.event_id.in_(event_ids))
                .order_by(CorporateActionLotAllocation.id.asc())
            )
        )
        if event_ids
        else []
    )
    settlements = (
        list(
            db.scalars(
                select(CorporateActionBrokerSettlement)
                .where(
                    CorporateActionBrokerSettlement.entitlement_id.in_(
                        entitlement_ids
                    ),
                    CorporateActionBrokerSettlement.settlement_date <= as_of,
                )
                .order_by(CorporateActionBrokerSettlement.id.asc())
            )
        )
        if entitlement_ids
        else []
    )
    lifecycle_applications = (
        list(
            db.scalars(
                select(InstrumentLifecycleEventApplication)
                .where(
                    InstrumentLifecycleEventApplication.instrument_id.in_(
                        covered_instrument_ids
                    )
                )
                .order_by(
                    InstrumentLifecycleEventApplication.effective_date.asc(),
                    InstrumentLifecycleEventApplication.id.asc(),
                )
            )
        )
        if covered_instrument_ids
        else []
    )
    payload: dict[str, object] = {
        "model_version": CORPORATE_ACTION_STATE_MODEL_VERSION,
        "as_of": as_of.isoformat(),
        "account_ids": selected_account_ids,
        "covered_instrument_ids": sorted(covered_instrument_ids),
        "corporate_action_ids": sorted(
            {entitlement.corporate_action_id for entitlement in entitlements}
        ),
        "entitlement_states": [
            {
                "id": entitlement.id,
                "input_hash": entitlement.input_hash,
                "status": entitlement.status,
            }
            for entitlement in entitlements
        ],
        "ledger_event_ids": event_ids,
        "lot_allocation_ids": allocation_ids,
        "broker_settlement_states": [
            {
                "id": settlement.id,
                "match_status": settlement.match_status,
                "review_status": settlement.review_status,
            }
            for settlement in settlements
        ],
        "pending_entitlement_ids": [
            entitlement.id
            for entitlement in entitlements
            if entitlement.status not in {"settled", "no_action"}
        ],
        "reconciliation_required_entitlement_ids": [
            entitlement.id
            for entitlement in entitlements
            if entitlement.status == "reconciliation_required"
        ],
        "instrument_lifecycle_event_states": [
            {
                "id": application.id,
                "corporate_action_id": application.corporate_action_id,
                "instrument_id": application.instrument_id,
                "event_type": application.event_type,
                "effective_date": application.effective_date.isoformat(),
                "status": application.status,
                "input_hash": application.input_hash,
            }
            for application in lifecycle_applications
        ],
    }
    payload["state_hash"] = hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return payload
