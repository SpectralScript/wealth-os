from app.application.broker_operations import (
    process_due_broker_fx_submissions_use_case,
    reconcile_due_broker_accounts_use_case,
)
from app.db.session import SessionLocal
from app.workers.broker_celery_app import broker_celery_app


@broker_celery_app.task(
    name="wealth_quant.broker.reconcile_due",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def reconcile_due_broker_accounts_task() -> None:
    with SessionLocal() as db:
        reconcile_due_broker_accounts_use_case(db)


@broker_celery_app.task(
    name="wealth_quant.broker.process_fx_submissions",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def process_due_broker_fx_submissions_task() -> None:
    with SessionLocal() as db:
        process_due_broker_fx_submissions_use_case(db)
