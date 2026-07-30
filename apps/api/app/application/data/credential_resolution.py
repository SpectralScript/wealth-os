"""Source credential_ref 的最小权限解析端口。"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.application.data.connectors import ConnectorCredentials
from app.domain.data import CredentialRef


class CredentialResolutionError(RuntimeError):
    """凭证无法安全解析；错误正文不得包含 secret。"""


@runtime_checkable
class SourceCredentialResolver(Protocol):
    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials: ...


__all__ = (
    "CredentialResolutionError",
    "SourceCredentialResolver",
)
