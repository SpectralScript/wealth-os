import logging

from app.core.time import now_china
from app.db.session import SessionLocal
from app.services.instrument_lifecycle import (
    process_due_instrument_lifecycle_events,
)
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.market.apply_instrument_lifecycle_events",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def apply_instrument_lifecycle_events_task() -> None:
    with SessionLocal() as db:
        try:
            as_of = now_china().date()
            rows = process_due_instrument_lifecycle_events(db, as_of=as_of)
            db.commit()
            logger.info(
                "证券身份事件自动处理完成：到期 %s 条，已应用 %s 条，阻断 %s 条。",
                len(rows),
                sum(row.status == "applied" for row in rows),
                sum(row.status == "blocked" for row in rows),
            )
        except Exception:
            db.rollback()
            logger.exception("证券身份事件自动处理失败。")
            raise
