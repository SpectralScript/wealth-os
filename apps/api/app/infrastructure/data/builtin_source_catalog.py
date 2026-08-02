"""把代码内置的市场数据连接器幂等注册到来源目录。"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from threading import Lock

from app.application.data import DataPlatformUnitOfWorkFactory, SourceConnectorPresentation
from app.application.data.commands.bootstrap import install_source_definitions
from app.infrastructure.data.native_source_connector_specs import (
    build_builtin_native_source_connector_spec_registry,
)

_REGISTRATION_LOCK = Lock()


@lru_cache(maxsize=1)
def supported_source_connector_presentations() -> Mapping[
    str,
    SourceConnectorPresentation,
]:
    """返回当前进程实际安装的来源包版本和包原生 API 目录。"""

    return build_builtin_native_source_connector_spec_registry().presentations()


def ensure_supported_source_definitions(
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
) -> None:
    """确保 AKShare、TuShare 及其数据流定义可以被目录 API 查询和配置。"""

    registry = build_builtin_native_source_connector_spec_registry()
    connectors = registry.connector_definitions()
    streams = registry.stream_definitions()
    with _REGISTRATION_LOCK:
        install_source_definitions(
            unit_of_work_factory,
            connectors=connectors,
            streams=streams,
        )


__all__ = (
    "ensure_supported_source_definitions",
    "supported_source_connector_presentations",
)
