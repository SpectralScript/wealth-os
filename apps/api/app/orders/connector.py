from __future__ import annotations

import json
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Protocol
from urllib.parse import quote, urlparse

from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.schemas.broker import BrokerAccountSnapshotCreate


class BrokerConnectorError(RuntimeError):
    """独立券商 connector 无法返回可信的标准化账户快照。"""


class ConnectorHttpTransport(Protocol):
    def get(
        self,
        *,
        url: str,
        headers: dict[str, str],
        timeout_seconds: int,
        response_limit_bytes: int,
    ) -> bytes:
        """执行只读请求并返回受大小限制的响应 body。"""


class UrlLibConnectorHttpTransport:
    def get(
        self,
        *,
        url: str,
        headers: dict[str, str],
        timeout_seconds: int,
        response_limit_bytes: int,
    ) -> bytes:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
            raise BrokerConnectorError("券商 connector 请求地址无效。")
        connection_type = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
        connection = connection_type(
            parsed.hostname,
            port=parsed.port,
            timeout=timeout_seconds,
        )
        try:
            path = parsed.path or "/"
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                raise BrokerConnectorError(
                    f"券商 connector 请求失败，HTTP 状态码 {response.status}。"
                )
            content_type = response.headers.get_content_type()
            if content_type != "application/json":
                raise BrokerConnectorError("券商 connector 返回的内容类型不是 JSON。")
            body = response.read(response_limit_bytes + 1)
        except (TimeoutError, OSError, HTTPException) as exc:
            raise BrokerConnectorError("券商 connector 当前不可达。") from exc
        finally:
            connection.close()
        if len(body) > response_limit_bytes:
            raise BrokerConnectorError("券商 connector 响应超过允许大小。")
        return body


class BrokerConnectorSnapshotPuller:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: ConnectorHttpTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport or UrlLibConnectorHttpTransport()

    def pull_snapshot(
        self,
        *,
        connection_id: str,
        external_account_id: str,
    ) -> BrokerAccountSnapshotCreate:
        endpoint = self._settings.broker_connector_endpoints.get(connection_id)
        token = self._settings.broker_connector_tokens.get(connection_id)
        if endpoint is None or token is None:
            raise BrokerConnectorError("该券商连接尚未配置主动补拉 connector。")
        account_path = quote(external_account_id, safe="")
        url = f"{endpoint.rstrip('/')}/v1/accounts/{account_path}/snapshot"
        body = self._transport.get(
            url=url,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token.get_secret_value()}",
                "User-Agent": "WealthQuant-BrokerWorker/1",
            },
            timeout_seconds=self._settings.broker_connector_timeout_seconds,
            response_limit_bytes=self._settings.broker_connector_response_limit_bytes,
        )
        try:
            payload = json.loads(body)
            return BrokerAccountSnapshotCreate.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise BrokerConnectorError("券商 connector 返回的账户快照不符合标准协议。") from exc
