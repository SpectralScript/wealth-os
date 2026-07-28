import logging

from app.application.data_products import (
    dispatch_data_outbox_use_case,
    execute_pipeline_run_use_case,
)
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.data.dispatch_outbox",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def dispatch_data_outbox_task() -> None:
    with SessionLocal() as db:
        published = dispatch_data_outbox_use_case(
            db,
            send_task=data_celery_app.send_task,
            queue=settings.celery_data_queue,
        )
        if published:
            logger.info("数据 outbox 已发布 %s 个 Pipeline 任务。", published)


@data_celery_app.task(
    name="wealth_quant.data.execute_pipeline",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def execute_data_pipeline_task(pipeline_run_id: str) -> None:
    with SessionLocal() as db:
        try:
            snapshot = execute_pipeline_run_use_case(
                db,
                pipeline_run_id=pipeline_run_id,
                settings=settings,
            )
            if snapshot is not None:
                logger.info(
                    "数据 Pipeline %s 完成，生成 Snapshot %s，共 %s 行。",
                    pipeline_run_id,
                    snapshot.id,
                    snapshot.row_count,
                )
        except Exception:
            logger.exception("数据 Pipeline %s 执行失败。", pipeline_run_id)
            raise
