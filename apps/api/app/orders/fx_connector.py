from __future__ import annotations

import json
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Protocol, TypeVar
from urllib.parse import quote, urlencode, urlparse

from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.schemas.broker_fx import (
    BrokerFxConfirmationCreate,
    BrokerFxConversionCreate,
    BrokerFxStatusRead,
    BrokerFxSubmissionRead,
)


class BrokerFxConnectorError(RuntimeError):
    """独立券商 connector 无法提交或核验换汇。"""


ModelT = TypeVar("ModelT", bound=BaseModel)


class FxConnectorHttpTransport(Protocol):
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout_seconds: int,
        response_limit_bytes: int,
    ) -> bytes:
        """执行一次受限 connector 请求。"""


class HttpFxConnectorTransport:
    def request(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout_seconds: int,
        response_limit_bytes: int,
    ) -> bytes:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
            raise BrokerFxConnectorError("券商 FX connector 请求地址无效。")
        connection_type = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
        connection = connection_type(
            parsed.hostname,
            port=parsed.port,
            timeout=timeout_seconds,
        )
        try:
            path = parsed.path or "/"
            if parsed.query:
                path = f"{path}?{parsed.query}"
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                raise BrokerFxConnectorError(
                    f"券商 FX connector 请求失败，HTTP 状态码 {response.status}。"
                )
            if response.headers.get_content_type() != "application/json":
                raise BrokerFxConnectorError("券商 FX connector 返回的内容类型不是 JSON。")
            response_body = response.read(response_limit_bytes + 1)
        except (TimeoutError, OSError, HTTPException) as exc:
            raise BrokerFxConnectorError("券商 FX connector 当前不可达。") from exc
        finally:
            connection.close()
        if len(response_body) > response_limit_bytes:
            raise BrokerFxConnectorError("券商 FX connector 响应超过允许大小。")
        return response_body


class BrokerFxConnector:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: FxConnectorHttpTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport or HttpFxConnectorTransport()

    def submit(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConversionCreate,
    ) -> BrokerFxSubmissionRead:
        raw = self._request(
            connection_id=connection_id,
            method="POST",
            path=(
                f"/v1/accounts/{quote(external_account_id, safe='')}"
                "/fx-conversions"
            ),
            body=payload.model_dump(mode="json"),
        )
        return self._parse(raw, BrokerFxSubmissionRead)

    def confirm(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConfirmationCreate,
    ) -> BrokerFxSubmissionRead:
        raw = self._request(
            connection_id=connection_id,
            method="POST",
            path=(
                f"/v1/accounts/{quote(external_account_id, safe='')}"
                "/fx-conversions/confirm"
            ),
            body=payload.model_dump(mode="json"),
        )
        return self._parse(raw, BrokerFxSubmissionRead)

    def status(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        client_order_id: str,
        broker_order_id: str,
        source_currency: str,
        destination_currency: str,
    ) -> BrokerFxStatusRead:
        query = urlencode(
            {
                "broker_order_id": broker_order_id,
                "source_currency": source_currency,
                "destination_currency": destination_currency,
            }
        )
        raw = self._request(
            connection_id=connection_id,
            method="GET",
            path=(
                f"/v1/accounts/{quote(external_account_id, safe='')}"
                f"/fx-conversions/{quote(client_order_id, safe='')}?{query}"
            ),
            body=None,
        )
        return self._parse(raw, BrokerFxStatusRead)

    def _request(
        self,
        *,
        connection_id: str,
        method: str,
        path: str,
        body: dict[str, object] | None,
    ) -> bytes:
        endpoint = self._settings.broker_connector_endpoints.get(connection_id)
        token = self._settings.broker_connector_tokens.get(connection_id)
        if endpoint is None or token is None:
            raise BrokerFxConnectorError("该券商连接尚未配置 FX connector。")
        encoded = json.dumps(body).encode() if body is not None else None
        return self._transport.request(
            method=method,
            url=f"{endpoint.rstrip('/')}{path}",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token.get_secret_value()}",
                "Content-Type": "application/json",
                "User-Agent": "WealthQuant-BrokerWorker/1",
            },
            body=encoded,
            timeout_seconds=self._settings.broker_connector_timeout_seconds,
            response_limit_bytes=self._settings.broker_connector_response_limit_bytes,
        )

    @staticmethod
    def _parse(
        payload: bytes,
        model: type[ModelT],
    ) -> ModelT:
        try:
            return model.model_validate_json(payload)
        except ValidationError as exc:
            raise BrokerFxConnectorError(
                "券商 FX connector 返回的数据不符合标准协议。"
            ) from exc
