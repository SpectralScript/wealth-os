"""Source credential_ref 的最小权限解析端口。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from app.application.data.connectors import ConnectorCredentials
from app.domain.data import CredentialRef, SourceConnector


class CredentialResolutionError(RuntimeError):
    """凭证无法安全解析；错误正文不得包含 secret。"""


@runtime_checkable
class SourceCredentialResolver(Protocol):
    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials: ...


@runtime_checkable
class SourceCredentialProtector(Protocol):
    """把用户直接提交的凭证加密为可持久化的内部引用。"""

    def protect(self, credentials: Mapping[str, str]) -> CredentialRef: ...


def resolve_connector_credentials(
    connector: SourceConnector,
    resolver: SourceCredentialResolver,
    credential_ref: CredentialRef,
) -> ConnectorCredentials:
    """无凭证连接器直接使用空凭证，其他连接器仍通过 Vault 解析。"""

    properties = connector.credential_schema.get("properties")
    if not isinstance(properties, Mapping) or not properties:
        return ConnectorCredentials({})
    return resolver.resolve(credential_ref)


__all__ = (
    "CredentialResolutionError",
    "SourceCredentialProtector",
    "SourceCredentialResolver",
    "resolve_connector_credentials",
)
