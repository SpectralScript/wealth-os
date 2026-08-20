"""来源控制面的凭据值对象与最小权限端口。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from urllib.parse import urlparse

_SECRET_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,127}")


class CredentialResolutionError(RuntimeError):
    """凭据无法安全解析；错误正文不得包含 secret。"""


class ConnectorCredentialError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True, init=False)
class ConnectorCredentials:
    _values: Mapping[str, str] = field(repr=False, compare=False)

    def __init__(self, values: Mapping[str, str]) -> None:
        normalized: dict[str, str] = {}
        for key, value in values.items():
            if not isinstance(key, str) or _SECRET_KEY_PATTERN.fullmatch(key) is None:
                raise ValueError("credential key 必须是小写 snake_case。")
            if not isinstance(value, str) or not value:
                raise ValueError("credential value 必须是非空字符串。")
            normalized[key] = value
        object.__setattr__(self, "_values", MappingProxyType(normalized))

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._values))

    def require(self, key: str) -> str:
        try:
            return self._values[key]
        except KeyError:
            raise ConnectorCredentialError(f"缺少 Connector 凭据字段：{key}。") from None

    def __repr__(self) -> str:
        return f"ConnectorCredentials(keys={self.keys!r}, values=<redacted>)"

    def __str__(self) -> str:
        return "<ConnectorCredentials redacted>"


@dataclass(frozen=True, slots=True)
class SourceCredentialRef:
    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not 1 <= len(self.value) <= 500:
            raise ValueError("credential_ref 必须是长度不超过 500 的 vault URI。")
        parsed = urlparse(self.value)
        if (
            parsed.scheme != "vault"
            or not parsed.netloc
            or not parsed.path.strip("/")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("credential_ref 必须是无用户信息、查询和片段的 vault URI。")

    def __repr__(self) -> str:
        return "SourceCredentialRef('vault://***')"

    def to_persistence_value(self) -> str:
        return self.value


@runtime_checkable
class SourceCredentialResolver(Protocol):
    def resolve(self, credential_ref: SourceCredentialRef) -> ConnectorCredentials: ...


@runtime_checkable
class SourceCredentialProtector(Protocol):
    def protect(self, credentials: Mapping[str, str]) -> SourceCredentialRef: ...


__all__ = (
    "ConnectorCredentials",
    "CredentialResolutionError",
    "SourceCredentialProtector",
    "SourceCredentialRef",
    "SourceCredentialResolver",
)
