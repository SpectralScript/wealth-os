from sqlalchemy.orm import Session

from app.services.broker_accounts import reconcile_due_broker_accounts
from app.services.broker_fx_conversions import process_due_broker_fx_submissions


def reconcile_due_broker_accounts_use_case(db: Session) -> None:
    reconcile_due_broker_accounts(db)
    db.commit()


def process_due_broker_fx_submissions_use_case(db: Session) -> None:
    process_due_broker_fx_submissions(db)
    db.commit()
