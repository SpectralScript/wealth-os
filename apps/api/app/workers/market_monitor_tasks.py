"""用研究队列刷新盘后市场状态、盘中快照及题材观察。"""

from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.factor_close_feed import refresh_factor_close_feeds
from app.infrastructure.wealth_quant.factor_preview_refresh import (
    prioritize_factor_close_previews,
    refresh_factor_previews,
)
from app.infrastructure.wealth_quant.market_anomalies import refresh_market_anomalies
from app.infrastructure.wealth_quant.market_direction_forward import (
    refresh_market_direction_forward_feeds,
)
from app.infrastructure.wealth_quant.market_environment import refresh_market_environment
from app.infrastructure.wealth_quant.market_industry_directory import (
    refresh_market_industry_directory,
)
from app.infrastructure.wealth_quant.market_instrument_search import refresh_instrument_directories
from app.infrastructure.wealth_quant.market_intraday import refresh_market_intraday
from app.infrastructure.wealth_quant.market_structure import refresh_market_structure
from app.infrastructure.wealth_quant.stock_clustering import refresh_stock_clustering
from app.workers.celery_app import celery_app


@celery_app.task(
    name="wealth_os.market_monitor.record_close_state",
)  # type: ignore[untyped-decorator]
def record_market_close_state() -> None:
    refresh_market_environment(scheduled=True)


@celery_app.task(
    name="wealth_os.market_monitor.refresh_factor_previews",
    soft_time_limit=420,
    time_limit=480,
)  # type: ignore[untyped-decorator]
def refresh_factor_preview_batch(request_key: str | None = None, *, quick: bool = False) -> None:
    refresh_factor_previews(request_key, quick=quick)


@celery_app.task(
    name="wealth_os.market_monitor.refresh_factor_close_inputs",
)  # type: ignore[untyped-decorator]
def refresh_factor_close_batch() -> None:
    updates = refresh_factor_close_feeds()
    if updates:
        prioritize_factor_close_previews(tuple(subject for subject, _, _ in updates))
        refresh_factor_preview_batch.apply_async()
    refresh_market_direction_forward_feeds()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_anomalies",
)  # type: ignore[untyped-decorator]
def refresh_market_anomalies_batch() -> None:
    refresh_market_anomalies()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_stock_clusters",
)  # type: ignore[untyped-decorator]
def refresh_market_stock_clusters() -> None:
    refresh_stock_clustering()


@celery_app.task(
    name="wealth_os.market_monitor.record_intraday",
)  # type: ignore[untyped-decorator]
def record_market_intraday() -> None:
    refresh_market_intraday()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_structure",
)  # type: ignore[untyped-decorator]
def refresh_market_structure_batch() -> None:
    refresh_market_structure()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_directories",
)  # type: ignore[untyped-decorator]
def refresh_market_directories() -> None:
    source = enabled_tushare_source()
    if source is None:
        return
    refresh_instrument_directories(source)
    refresh_market_industry_directory()
