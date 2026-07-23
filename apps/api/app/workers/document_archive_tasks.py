import logging

from app.application.data_background import archive_source_documents_use_case
from app.core.config import get_settings
from app.db.session import SessionLocal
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
            archive_enqueue, archive_process, extraction_enqueue, extraction_process = (
                archive_source_documents_use_case(db, settings=settings)
            )
            logger.info(
                "研究原文归档完成：排队 %s 份，成功 %s 份，失败 %s 份，"
                "其中耗尽重试 %s 份；文本提取排队 %s 份，成功 %s 份，失败 %s 份。",
                archive_enqueue.queued,
                archive_process.completed,
                archive_process.failed,
                archive_process.exhausted,
                extraction_enqueue.queued,
                extraction_process.completed,
                extraction_process.failed,
            )
        except Exception:
            logger.exception("研究原文归档任务异常。")
            raise
