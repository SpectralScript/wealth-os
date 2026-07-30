"""生产业务消费者到统一查询内核的基础设施适配器。"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import cast
from uuid import uuid4

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.application.data import (
    DataPlatformUnitOfWork,
    QueryConsumptionRecorder,
    RepositorySnapshotResolver,
    SnapshotQueryMode,
    SnapshotQueryRequest,
    SnapshotSelector,
    UnifiedDataQueryService,
)
from app.application.data_consumers import (
    ConsumerDataError,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    FrozenConsumerDataset,
)
from app.core.config import Settings
from app.domain.data import AssetKey
from app.infrastructure.data.duckdb_query_port import (
    DuckDBPointInTimeQueryPort,
    DuckDBSnapshotQueryPort,
    LocalCanonicalObjectLocator,
)
from app.infrastructure.data.query_receipt_signer import Ed25519QueryReceiptSigner
from app.infrastructure.data.unit_of_work import (
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)


class SqlAlchemyConsumerDataQueryPort(ConsumerDataQueryPort):
    """只接受固定 Snapshot/Release，并为每次业务读取持久化回执。"""

    def __init__(
        self,
        *,
        resolver: RepositorySnapshotResolver,
        query_service: UnifiedDataQueryService,
    ) -> None:
        self._resolver = resolver
        self._query_service = query_service

    def query(self, request: ConsumerDataRequest) -> FrozenConsumerDataset:
        mode = SnapshotQueryMode.POINT_IN_TIME
        semantics = dict(request.semantics)
        declared_mode = semantics.get("query_mode")
        if declared_mode is not None:
            try:
                mode = SnapshotQueryMode(str(declared_mode))
            except ValueError:
                raise ConsumerDataError("query_mode 必须是 snapshot 或 point_in_time。") from None
        semantics["query_mode"] = mode.value
        effective_request = replace(request, semantics=semantics)
        selector = SnapshotSelector(
            asset_key=AssetKey(request.asset_key.value),
            release_id=request.release_id,
        )
        resolved = self._resolver.resolve(
            selector,
            decision_time=request.decision_time,
        )
        if resolved.snapshot.id != request.snapshot_id:
            raise ConsumerDataError("固定 Release 未指向消费者声明的 Snapshot。")
        result = self._query_service.query(
            SnapshotQueryRequest(
                receipt_id=str(uuid4()),
                selector=selector,
                mode=mode,
                consumer_type="business_consumer",
                consumer_id=f"{request.purpose.value}:{request.input_name}",
                purpose=request.purpose,
                scope=request.scope,
                decision_time=request.decision_time,
                semantics=semantics,
                selected_fields=request.selected_fields,
                limit=100_000,
            )
        )
        receipt = result.signed_receipt.receipt
        source_ids = tuple(
            sorted(
                {
                    source_id
                    for item in resolved.snapshot.source_provenance
                    if isinstance(item, Mapping)
                    and isinstance((source_id := item.get("source_id")), str)
                }
            )
        )
        return FrozenConsumerDataset(
            request=effective_request,
            snapshot=resolved.snapshot,
            release=resolved.release,
            receipt=receipt,
            table=result.table,
            source_ids=source_ids,
        )


def build_consumer_query_port(
    db: Session,
    *,
    settings: Settings,
) -> SqlAlchemyConsumerDataQueryPort:
    """由当前应用数据库绑定构造生产消费者端口。"""

    bind_or_connection = db.get_bind()
    bind = (
        bind_or_connection
        if isinstance(bind_or_connection, Engine)
        else bind_or_connection.engine
    )
    session_factory = create_data_platform_session_factory(
        bind,
        test_mode=bind.dialect.name == "sqlite",
    )
    def unit_of_work_factory() -> DataPlatformUnitOfWork:
        return cast(
            DataPlatformUnitOfWork,
            SqlAlchemyDataPlatformUnitOfWork(session_factory),
        )
    resolver = RepositorySnapshotResolver(uow_factory=unit_of_work_factory)
    object_root = Path(settings.artifact_local_root).resolve() / "data-platform" / "objects"
    locator = LocalCanonicalObjectLocator(object_root)
    signing_seed = hashlib.sha256(
        (
            "wealth-quant:data-platform:query-receipt:"
            f"{settings.jwt_secret_key}"
        ).encode()
    ).digest()
    signer = Ed25519QueryReceiptSigner(
        key_id="runtime/data-platform/query-receipt/v1",
        private_key_bytes=signing_seed,
    )
    query_service = UnifiedDataQueryService(
        resolver=resolver,
        snapshot_query_port=DuckDBSnapshotQueryPort(locator=locator),
        point_in_time_query_port=DuckDBPointInTimeQueryPort(locator=locator),
        consumption_recorder=QueryConsumptionRecorder(
            uow_factory=unit_of_work_factory,
            signer=signer,
        ),
    )
    return SqlAlchemyConsumerDataQueryPort(
        resolver=resolver,
        query_service=query_service,
    )
