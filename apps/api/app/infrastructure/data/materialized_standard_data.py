"""L1/L2 Canonical Parquet 元数据与不可变对象存储实现。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

import pyarrow as pa
import pyarrow.parquet as pq
import sqlalchemy as sa
from sqlalchemy import JSON, BigInteger, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.application.data.materialized_standard_data import (
    SourceReplicaPartition,
    StandardDataPartition,
    StandardDataSnapshot,
)
from app.application.data.standard_data_catalog import StandardDataItem
from app.domain.data import ContentHash
from app.infrastructure.data.database import DataPlatformBase
from app.infrastructure.data.s3_object_stores import ImmutableObjectBackend
from app.infrastructure.data.unit_of_work import DataPlatformSessionFactory


class SourceReplicaPartitionModel(DataPlatformBase):
    __tablename__ = "source_replica_partitions"
    __table_args__ = (
        Index(
            "ix_source_replica_partition_lookup",
            "connector_code",
            "api_name",
            "scope_identity",
            "partition_key",
            "request_hash",
            "fresh_until",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    asset_key: Mapped[str] = mapped_column(String(160), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    connector_code: Mapped[str] = mapped_column(String(96), nullable=False)
    api_name: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_identity: Mapped[str] = mapped_column(String(256), nullable=False)
    partition_key: Mapped[str] = mapped_column(String(96), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    primary_key: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    range_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    range_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    object_uri: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    object_hash: Mapped[str | None] = mapped_column(String(71), nullable=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)


class StandardDataPartitionModel(DataPlatformBase):
    __tablename__ = "standard_data_partitions"
    __table_args__ = (
        Index(
            "ix_standard_data_partition_lookup",
            "item_code",
            "scope_identity",
            "partition_key",
            "input_hash",
            "converter_ref",
            "fresh_until",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    item_code: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_identity: Mapped[str] = mapped_column(String(256), nullable=False)
    partition_key: Mapped[str] = mapped_column(String(96), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    converter_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    primary_key: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    range_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    range_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    materialized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    object_uri: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    object_hash: Mapped[str | None] = mapped_column(String(71), nullable=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_partition_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class StandardDataSnapshotModel(DataPlatformBase):
    __tablename__ = "standard_data_snapshots"
    __table_args__ = (Index("ix_standard_data_snapshot_item_created", "item_code", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    item_code: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    manifest_hash: Mapped[str] = mapped_column(String(71), nullable=False, unique=True)
    manifest_uri: Mapped[str] = mapped_column(String(2048), nullable=False)
    partition_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SqlAlchemyLayeredDataPartitionStore:
    def __init__(
        self,
        session_factory: DataPlatformSessionFactory,
        object_backend: ImmutableObjectBackend,
        *,
        max_object_bytes: int,
    ) -> None:
        self._sessions = session_factory
        self._objects = object_backend
        self._max_object_bytes = max_object_bytes

    def find_source_partition(
        self,
        *,
        connector_code: str,
        api_name: str,
        scope_identity: str,
        partition_key: str,
        request_hash: ContentHash,
        now: datetime,
    ) -> SourceReplicaPartition | None:
        with self._sessions() as session:
            model = session.scalar(
                sa.select(SourceReplicaPartitionModel)
                .where(
                    SourceReplicaPartitionModel.connector_code == connector_code,
                    SourceReplicaPartitionModel.api_name == api_name,
                    SourceReplicaPartitionModel.scope_identity == scope_identity,
                    SourceReplicaPartitionModel.partition_key == partition_key,
                    SourceReplicaPartitionModel.request_hash == str(request_hash),
                    SourceReplicaPartitionModel.fresh_until > now,
                )
                .order_by(SourceReplicaPartitionModel.fetched_at.desc())
                .limit(1)
            )
            return None if model is None else _source_partition(model)

    def write_source_partition(
        self,
        partition: SourceReplicaPartition,
        rows: Sequence[Mapping[str, object]],
    ) -> SourceReplicaPartition:
        partition_id = str(uuid4())
        object_uri, object_hash, byte_size = self._write_parquet(
            layer="l1",
            asset_key=partition.asset_key,
            table=(None if not rows else pa.Table.from_pylist(list(rows))),
        )
        value = replace(
            partition,
            partition_id=partition_id,
            object_uri=object_uri,
            object_hash=object_hash,
            byte_size=byte_size,
        )
        with self._sessions.begin() as session:
            session.add(_source_model(value))
        return value

    def read_source_partition(
        self,
        partition: SourceReplicaPartition,
    ) -> tuple[dict[str, object], ...]:
        return self._read_rows(
            partition.object_uri,
            partition.object_hash,
            partition.byte_size,
        )

    def find_standard_partition(
        self,
        *,
        item_code: str,
        scope_identity: str,
        partition_key: str,
        input_hash: ContentHash,
        converter_ref: str,
        now: datetime,
    ) -> StandardDataPartition | None:
        with self._sessions() as session:
            model = session.scalar(
                sa.select(StandardDataPartitionModel)
                .where(
                    StandardDataPartitionModel.item_code == item_code,
                    StandardDataPartitionModel.scope_identity == scope_identity,
                    StandardDataPartitionModel.partition_key == partition_key,
                    StandardDataPartitionModel.input_hash == str(input_hash),
                    StandardDataPartitionModel.converter_ref == converter_ref,
                    StandardDataPartitionModel.fresh_until > now,
                )
                .order_by(StandardDataPartitionModel.materialized_at.desc())
                .limit(1)
            )
            return None if model is None else _standard_partition(model)

    def find_latest_standard_partition(
        self,
        *,
        item_code: str,
        scope_identity: str,
        partition_key: str,
    ) -> StandardDataPartition | None:
        with self._sessions() as session:
            model = session.scalar(
                sa.select(StandardDataPartitionModel)
                .where(
                    StandardDataPartitionModel.item_code == item_code,
                    StandardDataPartitionModel.scope_identity == scope_identity,
                    StandardDataPartitionModel.partition_key == partition_key,
                )
                .order_by(StandardDataPartitionModel.materialized_at.desc())
                .limit(1)
            )
            return None if model is None else _standard_partition(model)

    def write_standard_partition(
        self,
        partition: StandardDataPartition,
        rows: Sequence[Mapping[str, object]],
        item: StandardDataItem,
    ) -> StandardDataPartition:
        partition_id = str(uuid4())
        table = None
        if rows:
            table = pa.Table.from_pylist(list(rows), schema=_standard_schema(item))
        object_uri, object_hash, byte_size = self._write_parquet(
            layer="l2",
            asset_key=item.code,
            table=table,
        )
        value = replace(
            partition,
            partition_id=partition_id,
            object_uri=object_uri,
            object_hash=object_hash,
            byte_size=byte_size,
        )
        with self._sessions.begin() as session:
            session.add(_standard_model(value))
        return value

    def read_standard_partition(
        self,
        partition: StandardDataPartition,
    ) -> tuple[dict[str, object], ...]:
        return self._read_rows(
            partition.object_uri,
            partition.object_hash,
            partition.byte_size,
        )

    def list_standard_partitions(
        self,
        *,
        item_code: str,
        now: datetime,
        status: Literal["all", "fresh", "stale"],
    ) -> tuple[StandardDataPartition, ...]:
        with self._sessions() as session:
            models = session.scalars(
                sa.select(StandardDataPartitionModel)
                .where(StandardDataPartitionModel.item_code == item_code)
                .order_by(StandardDataPartitionModel.materialized_at.desc())
            ).all()
        latest: dict[tuple[str, str], StandardDataPartition] = {}
        for model in models:
            value = _standard_partition(model)
            latest.setdefault((value.scope_identity, value.partition_key), value)
        values = tuple(latest.values())
        if status == "fresh":
            values = tuple(value for value in values if value.fresh_until > now)
        elif status == "stale":
            values = tuple(value for value in values if value.fresh_until <= now)
        return values

    def create_snapshot(
        self,
        *,
        item_code: str,
        scope: Mapping[str, object],
        partitions: Sequence[StandardDataPartition],
        created_at: datetime,
    ) -> StandardDataSnapshot:
        partition_ids = tuple(sorted(value.partition_id for value in partitions))
        manifest = {
            "schema_version": 1,
            "item_code": item_code,
            "scope": scope,
            "partitions": [
                {
                    "partition_id": value.partition_id,
                    "partition_key": value.partition_key,
                    "object_hash": None if value.object_hash is None else str(value.object_hash),
                    "row_count": value.row_count,
                    "input_hash": str(value.input_hash),
                }
                for value in sorted(partitions, key=lambda item: item.partition_id)
            ],
        }
        body = json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        digest = hashlib.sha256(body).hexdigest()
        content_hash = ContentHash(f"sha256:{digest}")
        snapshot_id = str(uuid5(NAMESPACE_URL, f"wealthos:standard-snapshot:{digest}"))
        with self._sessions() as session:
            existing = session.scalar(
                sa.select(StandardDataSnapshotModel).where(
                    StandardDataSnapshotModel.manifest_hash == str(content_hash)
                )
            )
            if existing is not None:
                return _snapshot(existing)
        object_key = f"snapshots/standard/sha256/{digest[:2]}/{digest}.json"
        staging = self._objects.stage(body, suffix=".snapshot", media_type="application/json")
        self._objects.promote(
            staging_key=staging,
            object_key=object_key,
            expected_hash=content_hash,
            expected_size=len(body),
            media_type="application/json",
        )
        value = StandardDataSnapshot(
            snapshot_id=snapshot_id,
            item_code=item_code,
            manifest_hash=content_hash,
            manifest_uri=self._objects.uri(object_key),
            partition_ids=partition_ids,
            created_at=created_at,
        )
        with self._sessions.begin() as session:
            session.add(
                StandardDataSnapshotModel(
                    id=value.snapshot_id,
                    item_code=item_code,
                    scope=scope,
                    manifest_hash=str(content_hash),
                    manifest_uri=value.manifest_uri,
                    partition_ids=list(partition_ids),
                    created_at=created_at,
                )
            )
        return value

    def _write_parquet(
        self,
        *,
        layer: str,
        asset_key: str,
        table: pa.Table | None,
    ) -> tuple[str | None, ContentHash | None, int]:
        if table is None:
            return None, None, 0
        sink = pa.BufferOutputStream()
        pq.write_table(table, sink, compression="zstd", use_dictionary=True)
        body = sink.getvalue().to_pybytes()
        if len(body) > self._max_object_bytes:
            raise OSError("Canonical Parquet 超过单对象写入上限。")
        digest = hashlib.sha256(body).hexdigest()
        content_hash = ContentHash(f"sha256:{digest}")
        object_key = f"canonical/{layer}/{asset_key}/sha256/{digest[:2]}/{digest}.parquet"
        staging = self._objects.stage(
            body,
            suffix=".parquet",
            media_type="application/vnd.apache.parquet",
        )
        self._objects.promote(
            staging_key=staging,
            object_key=object_key,
            expected_hash=content_hash,
            expected_size=len(body),
            media_type="application/vnd.apache.parquet",
        )
        return self._objects.uri(object_key), content_hash, len(body)

    def _read_rows(
        self,
        object_uri: str | None,
        object_hash: ContentHash | None,
        byte_size: int,
    ) -> tuple[dict[str, object], ...]:
        if object_uri is None:
            return ()
        if object_hash is None or byte_size < 1:
            raise OSError("Parquet 元数据不完整。")
        body = self._objects.read(
            self._objects.object_key(object_uri),
            max_bytes=min(self._max_object_bytes, byte_size),
            expected_hash=object_hash,
            expected_size=byte_size,
        )
        return tuple(dict(row) for row in pq.read_table(pa.BufferReader(body)).to_pylist())


def _standard_schema(item: StandardDataItem) -> pa.Schema:
    types = {
        "string": pa.string(),
        "date": pa.date32(),
        "datetime": pa.timestamp("us", tz="UTC"),
        "decimal": pa.float64(),
        "float": pa.float64(),
        "integer": pa.int64(),
        "boolean": pa.bool_(),
    }
    return pa.schema(
        [pa.field(field.name, types[field.type], nullable=field.nullable) for field in item.fields]
    )


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _source_partition(model: SourceReplicaPartitionModel) -> SourceReplicaPartition:
    return SourceReplicaPartition(
        partition_id=model.id,
        asset_key=model.asset_key,
        source_id=model.source_id,
        connector_code=model.connector_code,
        api_name=model.api_name,
        scope_identity=model.scope_identity,
        partition_key=model.partition_key,
        request_hash=ContentHash(model.request_hash),
        primary_key=tuple(model.primary_key),
        range_start=_aware(model.range_start),
        range_end=_aware(model.range_end),
        fetched_at=_aware(model.fetched_at),
        fresh_until=_aware(model.fresh_until),
        object_uri=model.object_uri,
        object_hash=None if model.object_hash is None else ContentHash(model.object_hash),
        byte_size=model.byte_size,
        row_count=model.row_count,
    )


def _source_model(value: SourceReplicaPartition) -> SourceReplicaPartitionModel:
    return SourceReplicaPartitionModel(
        id=value.partition_id,
        asset_key=value.asset_key,
        source_id=value.source_id,
        connector_code=value.connector_code,
        api_name=value.api_name,
        scope_identity=value.scope_identity,
        partition_key=value.partition_key,
        request_hash=str(value.request_hash),
        primary_key=list(value.primary_key),
        range_start=value.range_start,
        range_end=value.range_end,
        fetched_at=value.fetched_at,
        fresh_until=value.fresh_until,
        object_uri=value.object_uri,
        object_hash=None if value.object_hash is None else str(value.object_hash),
        byte_size=value.byte_size,
        row_count=value.row_count,
    )


def _standard_partition(model: StandardDataPartitionModel) -> StandardDataPartition:
    return StandardDataPartition(
        partition_id=model.id,
        item_code=model.item_code,
        scope_kind=model.scope_kind,
        scope_identity=model.scope_identity,
        partition_key=model.partition_key,
        input_hash=ContentHash(model.input_hash),
        converter_ref=model.converter_ref,
        primary_key=tuple(model.primary_key),
        range_start=_aware(model.range_start),
        range_end=_aware(model.range_end),
        materialized_at=_aware(model.materialized_at),
        fresh_until=_aware(model.fresh_until),
        object_uri=model.object_uri,
        object_hash=None if model.object_hash is None else ContentHash(model.object_hash),
        byte_size=model.byte_size,
        row_count=model.row_count,
        source_partition_ids=tuple(model.source_partition_ids),
    )


def _standard_model(value: StandardDataPartition) -> StandardDataPartitionModel:
    return StandardDataPartitionModel(
        id=value.partition_id,
        item_code=value.item_code,
        scope_kind=value.scope_kind,
        scope_identity=value.scope_identity,
        partition_key=value.partition_key,
        input_hash=str(value.input_hash),
        converter_ref=value.converter_ref,
        primary_key=list(value.primary_key),
        range_start=value.range_start,
        range_end=value.range_end,
        materialized_at=value.materialized_at,
        fresh_until=value.fresh_until,
        object_uri=value.object_uri,
        object_hash=None if value.object_hash is None else str(value.object_hash),
        byte_size=value.byte_size,
        row_count=value.row_count,
        source_partition_ids=list(value.source_partition_ids),
    )


def _snapshot(model: StandardDataSnapshotModel) -> StandardDataSnapshot:
    return StandardDataSnapshot(
        snapshot_id=model.id,
        item_code=model.item_code,
        manifest_hash=ContentHash(model.manifest_hash),
        manifest_uri=model.manifest_uri,
        partition_ids=tuple(model.partition_ids),
        created_at=_aware(model.created_at),
    )


__all__ = (
    "SourceReplicaPartitionModel",
    "SqlAlchemyLayeredDataPartitionStore",
    "StandardDataPartitionModel",
    "StandardDataSnapshotModel",
)
