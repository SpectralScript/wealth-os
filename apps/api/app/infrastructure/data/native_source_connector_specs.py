"""包原生连接器的统一声明、注册与内置组合根。"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from types import MappingProxyType

from app.application.data import (
    ConnectorFactory,
    SourceApiGroupPresentation,
    SourceApiPresentation,
    SourceConnectorPresentation,
)
from app.application.data.connectors import ConnectorCredentials
from app.application.data.source_packages import (
    SourcePackageClientFactory,
    SourcePackageRegistration,
    SourcePackageRegistry,
    SourcePackageRegistryError,
)
from app.domain.data import (
    ConnectorCode,
    ConnectorImplementationRef,
    SourceConnector,
    StreamDefinition,
)
from app.infrastructure.data.akshare_api_catalog import akshare_api_groups
from app.infrastructure.data.connectors.akshare import (
    AkshareHistConnector,
    AkshareSdkTransport,
    akshare_connector_definition,
    akshare_hist_stream_definition,
)
from app.infrastructure.data.connectors.tushare import (
    HttpxTushareTransport,
    TushareDailyConnector,
    tushare_connector_definition,
    tushare_daily_stream_definition,
)
from app.infrastructure.data.tushare_api_catalog import tushare_api_groups

type SourceConnectorDefinitionFactory = Callable[[], SourceConnector]
type StreamDefinitionFactory = Callable[[], StreamDefinition]
type SourceApiGroupFactory = Callable[[], tuple[SourceApiGroupPresentation, ...]]

_FALLBACK_RELEASE_VERSION = "2026.07.31"


class NativeSourceConnectorSpecError(RuntimeError):
    """包原生连接器声明不完整、重复或与领域定义不一致。"""


@dataclass(frozen=True, slots=True)
class NativeSourceConnectorSpec:
    """新增包连接器所需的完整声明，不包含任何 API 调用代理。"""

    connector_code: ConnectorCode
    package_name: str
    distribution_name: str
    documentation_url: str
    client_factory: SourcePackageClientFactory
    api_groups_factory: SourceApiGroupFactory
    connector_definition_factory: SourceConnectorDefinitionFactory
    runtime_connector_factory: ConnectorFactory | None = None
    stream_definition_factories: tuple[StreamDefinitionFactory, ...] = ()
    stream_presentations: Mapping[str, SourceApiPresentation] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        for field_name in (
            "package_name",
            "distribution_name",
            "documentation_url",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} 不能为空。")
        for field_name in (
            "client_factory",
            "api_groups_factory",
            "connector_definition_factory",
        ):
            if not callable(getattr(self, field_name)):
                raise TypeError(f"{field_name} 必须可调用。")
        if self.runtime_connector_factory is not None and not callable(
            self.runtime_connector_factory
        ):
            raise TypeError("runtime_connector_factory 必须为空或可调用。")
        if not all(callable(factory) for factory in self.stream_definition_factories):
            raise TypeError("stream_definition_factories 必须全部可调用。")

    def package_version(self) -> tuple[str, str]:
        try:
            return version(self.distribution_name), "library"
        except PackageNotFoundError:
            return _FALLBACK_RELEASE_VERSION, "release_date"

    def package_registration(self) -> SourcePackageRegistration:
        package_version, _ = self.package_version()
        return SourcePackageRegistration(
            connector_code=self.connector_code,
            package_name=self.package_name,
            package_version=package_version,
            documentation_url=self.documentation_url,
            client_factory=self.client_factory,
        )

    def presentation(self) -> SourceConnectorPresentation:
        package_version, version_source = self.package_version()
        return SourceConnectorPresentation(
            connector_version=package_version,
            version_label=f"{self.package_name} {package_version}",
            version_source=version_source,
            apis=MappingProxyType(dict(self.stream_presentations)),
            package_name=self.package_name,
            access_mode="native_package",
            package_documentation_url=self.documentation_url,
            api_groups=self.api_groups_factory(),
        )

    def connector_definition(self) -> SourceConnector:
        definition = self.connector_definition_factory()
        if definition.code != self.connector_code:
            raise NativeSourceConnectorSpecError(
                f"{self.package_name} 的 ConnectorCode 与声明不一致。"
            )
        return definition

    def stream_definitions(self) -> tuple[StreamDefinition, ...]:
        definitions = tuple(factory() for factory in self.stream_definition_factories)
        for definition in definitions:
            if definition.connector_code != self.connector_code:
                raise NativeSourceConnectorSpecError(
                    f"{self.package_name} 的 StreamDefinition 连接器与声明不一致。"
                )
        return definitions

    def runtime_connector_registration(
        self,
    ) -> tuple[ConnectorImplementationRef, ConnectorFactory] | None:
        if self.runtime_connector_factory is None:
            return None
        return self.connector_definition().implementation_ref, self.runtime_connector_factory


class NativeSourceConnectorSpecRegistry:
    """统一装配包客户端、目录元数据以及连接器与 Stream 领域定义。"""

    def __init__(self) -> None:
        self._specs: dict[ConnectorCode, NativeSourceConnectorSpec] = {}
        self._sealed = False

    def register(self, spec: NativeSourceConnectorSpec) -> None:
        if self._sealed:
            raise NativeSourceConnectorSpecError("原生连接器规范注册表已封存。")
        if not isinstance(spec, NativeSourceConnectorSpec):
            raise TypeError("spec 类型无效。")
        if spec.connector_code in self._specs:
            raise NativeSourceConnectorSpecError(
                f"原生连接器规范已注册：{spec.connector_code.value}。"
            )
        self._specs[spec.connector_code] = spec

    def seal(self) -> None:
        if not self._specs:
            raise NativeSourceConnectorSpecError("空原生连接器规范注册表不能封存。")
        self._sealed = True

    @property
    def specs(self) -> tuple[NativeSourceConnectorSpec, ...]:
        self._require_sealed()
        return tuple(
            self._specs[key]
            for key in sorted(self._specs, key=lambda item: item.value)
        )

    def presentations(self) -> Mapping[str, SourceConnectorPresentation]:
        return MappingProxyType(
            {spec.connector_code.value: spec.presentation() for spec in self.specs}
        )

    def package_registry(self) -> SourcePackageRegistry:
        registry = SourcePackageRegistry()
        for spec in self.specs:
            registry.register(spec.package_registration())
        registry.seal()
        return registry

    def connector_definitions(self) -> tuple[SourceConnector, ...]:
        return tuple(spec.connector_definition() for spec in self.specs)

    def stream_definitions(self) -> tuple[StreamDefinition, ...]:
        return tuple(
            definition
            for spec in self.specs
            for definition in spec.stream_definitions()
        )

    def runtime_connector_registrations(
        self,
    ) -> tuple[tuple[ConnectorImplementationRef, ConnectorFactory], ...]:
        registrations = (
            spec.runtime_connector_registration() for spec in self.specs
        )
        return tuple(item for item in registrations if item is not None)

    def _require_sealed(self) -> None:
        if not self._sealed:
            raise NativeSourceConnectorSpecError("原生连接器规范注册表必须先封存。")


@lru_cache(maxsize=1)
def build_builtin_native_source_connector_spec_registry() -> (
    NativeSourceConnectorSpecRegistry
):
    """内置连接器唯一组合根；未来连接器只在这里增加一项声明。"""

    return build_native_source_connector_spec_registry((_akshare_spec(), _tushare_spec()))


def build_native_source_connector_spec_registry(
    specs: Iterable[NativeSourceConnectorSpec],
) -> NativeSourceConnectorSpecRegistry:
    """为内置或未来插件连接器构建同一种封存注册表。"""

    registry = NativeSourceConnectorSpecRegistry()
    for spec in specs:
        registry.register(spec)
    registry.seal()
    return registry


def _akshare_spec() -> NativeSourceConnectorSpec:
    return NativeSourceConnectorSpec(
        connector_code=ConnectorCode("akshare"),
        package_name="AKShare",
        distribution_name="akshare",
        documentation_url="https://akshare.akfamily.xyz/data/index.html",
        client_factory=_open_akshare,
        api_groups_factory=akshare_api_groups,
        connector_definition_factory=akshare_connector_definition,
        runtime_connector_factory=_open_akshare_runtime_connector,
        stream_definition_factories=(akshare_hist_stream_definition,),
        stream_presentations=MappingProxyType(
            {
                "stock_zh_a_hist": SourceApiPresentation(
                    display_name="A 股历史行情",
                    description=(
                        "优先读取东方财富提供的沪深京 A 股日频历史行情；"
                        "东财入口断连时，沪深股票会自动切换到腾讯历史行情入口。"
                    ),
                    documentation_url=(
                        "https://akshare.akfamily.xyz/data/stock/stock.html#id24"
                    ),
                )
            }
        ),
    )


def _tushare_spec() -> NativeSourceConnectorSpec:
    return NativeSourceConnectorSpec(
        connector_code=ConnectorCode("tushare"),
        package_name="TuShare",
        distribution_name="tushare",
        documentation_url="https://tushare.pro/document/2",
        client_factory=_open_tushare,
        api_groups_factory=tushare_api_groups,
        connector_definition_factory=tushare_connector_definition,
        runtime_connector_factory=_open_tushare_runtime_connector,
        stream_definition_factories=(tushare_daily_stream_definition,),
        stream_presentations=MappingProxyType(
            {
                "daily": SourceApiPresentation(
                    display_name="A 股日线行情",
                    description=(
                        "读取 TuShare Pro 的 A 股未复权日线行情，"
                        "支持按股票、交易日或日期区间获取。"
                    ),
                    documentation_url="https://tushare.pro/document/2?doc_id=27",
                )
            }
        ),
    )


def _open_akshare(_credentials: ConnectorCredentials) -> object:
    return import_module("akshare")


def _open_tushare(credentials: ConnectorCredentials) -> object:
    package = import_module("tushare")
    pro_api = getattr(package, "pro_api", None)
    if not callable(pro_api):
        raise SourcePackageRegistryError("TuShare 包缺少 pro_api。")
    return pro_api(credentials.require("access_token"))


def _open_akshare_runtime_connector() -> AkshareHistConnector:
    """构建 A 股历史行情连接探针，不代理标准数据包 API。"""

    return AkshareHistConnector(transport=AkshareSdkTransport())


def _open_tushare_runtime_connector() -> TushareDailyConnector:
    """构建 A 股日行情连接探针，不代理标准数据包 API。"""

    return TushareDailyConnector(transport=HttpxTushareTransport())


__all__ = (
    "NativeSourceConnectorSpec",
    "NativeSourceConnectorSpecError",
    "NativeSourceConnectorSpecRegistry",
    "build_builtin_native_source_connector_spec_registry",
    "build_native_source_connector_spec_registry",
)
