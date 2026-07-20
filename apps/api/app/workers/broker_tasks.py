from app.db.session import SessionLocal
from app.services.broker_accounts import reconcile_due_broker_accounts
from app.services.broker_fx_conversions import process_due_broker_fx_submissions
from app.workers.broker_celery_app import broker_celery_app


@broker_celery_app.task(
    name="wealth_quant.broker.reconcile_due",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def reconcile_due_broker_accounts_task() -> None:
    with SessionLocal() as db:
        reconcile_due_broker_accounts(db)
        db.commit()


@broker_celery_app.task(
    name="wealth_quant.broker.process_fx_submissions",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def process_due_broker_fx_submissions_task() -> None:
    with SessionLocal() as db:
        process_due_broker_fx_submissions(db)
        db.commit()
