"""向标准数据转换器提供原生第三方包客户端，不代理具体 API 调用。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.data.connectors import ConnectorCredentials
from app.domain.data import ConnectorCode


class SourcePackageRegistryError(RuntimeError):
    """原生来源包没有正确注册或无法创建客户端。"""


type SourcePackageClientFactory = Callable[[ConnectorCredentials], object]


@dataclass(frozen=True, slots=True)
class SourcePackageRegistration:
    """包加载信息；返回值必须是第三方包本身提供的模块或客户端。"""

    connector_code: ConnectorCode
    package_name: str
    package_version: str
    documentation_url: str
    client_factory: SourcePackageClientFactory

    def __post_init__(self) -> None:
        for field_name in ("package_name", "package_version", "documentation_url"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} 不能为空。")
        if not callable(self.client_factory):
            raise TypeError("client_factory 必须可调用。")


class SourcePackageRegistry:
    """只负责原生包客户端的装配和生命周期，不提供 execute/fetch 代理。"""

    def __init__(self) -> None:
        self._registrations: dict[ConnectorCode, SourcePackageRegistration] = {}
        self._sealed = False

    def register(self, registration: SourcePackageRegistration) -> None:
        if self._sealed:
            raise SourcePackageRegistryError("SourcePackageRegistry 已封存。")
        if not isinstance(registration, SourcePackageRegistration):
            raise TypeError("registration 类型无效。")
        if registration.connector_code in self._registrations:
            raise SourcePackageRegistryError(
                f"来源包已注册：{registration.connector_code.value}。"
            )
        self._registrations[registration.connector_code] = registration

    def seal(self) -> None:
        if not self._registrations:
            raise SourcePackageRegistryError("空来源包注册表不能封存。")
        self._sealed = True

    def open_client(
        self,
        connector_code: ConnectorCode,
        credentials: ConnectorCredentials,
    ) -> object:
        """返回来源包的原生对象；调用哪个 API 以及如何转换由标准数据转换器决定。"""

        registration = self.describe(connector_code)
        client = registration.client_factory(credentials)
        if client is None:
            raise SourcePackageRegistryError(
                f"来源包没有返回原生客户端：{connector_code.value}。"
            )
        return client

    def describe(self, connector_code: ConnectorCode) -> SourcePackageRegistration:
        if not self._sealed:
            raise SourcePackageRegistryError("SourcePackageRegistry 必须先封存。")
        try:
            return self._registrations[connector_code]
        except KeyError:
            raise SourcePackageRegistryError(
                f"来源包未注册：{connector_code.value}。"
            ) from None

    @property
    def registrations(self) -> tuple[SourcePackageRegistration, ...]:
        if not self._sealed:
            raise SourcePackageRegistryError("SourcePackageRegistry 必须先封存。")
        return tuple(
            self._registrations[key]
            for key in sorted(self._registrations, key=lambda item: item.value)
        )


__all__ = (
    "SourcePackageClientFactory",
    "SourcePackageRegistration",
    "SourcePackageRegistry",
    "SourcePackageRegistryError",
)
