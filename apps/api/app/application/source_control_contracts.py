"""来源控制面与 HTTP 无关的请求、权限和错误契约。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

_MAX_PAGE_SIZE = 200


class CatalogAccessError(RuntimeError):
    pass


class CatalogNotFoundError(CatalogAccessError):
    pass


class CatalogValidationError(CatalogAccessError):
    pass


class CatalogPermissionDeniedError(CatalogAccessError):
    pass


class CatalogCursorError(CatalogValidationError):
    pass


class CatalogServiceUnavailableError(CatalogAccessError):
    pass


@dataclass(frozen=True, slots=True)
class CatalogPrincipal:
    subject: str
    roles: frozenset[str]

    def __post_init__(self) -> None:
        if not self.subject or not self.roles:
            raise ValueError("目录访问主体必须包含稳定 subject 和至少一个 role。")


@dataclass(frozen=True, slots=True)
class CatalogPageRequest:
    limit: int = 50
    cursor: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.limit, bool) or not 1 <= self.limit <= _MAX_PAGE_SIZE:
            raise CatalogValidationError(f"limit 必须在 1 到 {_MAX_PAGE_SIZE} 之间。")


@dataclass(frozen=True, slots=True)
class SourceCatalogFilter:
    connector_code: str | None = None
    environment: str | None = None
    health_status: str | None = None
    search: str | None = None


@dataclass(frozen=True, slots=True)
class SourceConnectionTestRequest:
    connector_code: str
    connector_revision: int
    credential_ref: str | None
    config: Mapping[str, object]
    credentials: Mapping[str, str] | None = field(default=None, repr=False)
    source_id: str | None = None


@dataclass(frozen=True, slots=True)
class ConfigureSourceRequest:
    connector_revision: int
    expected_lock_version: int | None
    name: str
    environment: str
    credential_ref: str | None
    config: Mapping[str, object]
    enabled: bool
    health_check_interval_seconds: int
    quota_policy: Mapping[str, object]
    compliance_policy: Mapping[str, object]
    credentials: Mapping[str, str] | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class SetSourceEnabledRequest:
    expected_lock_version: int
    enabled: bool


__all__ = (
    "CatalogCursorError",
    "CatalogNotFoundError",
    "CatalogPageRequest",
    "CatalogPermissionDeniedError",
    "CatalogPrincipal",
    "CatalogServiceUnavailableError",
    "CatalogValidationError",
    "ConfigureSourceRequest",
    "SetSourceEnabledRequest",
    "SourceCatalogFilter",
    "SourceConnectionTestRequest",
)
