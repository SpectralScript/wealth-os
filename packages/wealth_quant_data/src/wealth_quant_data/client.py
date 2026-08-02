"""同步/异步数据平台 HTTP client。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast
from urllib.parse import quote

import httpx

from .contracts import (
    ASSET_DETAIL_PATH,
    CREATE_RUN_PATH,
    EXPORTS_PATH,
    FITNESS_PATH,
    LINEAGE_PATH,
    LIST_ASSETS_PATH,
    LIST_STANDARD_DATA_PATH,
    QUERY_PATH,
    RUN_DETAIL_PATH,
    STANDARD_DATA_DETAIL_PATH,
    STANDARD_DATA_LIVE_PATH,
    STANDARD_DATA_READ_PATH,
)
from .errors import DataAPIError, DataContractError, DataRunTimeoutError, DataTransportError
from .models import (
    ExportResult,
    FitnessRequest,
    JsonObject,
    QueryRequest,
    QueryResult,
    RunRequest,
    RunStatus,
    StandardDataFilter,
)

type TokenProvider = str | Callable[[], str]
type QueryParameter = str | int | float | bool | None
type QueryParameters = Mapping[str, QueryParameter]

TERMINAL_RUN_STATUSES = frozenset({"succeeded", "failed", "cancelled"})


def _encode_path(value: str) -> str:
    if not value:
        raise ValueError("路径标识不能为空。")
    return quote(value, safe="")


def _request_time(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("start 和 end 必须包含时区。")
    return value.isoformat()


def _authorization_headers(token: TokenProvider) -> dict[str, str]:
    value = token() if callable(token) else token
    if not value:
        raise DataTransportError("认证 token 为空。")
    return {
        "Authorization": f"Bearer {value}",
        "Accept": "application/json",
        "User-Agent": "wealth-quant-data/0.1.0",
    }


def _decode_response(response: httpx.Response) -> JsonObject:
    try:
        payload = cast(object, response.json())
    except ValueError as error:
        raise DataTransportError(
            f"数据平台返回非 JSON 响应（HTTP {response.status_code}）。"
        ) from error
    if not isinstance(payload, dict) or not all(isinstance(key, str) for key in payload):
        raise DataContractError("数据平台响应根节点必须是 object。")
    result = cast(JsonObject, payload)
    if response.is_error:
        detail = result.get("detail")
        code = f"http_{response.status_code}"
        message = response.reason_phrase
        if isinstance(detail, dict):
            detail_code = detail.get("code")
            detail_message = detail.get("message")
            if isinstance(detail_code, str):
                code = detail_code
            if isinstance(detail_message, str):
                message = detail_message
        raise DataAPIError(
            status_code=response.status_code,
            code=code,
            message=message,
        )
    return result


def _require_mapping(value: object, field_name: str) -> JsonObject:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise DataContractError(f"响应字段 {field_name} 必须是 object。")
    return deepcopy(cast(JsonObject, value))


def _accepted_run_id(payload: Mapping[str, object]) -> str:
    run = payload.get("run")
    if not isinstance(run, dict):
        raise DataContractError("创建运行响应缺少 run。")
    run_id = run.get("id")
    if not isinstance(run_id, str) or not run_id:
        raise DataContractError("创建运行响应缺少 run.id。")
    return run_id


@dataclass(frozen=True, slots=True)
class AcceptedRun:
    run_id: str
    reused: bool
    _raw: JsonObject

    @classmethod
    def from_payload(cls, payload: JsonObject) -> AcceptedRun:
        reused = payload.get("reused")
        if not isinstance(reused, bool):
            raise DataContractError("创建运行响应缺少 reused。")
        return cls(
            run_id=_accepted_run_id(payload),
            reused=reused,
            _raw=deepcopy(payload),
        )

    def to_dict(self) -> JsonObject:
        return deepcopy(self._raw)


class AssetsResource:
    """资产目录的薄资源接口。"""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    def list(
        self,
        *,
        limit: int = 50,
        cursor: str | None = None,
        domain: str | None = None,
        asset_kind: str | None = None,
        lifecycle_status: str | None = None,
        search: str | None = None,
    ) -> JsonObject:
        params: dict[str, QueryParameter] = {"limit": limit}
        for key, value in (
            ("cursor", cursor),
            ("domain", domain),
            ("asset_kind", asset_kind),
            ("lifecycle_status", lifecycle_status),
            ("search", search),
        ):
            if value is not None:
                params[key] = value
        return self._client._request("GET", LIST_ASSETS_PATH, params=params)

    def get(self, asset_key: str) -> JsonObject:
        path = ASSET_DETAIL_PATH.format(asset_key=_encode_path(asset_key))
        return self._client._request("GET", path)


class AsyncAssetsResource:
    def __init__(self, client: AsyncDataClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        limit: int = 50,
        cursor: str | None = None,
        domain: str | None = None,
        asset_kind: str | None = None,
        lifecycle_status: str | None = None,
        search: str | None = None,
    ) -> JsonObject:
        params: dict[str, QueryParameter] = {"limit": limit}
        for key, value in (
            ("cursor", cursor),
            ("domain", domain),
            ("asset_kind", asset_kind),
            ("lifecycle_status", lifecycle_status),
            ("search", search),
        ):
            if value is not None:
                params[key] = value
        return await self._client._request("GET", LIST_ASSETS_PATH, params=params)

    async def get(self, asset_key: str) -> JsonObject:
        path = ASSET_DETAIL_PATH.format(asset_key=_encode_path(asset_key))
        return await self._client._request("GET", path)


class StandardDataResource:
    """标准数据目录、按需缓存读取、快照查询与实时直取的统一入口。"""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    def list(self, *, search: str | None = None) -> JsonObject:
        params: dict[str, QueryParameter] = {}
        if search is not None:
            params["search"] = search
        return self._client._request("GET", LIST_STANDARD_DATA_PATH, params=params)

    def get(self, item_code: str) -> JsonObject:
        path = STANDARD_DATA_DETAIL_PATH.format(item_code=_encode_path(item_code))
        return self._client._request("GET", path)

    def read(
        self,
        item_code: str,
        *,
        object_ids: tuple[str, ...] = (),
        start: datetime,
        end: datetime,
        refresh: Literal["if_stale", "force", "cache_only"] = "if_stale",
        limit: int = 5000,
        filters: tuple[StandardDataFilter, ...] = (),
    ) -> JsonObject:
        """优先读取对象级数据库缓存，缺失或过期时才请求外部数据源。"""
        path = STANDARD_DATA_READ_PATH.format(item_code=_encode_path(item_code))
        return self._client._request(
            "POST",
            path,
            json={
                "object_ids": list(object_ids),
                "start": _request_time(start),
                "end": _request_time(end),
                "refresh": refresh,
                "limit": limit,
                "filters": [condition.to_payload() for condition in filters],
            },
        )

    def live(
        self,
        item_code: str,
        *,
        limit: int = 500,
        index_scope: str = "沪深重要指数",
    ) -> JsonObject:
        path = STANDARD_DATA_LIVE_PATH.format(item_code=_encode_path(item_code))
        return self._client._request(
            "POST",
            path,
            json={"limit": limit, "index_scope": index_scope},
        )


class AsyncStandardDataResource:
    def __init__(self, client: AsyncDataClient) -> None:
        self._client = client

    async def list(self, *, search: str | None = None) -> JsonObject:
        params: dict[str, QueryParameter] = {}
        if search is not None:
            params["search"] = search
        return await self._client._request("GET", LIST_STANDARD_DATA_PATH, params=params)

    async def get(self, item_code: str) -> JsonObject:
        path = STANDARD_DATA_DETAIL_PATH.format(item_code=_encode_path(item_code))
        return await self._client._request("GET", path)

    async def read(
        self,
        item_code: str,
        *,
        object_ids: tuple[str, ...] = (),
        start: datetime,
        end: datetime,
        refresh: Literal["if_stale", "force", "cache_only"] = "if_stale",
        limit: int = 5000,
        filters: tuple[StandardDataFilter, ...] = (),
    ) -> JsonObject:
        path = STANDARD_DATA_READ_PATH.format(item_code=_encode_path(item_code))
        return await self._client._request(
            "POST",
            path,
            json={
                "object_ids": list(object_ids),
                "start": _request_time(start),
                "end": _request_time(end),
                "refresh": refresh,
                "limit": limit,
                "filters": [condition.to_payload() for condition in filters],
            },
        )

    async def live(
        self,
        item_code: str,
        *,
        limit: int = 500,
        index_scope: str = "沪深重要指数",
    ) -> JsonObject:
        path = STANDARD_DATA_LIVE_PATH.format(item_code=_encode_path(item_code))
        return await self._client._request(
            "POST",
            path,
            json={"limit": limit, "index_scope": index_scope},
        )


class DataClient:
    """目标数据 API 的同步薄 client；不执行任何服务端业务决策。"""

    def __init__(
        self,
        *,
        base_url: str,
        token: TokenProvider,
        timeout: float | httpx.Timeout = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = token
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
        )
        self.assets = AssetsResource(self)
        self.standard_data = StandardDataResource(self)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={str(self._http.base_url)!r}, token=<redacted>)"

    def __enter__(self) -> DataClient:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: QueryParameters | None = None,
        json: JsonObject | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> JsonObject:
        request_headers = _authorization_headers(self._token)
        if headers is not None:
            request_headers.update(headers)
        try:
            response = self._http.request(
                method,
                path,
                params=params,
                json=json,
                headers=request_headers,
            )
        except httpx.HTTPError as error:
            raise DataTransportError(f"数据平台请求失败：{error}") from error
        return _decode_response(response)

    def query(self, request: QueryRequest) -> QueryResult:
        return QueryResult.from_payload(
            self._request("POST", QUERY_PATH, json=request.to_payload())
        )

    def export(
        self,
        request: QueryRequest,
        *,
        format: str = "parquet",
        reason: str,
        ttl_seconds: int = 3_600,
        max_bytes: int = 64 * 1024 * 1024,
    ) -> ExportResult:
        payload: JsonObject = {
            "query": request.to_payload(),
            "format": format,
            "reason": reason,
            "ttl_seconds": ttl_seconds,
            "max_bytes": max_bytes,
        }
        return ExportResult.from_payload(
            self._request("POST", EXPORTS_PATH, json=payload)
        )

    def lineage(
        self,
        snapshot_id: str,
        *,
        include_consumers: bool = False,
        max_nodes: int = 200,
    ) -> JsonObject:
        return self._request(
            "GET",
            LINEAGE_PATH,
            params={
                "snapshot_id": snapshot_id,
                "include_consumers": include_consumers,
                "max_nodes": max_nodes,
            },
        )

    def evaluate_fitness(self, asset_key: str, request: FitnessRequest) -> JsonObject:
        path = FITNESS_PATH.format(asset_key=_encode_path(asset_key))
        return self._request("POST", path, json=request.to_payload())

    def create_run(
        self,
        asset_key: str,
        request: RunRequest,
        *,
        idempotency_key: str,
    ) -> AcceptedRun:
        path = CREATE_RUN_PATH.format(asset_key=_encode_path(asset_key))
        payload = self._request(
            "POST",
            path,
            json=request.to_payload(),
            headers={"Idempotency-Key": idempotency_key},
        )
        return AcceptedRun.from_payload(payload)

    def get_run(self, run_id: str) -> RunStatus:
        path = RUN_DETAIL_PATH.format(run_id=_encode_path(run_id))
        return RunStatus.from_detail_payload(self._request("GET", path))

    def wait_for_run(
        self,
        run_id: str,
        *,
        timeout: float = 300.0,
        poll_interval: float = 1.0,
    ) -> RunStatus:
        if timeout <= 0 or poll_interval <= 0:
            raise ValueError("timeout 与 poll_interval 必须大于 0。")
        deadline = time.monotonic() + timeout
        while True:
            status = self.get_run(run_id)
            if status.status in TERMINAL_RUN_STATUSES:
                return status
            if time.monotonic() >= deadline:
                raise DataRunTimeoutError(
                    f"DataRun {run_id} 未在 {timeout:g} 秒内进入终态。"
                )
            time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))


class AsyncDataClient:
    """与 DataClient 同契约的异步 transport 和非阻塞轮询。"""

    def __init__(
        self,
        *,
        base_url: str,
        token: TokenProvider,
        timeout: float | httpx.Timeout = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
        )
        self.assets = AsyncAssetsResource(self)
        self.standard_data = AsyncStandardDataResource(self)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={str(self._http.base_url)!r}, token=<redacted>)"

    async def __aenter__(self) -> AsyncDataClient:
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: QueryParameters | None = None,
        json: JsonObject | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> JsonObject:
        request_headers = _authorization_headers(self._token)
        if headers is not None:
            request_headers.update(headers)
        try:
            response = await self._http.request(
                method,
                path,
                params=params,
                json=json,
                headers=request_headers,
            )
        except httpx.HTTPError as error:
            raise DataTransportError(f"数据平台请求失败：{error}") from error
        return _decode_response(response)

    async def query(self, request: QueryRequest) -> QueryResult:
        return QueryResult.from_payload(
            await self._request("POST", QUERY_PATH, json=request.to_payload())
        )

    async def export(
        self,
        request: QueryRequest,
        *,
        format: str = "parquet",
        reason: str,
        ttl_seconds: int = 3_600,
        max_bytes: int = 64 * 1024 * 1024,
    ) -> ExportResult:
        payload: JsonObject = {
            "query": request.to_payload(),
            "format": format,
            "reason": reason,
            "ttl_seconds": ttl_seconds,
            "max_bytes": max_bytes,
        }
        return ExportResult.from_payload(
            await self._request("POST", EXPORTS_PATH, json=payload)
        )

    async def lineage(
        self,
        snapshot_id: str,
        *,
        include_consumers: bool = False,
        max_nodes: int = 200,
    ) -> JsonObject:
        return await self._request(
            "GET",
            LINEAGE_PATH,
            params={
                "snapshot_id": snapshot_id,
                "include_consumers": include_consumers,
                "max_nodes": max_nodes,
            },
        )

    async def evaluate_fitness(
        self,
        asset_key: str,
        request: FitnessRequest,
    ) -> JsonObject:
        path = FITNESS_PATH.format(asset_key=_encode_path(asset_key))
        return await self._request("POST", path, json=request.to_payload())

    async def create_run(
        self,
        asset_key: str,
        request: RunRequest,
        *,
        idempotency_key: str,
    ) -> AcceptedRun:
        path = CREATE_RUN_PATH.format(asset_key=_encode_path(asset_key))
        payload = await self._request(
            "POST",
            path,
            json=request.to_payload(),
            headers={"Idempotency-Key": idempotency_key},
        )
        return AcceptedRun.from_payload(payload)

    async def get_run(self, run_id: str) -> RunStatus:
        path = RUN_DETAIL_PATH.format(run_id=_encode_path(run_id))
        return RunStatus.from_detail_payload(await self._request("GET", path))

    async def wait_for_run(
        self,
        run_id: str,
        *,
        timeout: float = 300.0,
        poll_interval: float = 1.0,
    ) -> RunStatus:
        if timeout <= 0 or poll_interval <= 0:
            raise ValueError("timeout 与 poll_interval 必须大于 0。")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            status = await self.get_run(run_id)
            if status.status in TERMINAL_RUN_STATUSES:
                return status
            if loop.time() >= deadline:
                raise DataRunTimeoutError(
                    f"DataRun {run_id} 未在 {timeout:g} 秒内进入终态。"
                )
            await asyncio.sleep(min(poll_interval, max(0.0, deadline - loop.time())))


__all__ = [
    "AcceptedRun",
    "AsyncDataClient",
    "AsyncStandardDataResource",
    "DataClient",
    "StandardDataResource",
    "TERMINAL_RUN_STATUSES",
]
