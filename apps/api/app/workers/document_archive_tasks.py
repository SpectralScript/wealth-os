import logging

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.document_archives import (
    enqueue_eligible_document_archives,
    process_due_document_archives,
)
from app.services.document_extractions import (
    enqueue_document_extractions,
    process_document_extractions,
)
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.research.archive_source_documents",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def archive_source_documents_task() -> None:
    with SessionLocal() as db:
        try:
            enqueue_summary = enqueue_eligible_document_archives(
                db,
                settings=settings,
            )
            process_summary = process_due_document_archives(
                db,
                settings=settings,
            )
            extraction_enqueue = enqueue_document_extractions(db)
            extraction_process = process_document_extractions(db, settings=settings)
            db.commit()
            logger.info(
                "研究原文归档完成：排队 %s 份，成功 %s 份，失败 %s 份，"
                "其中耗尽重试 %s 份；文本提取排队 %s 份，成功 %s 份，失败 %s 份。",
                enqueue_summary.queued,
                process_summary.completed,
                process_summary.failed,
                process_summary.exhausted,
                extraction_enqueue.queued,
                extraction_process.completed,
                extraction_process.failed,
            )
        except Exception:
            db.rollback()
            logger.exception("研究原文归档任务异常。")
            raise
