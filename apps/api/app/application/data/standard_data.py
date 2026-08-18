"""标准数据的内部应用接口。

FastAPI 和 Python 策略接口都应适配这一层，不能各自实现来源选择、转换或物化规则。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.application.data.materialized_standard_data import (
    MaterializedStandardDataService,
    StandardDataMaterializationResult,
    StandardDataPartitionOverview,
)
from app.application.data.standard_data_catalog import StandardDataCatalog, StandardDataItem
from app.application.data.standard_data_filters import StandardDataFilter
from app.application.data.standard_data_runtime import (
    LiveStandardDataResult,
    LiveStandardDataService,
)


@dataclass(frozen=True, slots=True)
class StandardDataReadRequest:
    """内部按需读取请求；不包含 HTTP、认证或序列化概念。"""

    object_ids: tuple[str, ...]
    start: datetime
    end: datetime
    refresh: Literal["if_missing_or_stale", "rematerialize", "stored_only"] = (
        "if_missing_or_stale"
    )
    limit: int = 5_000
    filters: tuple[StandardDataFilter, ...] = ()


@dataclass(frozen=True, slots=True)
class LiveStandardDataRequest:
    """内部实时读取请求。"""

    limit: int = 500
    index_scope: str = "沪深重要指数"


class StandardDataApplicationService:
    """标准数据唯一内部入口，统一目录、正式物化读取与实时读取。"""

    def __init__(
        self,
        *,
        materialized: MaterializedStandardDataService,
        live: LiveStandardDataService,
        catalog: StandardDataCatalog | None = None,
    ) -> None:
        self._catalog = catalog or StandardDataCatalog()
        self._materialized = materialized
        self._live = live

    def list_items(self, *, search: str | None = None) -> tuple[StandardDataItem, ...]:
        return self._catalog.list_items(search=search)

    def get_item(self, item_code: str) -> StandardDataItem:
        return self._catalog.get_item(item_code)

    def read(
        self,
        item_code: str,
        request: StandardDataReadRequest,
    ) -> StandardDataMaterializationResult:
        return self._materialized.read(
            item_code,
            object_ids=request.object_ids,
            start=request.start,
            end=request.end,
            refresh=request.refresh,
            limit=request.limit,
            filters=request.filters,
        )

    def list_partitions(
        self,
        item_code: str,
        *,
        status: Literal["all", "fresh", "stale"] = "all",
    ) -> StandardDataPartitionOverview:
        return self._materialized.list_partitions(item_code, status=status)

    def live(
        self,
        item_code: str,
        request: LiveStandardDataRequest,
    ) -> LiveStandardDataResult:
        return self._live.query(
            item_code,
            limit=request.limit,
            index_scope=request.index_scope,
        )


class StandardDataPythonStrategyInterface:
    """供 Python 策略运行时注入的进程内接口，不经过 FastAPI 或 HTTP。"""

    def __init__(self, service: StandardDataApplicationService) -> None:
        self._service = service

    def read(
        self,
        item_code: str,
        *,
        object_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        refresh: Literal["if_missing_or_stale", "rematerialize", "stored_only"] = (
            "if_missing_or_stale"
        ),
        limit: int = 5_000,
        filters: tuple[StandardDataFilter, ...] = (),
    ) -> tuple[dict[str, object], ...]:
        """按需物化并读取持久化标准数据，向策略隐藏应用层结果对象。"""

        return self._service.read(
            item_code,
            StandardDataReadRequest(
                object_ids=object_ids,
                start=start,
                end=end,
                refresh=refresh,
                limit=limit,
                filters=filters,
            ),
        ).rows

    def live(
        self,
        item_code: str,
        *,
        limit: int = 500,
        index_scope: str = "沪深重要指数",
    ) -> tuple[dict[str, object], ...]:
        """读取实时标准数据，并向策略隐藏应用层结果对象。"""

        return self._service.live(
            item_code,
            LiveStandardDataRequest(limit=limit, index_scope=index_scope),
        ).rows


__all__ = (
    "LiveStandardDataRequest",
    "StandardDataApplicationService",
    "StandardDataFilter",
    "StandardDataPythonStrategyInterface",
    "StandardDataReadRequest",
)
