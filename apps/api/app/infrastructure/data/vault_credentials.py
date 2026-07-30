"""HashiCorp Vault KV v2 Source 凭证解析适配器。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import quote, urlsplit

import httpx

from app.application.data.connectors import ConnectorCredentials
from app.application.data.credential_resolution import CredentialResolutionError
from app.domain.data import CredentialRef


@dataclass(frozen=True, slots=True)
class VaultReadRequest:
    url: str
    token: str = field(repr=False)
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class VaultReadResponse:
    status_code: int
    payload: Mapping[str, object] = field(repr=False)


class VaultTransport(Protocol):
    def read(self, request: VaultReadRequest) -> VaultReadResponse: ...


class HttpxVaultTransport:
    def read(self, request: VaultReadRequest) -> VaultReadResponse:
        try:
            with httpx.Client(
                timeout=request.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.get(
                    request.url,
                    headers={
                        "Accept": "application/json",
                        "X-Vault-Token": request.token,
                    },
                )
            payload = response.json() if response.content else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise CredentialResolutionError("Vault 凭证读取失败。") from exc
        if not isinstance(payload, dict):
            raise CredentialResolutionError("Vault 响应格式无效。")
        return VaultReadResponse(response.status_code, payload)


class HashiCorpVaultCredentialResolver:
    """仅在 Connector 调用边界解析 KV v2 数据，实例不缓存 secret。"""

    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        transport: VaultTransport | None = None,
        timeout_seconds: float = 5,
    ) -> None:
        parsed = urlsplit(base_url.rstrip("/"))
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Vault base_url 必须是无凭证的 HTTPS 根地址。")
        if not isinstance(token, str) or not token:
            raise ValueError("Vault token 不能为空。")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= 30
        ):
            raise ValueError("Vault timeout_seconds 必须在 (0, 30]。")
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._transport = transport or HttpxVaultTransport()
        self._timeout_seconds = float(timeout_seconds)

    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials:
        parsed = urlsplit(credential_ref.to_persistence_value())
        mount = quote(parsed.netloc, safe="")
        path = "/".join(quote(item, safe="") for item in parsed.path.strip("/").split("/"))
        response = self._transport.read(
            VaultReadRequest(
                url=f"{self._base_url}/v1/{mount}/data/{path}",
                token=self._token,
                timeout_seconds=self._timeout_seconds,
            )
        )
        if response.status_code in {401, 403}:
            raise CredentialResolutionError("Vault 拒绝当前凭证引用。")
        if response.status_code == 404:
            raise CredentialResolutionError("Vault 凭证引用不存在。")
        if response.status_code != 200:
            raise CredentialResolutionError("Vault 暂时无法解析凭证。")
        outer = response.payload.get("data")
        inner = outer.get("data") if isinstance(outer, Mapping) else None
        if not isinstance(inner, Mapping) or not inner:
            raise CredentialResolutionError("Vault KV v2 响应缺少凭证数据。")
        values: dict[str, str] = {}
        for key, value in inner.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise CredentialResolutionError("Vault 凭证字段必须是字符串。")
            values[key] = value
        try:
            return ConnectorCredentials(values)
        except (TypeError, ValueError) as exc:
            raise CredentialResolutionError("Vault 凭证字段不符合 Connector 契约。") from exc


__all__ = (
    "HashiCorpVaultCredentialResolver",
    "HttpxVaultTransport",
    "VaultReadRequest",
    "VaultReadResponse",
    "VaultTransport",
)
