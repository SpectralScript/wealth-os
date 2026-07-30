"""生产 Connector、transform 与 AssetCheck registry 的唯一组合根。"""

from __future__ import annotations

import re

from app.application.data import (
    AssetCheckEvaluatorRegistry,
    ConnectorFactory,
    ConnectorRegistry,
    ConnectorRequest,
    RawEnvelope,
    SourceConnectorProtocol,
    TransformRegistry,
)
from app.application.data.asset_definitions import (
    build_cn_a_daily_bars_check_registry,
    build_cn_a_daily_bars_transform_registry,
    build_cn_a_instruments_check_registry,
    build_cn_a_instruments_transform_registry,
    build_cn_a_trade_calendar_check_registry,
    build_cn_a_trade_calendar_transform_registry,
    build_extended_check_registry,
    build_extended_transform_registry,
)
from app.domain.data import ConnectorCode, ConnectorImplementationRef
from app.infrastructure.data.connectors import (
    CN_A_MARKET_CALENDAR_STREAM_SPEC,
    G6_EXTENDED_STREAM_SPECS,
    AkshareHistConnector,
    AkshareSdkTransport,
    ControlledJsonDeliveryConnector,
    ControlledJsonStreamSpec,
    HttpxTushareTransport,
    InstrumentRegistryConnector,
    TushareDailyConnector,
)
from app.infrastructure.data.connectors.akshare import AKSHARE_IMPLEMENTATION_REF
from app.infrastructure.data.connectors.instrument_registry import (
    INSTRUMENT_REGISTRY_IMPLEMENTATION_REF,
)
from app.infrastructure.data.connectors.tushare import TUSHARE_IMPLEMENTATION_REF
from app.infrastructure.data.s3_object_stores import S3ImmutableObjectBackend

_DELIVERY_REF = re.compile(r"data-delivery:sha256:([0-9a-f]{64})")


class S3ControlledDeliveryReader:
    """只接受内容 hash 形式的 opaque delivery ref。"""

    def __init__(self, backend: S3ImmutableObjectBackend) -> None:
        self._backend = backend

    def read(self, delivery_ref: str, *, max_bytes: int) -> bytes:
        matched = _DELIVERY_REF.fullmatch(delivery_ref)
        if matched is None:
            raise ValueError("delivery_ref 必须是 data-delivery:sha256:<hash>。")
        digest = matched.group(1)
        return self._backend.read(
            f"deliveries/sha256/{digest[:2]}/{digest[2:4]}/{digest}.json",
            max_bytes=max_bytes,
        )


def build_production_connector_registry(
    backend: S3ImmutableObjectBackend,
) -> ConnectorRegistry:
    delivery_reader = S3ControlledDeliveryReader(backend)
    registry = ConnectorRegistry()
    registry.register(
        TUSHARE_IMPLEMENTATION_REF,
        lambda: TushareDailyConnector(transport=HttpxTushareTransport()),
    )
    registry.register(
        AKSHARE_IMPLEMENTATION_REF,
        lambda: AkshareHistConnector(transport=AkshareSdkTransport()),
    )
    registry.register(
        INSTRUMENT_REGISTRY_IMPLEMENTATION_REF,
        lambda: InstrumentRegistryConnector(reader=delivery_reader),
    )
    grouped: dict[ConnectorImplementationRef, list[ControlledJsonStreamSpec]] = {}
    for spec in (CN_A_MARKET_CALENDAR_STREAM_SPEC, *G6_EXTENDED_STREAM_SPECS):
        grouped.setdefault(spec.implementation_ref, []).append(spec)
    for implementation_ref, specs in grouped.items():
        registry.register(
            implementation_ref,
            _controlled_factory(tuple(specs), delivery_reader),
        )
    registry.seal()
    return registry


def _controlled_factory(
    specs: tuple[ControlledJsonStreamSpec, ...],
    reader: S3ControlledDeliveryReader,
) -> ConnectorFactory:
    def factory() -> SourceConnectorProtocol:
        if len(specs) == 1:
            return ControlledJsonDeliveryConnector(spec=specs[0], reader=reader)
        return _ControlledJsonMultiStreamConnector(specs=specs, reader=reader)

    return factory


class _ControlledJsonMultiStreamConnector:
    """同一 ConnectorDefinition 下按冻结 Stream revision 分派受控交付。"""

    def __init__(
        self,
        *,
        specs: tuple[ControlledJsonStreamSpec, ...],
        reader: S3ControlledDeliveryReader,
    ) -> None:
        if not specs:
            raise ValueError("多 Stream Connector 至少需要一个 spec。")
        first = specs[0]
        identity = (
            first.connector_code,
            first.connector_revision,
            first.connector_version,
        )
        if any(
            (
                item.connector_code,
                item.connector_revision,
                item.connector_version,
            )
            != identity
            for item in specs
        ):
            raise ValueError("多 Stream Connector 的身份必须完全一致。")
        self._connector_code = first.connector_code
        self._connector_revision = first.connector_revision
        self._connector_version = first.connector_version
        self._delegates = {
            (item.stream_key, item.stream_revision): ControlledJsonDeliveryConnector(
                spec=item,
                reader=reader,
            )
            for item in specs
        }

    @property
    def connector_code(self) -> ConnectorCode:
        return self._connector_code

    @property
    def connector_revision(self) -> int:
        return self._connector_revision

    @property
    def connector_version(self) -> str:
        return self._connector_version

    def fetch(self, request: ConnectorRequest) -> RawEnvelope:
        delegate = self._delegates.get(
            (request.stream_key, request.stream_revision)
        )
        if delegate is None:
            raise ValueError("ConnectorDefinition 不支持请求的 Stream revision。")
        return delegate.fetch(request)


def build_production_transform_registry() -> TransformRegistry:
    registry = TransformRegistry()
    for source in (
        build_cn_a_daily_bars_transform_registry(),
        build_cn_a_instruments_transform_registry(),
        build_cn_a_trade_calendar_transform_registry(),
        build_extended_transform_registry(),
    ):
        for registration in source.registrations:
            registry.register(registration)
    registry.seal()
    return registry


def build_production_check_registry() -> AssetCheckEvaluatorRegistry:
    registry = AssetCheckEvaluatorRegistry()
    registered = set()
    for source in (
        build_cn_a_daily_bars_check_registry(),
        build_cn_a_instruments_check_registry(),
        build_cn_a_trade_calendar_check_registry(),
        build_extended_check_registry(),
    ):
        for registration in source.registrations:
            if registration.ref in registered:
                continue
            registry.register(registration)
            registered.add(registration.ref)
    registry.seal()
    return registry


__all__ = (
    "S3ControlledDeliveryReader",
    "build_production_check_registry",
    "build_production_connector_registry",
    "build_production_transform_registry",
)
