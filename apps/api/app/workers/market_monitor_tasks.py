"""用研究队列刷新盘后市场状态、盘中快照及题材观察。"""

from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_anomalies import refresh_market_anomalies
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
