"""LineageEvent 与 QueryReceipt 的隔离 SQLAlchemy 模型。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    select,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.domain.data import (
    ContentHash,
    LineageDatasetKind,
    LineageDatasetRef,
    LineageEventType,
    Purpose,
    ReleaseChannel,
    lineage_job_name,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.lineage import _validate_uri
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase
from app.infrastructure.data.materialization_fact_models import (
    CanonicalPartitionModel,
    RawObjectModel,
)
from app.infrastructure.data.models import SourceStreamModel
from app.infrastructure.data.orchestration_models import DataRunModel
from app.infrastructure.data.release_models import (
    AssetReleaseModel,
    DatasetSnapshotModel,
)

_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_STABLE_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_FIELD_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_DATASET_KEYS = frozenset(
    {
        "namespace",
        "name",
        "kind",
        "internal_id",
        "data_asset_id",
        "facets",
    }
)


class ImmutableLineageEventError(ValueError):
    """试图改写或删除 LineageEvent。"""


class ImmutableQueryReceiptError(ValueError):
    """试图改写或删除 QueryReceipt。"""


class LineageReferenceError(ValueError):
    """LineageEvent 未闭合到实际 Run 或 Dataset。"""


class QueryReceiptReferenceError(ValueError):
    """QueryReceipt 未闭合到实际 Snapshot/Release。"""


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _freeze_json(value: object, *, field_name: str) -> None:
    freeze_non_secret_json({"value": value}, field=field_name)


def _validate_dataset_values(
    value: list[dict[str, object]],
    *,
    field_name: str,
) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise TypeError(f"{field_name} 必须是 JSON array。")
    identities: set[tuple[str, str, str, str]] = set()
    for item in value:
        if not isinstance(item, dict) or set(item) != _DATASET_KEYS:
            raise ValueError(f"{field_name} 的 Dataset 字段不完整或包含未声明字段。")
        namespace = item["namespace"]
        name = item["name"]
        kind = item["kind"]
        internal_id = item["internal_id"]
        data_asset_id = item["data_asset_id"]
        facets = item["facets"]
        if (
            not isinstance(namespace, str)
            or not isinstance(name, str)
            or not isinstance(kind, str)
            or not isinstance(internal_id, str)
            or (data_asset_id is not None and not isinstance(data_asset_id, str))
            or not isinstance(facets, Mapping)
        ):
            raise TypeError(f"{field_name} 的 Dataset 字段类型无效。")
        dataset = LineageDatasetRef(
            namespace=namespace,
            name=name,
            kind=LineageDatasetKind(kind),
            internal_id=internal_id,
            data_asset_id=data_asset_id,
            facets=cast(Mapping[str, object], facets),
        )
        identity = (
            dataset.namespace,
            dataset.name,
            dataset.kind.value,
            dataset.internal_id,
        )
        if identity in identities:
            raise ValueError(f"{field_name} 不能包含重复 Dataset。")
        identities.add(identity)
    return value


class LineageEventModel(DataPlatformBase):
    __tablename__ = "lineage_events"
    __table_args__ = (
        UniqueConstraint("event_hash"),
        ForeignKeyConstraint(
            ["run_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_asset_id",
            ],
            name="fk_lineage_events_run_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_lineage_events_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_lineage_events_definition_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "event_type IN ('START', 'RUNNING', 'COMPLETE', 'ABORT', 'FAIL')",
            name="event_type",
        ),
        CheckConstraint(
            "json_array_length(inputs) + json_array_length(outputs) > 0",
            name="datasets_non_empty",
        ),
        CheckConstraint(
            "event_type <> 'COMPLETE' OR json_array_length(outputs) > 0",
            name="complete_outputs",
        ),
        CheckConstraint("created_at >= event_time", name="created_time_order"),
        Index("ix_lineage_events_run_time", "run_id", "event_time"),
        Index("ix_lineage_events_asset_time", "data_asset_id", "event_time"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    producer: Mapped[str] = mapped_column(String(1000), nullable=False)
    schema_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    job_namespace: Mapped[str] = mapped_column(String(255), nullable=False)
    job_name: Mapped[str] = mapped_column(String(512), nullable=False)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    inputs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    outputs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    job_facets: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    run_facets: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    event_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("event_type")
    def _validate_event_type(self, _key: str, value: str) -> str:
        LineageEventType(value)
        return value

    @validates("producer")
    def _validate_producer(self, _key: str, value: str) -> str:
        _validate_uri(
            value,
            field_name="lineage_event.producer",
            allowed_schemes=frozenset({"https", "urn"}),
        )
        return value

    @validates("schema_url")
    def _validate_schema_url(self, _key: str, value: str) -> str:
        _validate_uri(
            value,
            field_name="lineage_event.schema_url",
            allowed_schemes=frozenset({"https"}),
        )
        return value

    @validates("job_namespace")
    def _validate_job_namespace(self, _key: str, value: str) -> str:
        if (
            not 1 <= len(value) <= 255
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", value) is None
        ):
            raise ValueError("lineage_event.job_namespace 必须是稳定命名空间。")
        return value

    @validates("job_name")
    def _validate_job_name(self, _key: str, value: str) -> str:
        if not 1 <= len(value) <= 512:
            raise ValueError("lineage_event.job_name 长度必须为 1 到 512。")
        return value

    @validates("inputs", "outputs")
    def _validate_datasets(
        self,
        key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        return _validate_dataset_values(value, field_name=f"lineage_event.{key}")

    @validates("job_facets", "run_facets")
    def _validate_facets(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"lineage_event.{key}")
        return value

    @validates("event_hash")
    def _validate_event_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


class QueryReceiptModel(DataPlatformBase):
    __tablename__ = "data_query_receipts"
    __table_args__ = (
        UniqueConstraint("receipt_hash"),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_query_receipts_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.dataset_snapshots.id",
                f"{DATA_PLATFORM_SCHEMA}.dataset_snapshots.data_asset_id",
            ],
            name="fk_data_query_receipts_snapshot_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "release_id",
                "data_asset_id",
                "release_channel",
                "release_generation",
                "snapshot_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.channel",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.generation",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.snapshot_id",
            ],
            name="fk_data_query_receipts_release_context",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "purpose IN ('research', 'backtest', 'risk', 'performance', 'trading')",
            name="purpose",
        ),
        CheckConstraint(
            "release_channel IN ('research', 'production')",
            name="release_channel",
        ),
        CheckConstraint("data_contract_version >= 1", name="contract_version_positive"),
        CheckConstraint("release_generation >= 1", name="release_generation_positive"),
        CheckConstraint("scope_end > scope_start", name="scope_time_order"),
        CheckConstraint(
            "json_array_length(selected_fields) > 0",
            name="selected_fields_non_empty",
        ),
        CheckConstraint("result_row_count >= 0", name="result_row_count_non_negative"),
        CheckConstraint("created_at >= decision_time", name="created_time_order"),
        Index(
            "ix_data_query_receipts_consumer",
            "consumer_type",
            "consumer_id",
            "created_at",
        ),
        Index(
            "ix_data_query_receipts_snapshot_created",
            "snapshot_id",
            "created_at",
        ),
        Index(
            "ix_data_query_receipts_asset_created",
            "data_asset_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    consumer_type: Mapped[str] = mapped_column(String(64), nullable=False)
    consumer_id: Mapped[str] = mapped_column(String(256), nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(36), nullable=False)
    release_id: Mapped[str] = mapped_column(String(36), nullable=False)
    release_channel: Mapped[str] = mapped_column(String(24), nullable=False)
    release_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    release_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    scope_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scope_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    decision_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    semantics: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    selected_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    query_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    manifest_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    result_row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    result_truncated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    result_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    quality_findings: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    degraded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    fallback_details: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    receipt_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("consumer_type")
    def _validate_consumer_type(self, _key: str, value: str) -> str:
        if not 1 <= len(value) <= 64 or _CODE_PATTERN.fullmatch(value) is None:
            raise ValueError("query_receipt.consumer_type 必须是小写 snake_case。")
        return value

    @validates("consumer_id")
    def _validate_consumer_id(self, _key: str, value: str) -> str:
        if not 1 <= len(value) <= 256 or _STABLE_REF_PATTERN.fullmatch(value) is None:
            raise ValueError("query_receipt.consumer_id 必须是稳定引用。")
        return value

    @validates("purpose")
    def _validate_purpose(self, _key: str, value: str) -> str:
        Purpose(value)
        return value

    @validates("release_channel")
    def _validate_release_channel(self, _key: str, value: str) -> str:
        ReleaseChannel(value)
        return value

    @validates(
        "release_hash",
        "scope_hash",
        "query_hash",
        "manifest_hash",
        "result_hash",
        "receipt_hash",
    )
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("scope", "semantics", "fallback_details")
    def _validate_json_object(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        frozen = freeze_non_secret_json(value, field=f"query_receipt.{key}")
        if key == "semantics" and not frozen:
            raise ValueError("QueryReceipt 必须冻结非空 semantics。")
        return value

    @validates("selected_fields")
    def _validate_selected_fields(
        self,
        _key: str,
        value: list[str],
    ) -> list[str]:
        if (
            not value
            or len(value) != len(set(value))
            or any(
                not isinstance(item, str)
                or len(item) > 128
                or _FIELD_PATTERN.fullmatch(item) is None
                for item in value
            )
        ):
            raise ValueError("selected_fields 必须是非空、无重复的受控字段名。")
        return value

    @validates("quality_findings")
    def _validate_quality_findings(
        self,
        _key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        _freeze_json(value, field_name="query_receipt.quality_findings")
        return value


def _reject_lineage_mutation(
    _mapper: object,
    _connection: object,
    _target: object,
) -> None:
    raise ImmutableLineageEventError("LineageEvent 是不可变追加事实，不能更新或删除。")


def _reject_receipt_mutation(
    _mapper: object,
    _connection: object,
    _target: object,
) -> None:
    raise ImmutableQueryReceiptError("QueryReceipt 是不可变追加事实，不能更新或删除。")


for _event_name in ("before_update", "before_delete"):
    event.listen(LineageEventModel, _event_name, _reject_lineage_mutation)
    event.listen(QueryReceiptModel, _event_name, _reject_receipt_mutation)


@event.listens_for(LineageEventModel, "before_insert")
def _validate_lineage_references(
    _mapper: object,
    connection: Connection,
    target: LineageEventModel,
) -> None:
    run_context = connection.execute(
        select(
            DataRunModel.data_contract_id,
            DataRunModel.frozen_materializations,
        ).where(
            DataRunModel.id == target.run_id,
            DataRunModel.data_asset_id == target.data_asset_id,
        )
    ).one_or_none()
    definition_ids = (
        {
            value.get("id")
            for value in run_context.frozen_materializations
            if isinstance(value, dict)
        }
        if run_context is not None
        else set()
    )
    if (
        run_context is None
        or run_context.data_contract_id != target.data_contract_id
        or target.materialization_definition_id not in definition_ids
        or target.job_name
        != lineage_job_name(
            target.data_asset_id,
            target.materialization_definition_id,
        )
    ):
        raise LineageReferenceError("LineageEvent 必须引用 Run 冻结的资产、契约与物化定义。")

    for dataset in (*target.inputs, *target.outputs):
        kind = LineageDatasetKind(cast(str, dataset["kind"]))
        internal_id = cast(str, dataset["internal_id"])
        data_asset_id = cast(str | None, dataset["data_asset_id"])
        if kind is LineageDatasetKind.SOURCE_STREAM:
            exists = connection.execute(
                select(SourceStreamModel.id).where(SourceStreamModel.id == internal_id)
            ).scalar_one_or_none()
        elif kind is LineageDatasetKind.RAW_OBJECT:
            exists = connection.execute(
                select(RawObjectModel.id).where(RawObjectModel.id == internal_id)
            ).scalar_one_or_none()
        elif kind is LineageDatasetKind.CANONICAL_PARTITION:
            exists = connection.execute(
                select(CanonicalPartitionModel.id).where(
                    CanonicalPartitionModel.id == internal_id,
                    CanonicalPartitionModel.data_asset_id == data_asset_id,
                )
            ).scalar_one_or_none()
        else:
            exists = connection.execute(
                select(DatasetSnapshotModel.id).where(
                    DatasetSnapshotModel.id == internal_id,
                    DatasetSnapshotModel.data_asset_id == data_asset_id,
                )
            ).scalar_one_or_none()
        if exists is None:
            raise LineageReferenceError(
                f"Lineage Dataset {kind.value}/{internal_id} 不存在或资产上下文不一致。"
            )


@event.listens_for(QueryReceiptModel, "before_insert")
def _validate_query_receipt_references(
    _mapper: object,
    connection: Connection,
    target: QueryReceiptModel,
) -> None:
    snapshot = connection.execute(
        select(
            DatasetSnapshotModel.data_contract_id,
            DatasetSnapshotModel.data_contract_version,
            DatasetSnapshotModel.manifest_hash,
        ).where(
            DatasetSnapshotModel.id == target.snapshot_id,
            DatasetSnapshotModel.data_asset_id == target.data_asset_id,
        )
    ).one_or_none()
    release = connection.execute(
        select(AssetReleaseModel.release_hash).where(
            AssetReleaseModel.id == target.release_id,
            AssetReleaseModel.data_asset_id == target.data_asset_id,
            AssetReleaseModel.snapshot_id == target.snapshot_id,
            AssetReleaseModel.channel == target.release_channel,
            AssetReleaseModel.generation == target.release_generation,
        )
    ).scalar_one_or_none()
    if (
        snapshot is None
        or snapshot.data_contract_id != target.data_contract_id
        or snapshot.data_contract_version != target.data_contract_version
        or snapshot.manifest_hash != target.manifest_hash
        or release is None
        or release != target.release_hash
    ):
        raise QueryReceiptReferenceError(
            "QueryReceipt 必须冻结实际 Snapshot、manifest 与 AssetRelease generation。"
        )
    if target.degraded != bool(target.fallback_details):
        raise QueryReceiptReferenceError(
            "QueryReceipt degraded 与 fallback_details 必须同时存在或同时为空。"
        )
