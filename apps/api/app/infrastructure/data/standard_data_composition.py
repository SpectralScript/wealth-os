"""标准数据的进程内组合根。

这里负责把应用服务、来源包、本地数据库和对象存储组合起来。FastAPI 与量化脚本
只能依赖这里生成的同一套服务，不能分别实现数据选择、转换和缓存规则。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Self, cast

import sqlalchemy as sa

from app.application.data.commands.bootstrap import install_source_definitions
from app.application.data.commands.sources import ConfigureSourceCommand, SourceManager
from app.application.data.connectors import ConnectorCredentials
from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialResolver,
)
from app.application.data.materialized_standard_data import MaterializedStandardDataService
from app.application.data.source_packages import SourcePackageRegistry
from app.application.data.standard_data import (
    StandardDataApplicationService,
    StandardDataPythonStrategyInterface,
)
from app.application.data.standard_data_runtime import LiveStandardDataService
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    CredentialRef,
    SourceConnector,
    SourceEnvironment,
    StreamDefinition,
)
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase
from app.infrastructure.data.local_immutable_object_backend import LocalImmutableObjectBackend
from app.infrastructure.data.materialized_standard_data import (
    SqlAlchemyLayeredDataPartitionStore,
)
from app.infrastructure.data.native_source_connector_specs import (
    build_builtin_native_source_connector_spec_registry,
)
from app.infrastructure.data.s3_object_stores import ImmutableObjectBackend
from app.infrastructure.data.unit_of_work import (
    DataPlatformSessionFactory,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

_DEFAULT_MAX_OBJECT_BYTES = 64 * 1024 * 1024
_STANDALONE_ACTOR = "system:standalone-data-runtime"


@dataclass(frozen=True, slots=True)
class StandardDataServiceBundle:
    """同一运行环境中的标准数据服务集合。"""

    application: StandardDataApplicationService
    materialized: MaterializedStandardDataService
    live: LiveStandardDataService


@dataclass(frozen=True, slots=True)
class StandaloneDataConfig:
    """量化脚本本地运行配置；默认不依赖 PostgreSQL、Redis 或 FastAPI。"""

    root: Path
    database_url: str
    credentials: Mapping[str, Mapping[str, str]] = field(default_factory=dict, repr=False)
    max_object_bytes: int = _DEFAULT_MAX_OBJECT_BYTES

    @classmethod
    def from_environment(
        cls,
        *,
        root: str | Path | None = None,
        database_url: str | None = None,
        tushare_token: str | None = None,
        credentials: Mapping[str, Mapping[str, str]] | None = None,
        max_object_bytes: int = _DEFAULT_MAX_OBJECT_BYTES,
    ) -> StandaloneDataConfig:
        configured_root = root or os.getenv("WEALTHOS_DATA_HOME")
        resolved_root = (
            Path(configured_root).expanduser().resolve()
            if configured_root is not None
            else (Path.home() / ".wealthos" / "data").resolve()
        )
        selected_database_url = database_url or os.getenv("WEALTHOS_DATA_DATABASE_URL")
        if selected_database_url is None:
            selected_database_url = f"sqlite+pysqlite:///{resolved_root / 'catalog.sqlite3'}"
        merged_credentials = {
            code: dict(values) for code, values in (credentials or {}).items()
        }
        selected_tushare_token = tushare_token or os.getenv("TUSHARE_TOKEN")
        if selected_tushare_token:
            merged_credentials["tushare"] = {"access_token": selected_tushare_token}
        return cls(
            root=resolved_root,
            database_url=selected_database_url,
            credentials=merged_credentials,
            max_object_bytes=max_object_bytes,
        )

    def __post_init__(self) -> None:
        if not self.database_url.startswith(("sqlite://", "sqlite+pysqlite://")):
            raise ValueError("独立数据运行时当前只接受 SQLite database_url。")
        if self.max_object_bytes < 1024:
            raise ValueError("max_object_bytes 不能小于 1024。")


class StandaloneSourceCredentialResolver:
    """从显式参数或进程环境解析本地来源凭证。"""

    def __init__(self, credentials: Mapping[str, Mapping[str, str]]) -> None:
        self._credentials = {
            code: ConnectorCredentials(values) for code, values in credentials.items()
        }

    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials:
        connector_code = credential_ref.value.rsplit("/", 1)[-1]
        credentials = self._credentials.get(connector_code)
        if credentials is None:
            env_name = f"{connector_code.upper()}_TOKEN"
            raise CredentialResolutionError(
                f"独立数据运行时未配置 {connector_code} 凭证；请传入 credentials，"
                f"或设置 {env_name}。"
            )
        return credentials


class StandaloneStandardDataRuntime:
    """可直接嵌入研究脚本的本地数据运行时。"""

    def __init__(
        self,
        *,
        engine: sa.Engine,
        bundle: StandardDataServiceBundle,
        config: StandaloneDataConfig,
    ) -> None:
        self._engine = engine
        self._bundle = bundle
        self.config = config
        self.standard_data = StandardDataPythonStrategyInterface(bundle.application)

    @property
    def service(self) -> StandardDataApplicationService:
        return self._bundle.application

    def close(self) -> None:
        self._engine.dispose()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def build_standard_data_services(
    *,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    sessions: DataPlatformSessionFactory,
    object_backend: ImmutableObjectBackend,
    credential_resolver: SourceCredentialResolver,
    package_registry: SourcePackageRegistry | None = None,
    max_object_bytes: int = _DEFAULT_MAX_OBJECT_BYTES,
) -> StandardDataServiceBundle:
    """构建 API 与进程内脚本共用的标准数据应用服务。"""

    materialized = build_materialized_standard_data_service(
        unit_of_work_factory=unit_of_work_factory,
        sessions=sessions,
        object_backend=object_backend,
        credential_resolver=credential_resolver,
        package_registry=package_registry,
        max_object_bytes=max_object_bytes,
    )
    live = build_live_standard_data_service(
        unit_of_work_factory=unit_of_work_factory,
        credential_resolver=credential_resolver,
        package_registry=package_registry,
    )
    return StandardDataServiceBundle(
        application=StandardDataApplicationService(materialized=materialized, live=live),
        materialized=materialized,
        live=live,
    )


def build_materialized_standard_data_service(
    *,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    sessions: DataPlatformSessionFactory,
    object_backend: ImmutableObjectBackend,
    credential_resolver: SourceCredentialResolver,
    package_registry: SourcePackageRegistry | None = None,
    max_object_bytes: int = _DEFAULT_MAX_OBJECT_BYTES,
) -> MaterializedStandardDataService:
    packages = package_registry
    if packages is None:
        packages = build_builtin_native_source_connector_spec_registry().package_registry()
    return MaterializedStandardDataService(
        unit_of_work_factory=unit_of_work_factory,
        store=SqlAlchemyLayeredDataPartitionStore(
            sessions,
            object_backend,
            max_object_bytes=max_object_bytes,
        ),
        package_registry=packages,
        credential_resolver=credential_resolver,
    )


def build_live_standard_data_service(
    *,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    credential_resolver: SourceCredentialResolver,
    package_registry: SourcePackageRegistry | None = None,
) -> LiveStandardDataService:
    packages = package_registry
    if packages is None:
        packages = build_builtin_native_source_connector_spec_registry().package_registry()
    return LiveStandardDataService(
        unit_of_work_factory=unit_of_work_factory,
        package_registry=packages,
        credential_resolver=credential_resolver,
    )


def open_standalone_standard_data(
    *,
    root: str | Path | None = None,
    database_url: str | None = None,
    tushare_token: str | None = None,
    credentials: Mapping[str, Mapping[str, str]] | None = None,
    max_object_bytes: int = _DEFAULT_MAX_OBJECT_BYTES,
    package_registry: SourcePackageRegistry | None = None,
) -> StandaloneStandardDataRuntime:
    """打开无需后端进程的本地标准数据运行时。"""

    config = StandaloneDataConfig.from_environment(
        root=root,
        database_url=database_url,
        tushare_token=tushare_token,
        credentials=credentials,
        max_object_bytes=max_object_bytes,
    )
    config.root.mkdir(parents=True, exist_ok=True)
    engine = sa.create_engine(
        config.database_url,
        connect_args={"check_same_thread": False},
    )
    mapped_engine = engine.execution_options(
        schema_translate_map={DATA_PLATFORM_SCHEMA: None}
    )
    DataPlatformBase.metadata.create_all(mapped_engine)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    unit_of_work_factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(sessions),
    )
    native_registry = build_builtin_native_source_connector_spec_registry()
    _ensure_source_catalog(
        unit_of_work_factory,
        connectors=native_registry.connector_definitions(),
        streams=native_registry.stream_definitions(),
    )
    bundle = build_standard_data_services(
        unit_of_work_factory=unit_of_work_factory,
        sessions=sessions,
        object_backend=LocalImmutableObjectBackend(
            config.root / "objects",
            public_uri_prefix="https://standalone.wealthos.invalid/data",
        ),
        credential_resolver=StandaloneSourceCredentialResolver(config.credentials),
        package_registry=package_registry,
        max_object_bytes=config.max_object_bytes,
    )
    return StandaloneStandardDataRuntime(engine=engine, bundle=bundle, config=config)


def _ensure_source_catalog(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    *,
    connectors: tuple[SourceConnector, ...],
    streams: tuple[StreamDefinition, ...],
) -> None:
    install_source_definitions(
        unit_of_work_factory,
        connectors=connectors,
        streams=streams,
    )
    manager = SourceManager(unit_of_work_factory)
    for connector in connectors:
        with unit_of_work_factory() as unit_of_work:
            configured = tuple(unit_of_work.sources.list_by_connector(connector.code))
        if configured:
            continue
        manager.configure(
            ConfigureSourceCommand(
                connector_code=connector.code,
                connector_revision=connector.revision,
                name=f"{connector.code.value} 本地数据源",
                environment=SourceEnvironment.DEVELOPMENT,
                credential_ref=CredentialRef(
                    f"vault://standalone/{connector.code.value}"
                ),
                config={},
                enabled=True,
                health_check_interval_seconds=3600,
                quota_policy={},
                compliance_policy={},
                actor=_STANDALONE_ACTOR,
            )
        )


__all__ = (
    "StandaloneDataConfig",
    "StandaloneSourceCredentialResolver",
    "StandaloneStandardDataRuntime",
    "StandardDataServiceBundle",
    "build_live_standard_data_service",
    "build_materialized_standard_data_service",
    "build_standard_data_services",
    "open_standalone_standard_data",
)
