"""DatasetSnapshot、AssetRelease 与发布头的隔离 SQLAlchemy 模型。"""

from __future__ import annotations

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
    inspect,
    select,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, validates
from sqlalchemy.orm.state import InstanceState

from app.domain.data import (
    ContentHash,
    DefinitionCode,
    ReleaseChannel,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.materialization_facts import _validate_object_uri
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase


class ImmutableDatasetSnapshotError(ValueError):
    """试图改写或删除 DatasetSnapshot。"""


class ImmutableAssetReleaseError(ValueError):
    """试图改写或删除 AssetRelease。"""


class AssetReleaseHeadMutationError(ValueError):
    """试图绕过发布头的 generation/lock_version CAS。"""


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _freeze_json(value: object, *, field_name: str) -> None:
    freeze_non_secret_json({"value": value}, field=field_name)


class DatasetSnapshotModel(DataPlatformBase):
    __tablename__ = "dataset_snapshots"
    __table_args__ = (
        UniqueConstraint("id", "data_asset_id"),
        UniqueConstraint("asset_materialization_id"),
        UniqueConstraint("data_asset_id", "manifest_hash"),
        ForeignKeyConstraint(
            [
                "asset_materialization_id",
                "created_by_run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.run_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.quality_policy_version_id",
            ],
            name="fk_dataset_snapshots_materialization_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_dataset_snapshots_definition_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_dataset_snapshots_source_policy_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_dataset_snapshots_quality_policy_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint("data_contract_version >= 1", name="contract_version_positive"),
        CheckConstraint("materialization_version >= 1", name="definition_version_positive"),
        CheckConstraint(
            "(automation_policy_id IS NULL AND automation_policy_revision IS NULL) "
            "OR (automation_policy_id IS NOT NULL AND automation_policy_revision >= 1)",
            name="automation_context",
        ),
        CheckConstraint(
            "json_array_length(canonical_partition_ids) > 0",
            name="partitions_non_empty",
        ),
        CheckConstraint(
            "file_count = json_array_length(canonical_partition_ids)",
            name="file_count_matches_partitions",
        ),
        CheckConstraint(
            "row_count >= 0 AND byte_count > 0 AND file_count > 0",
            name="counts",
        ),
        CheckConstraint("effective_end > effective_start", name="effective_time_order"),
        CheckConstraint("known_end > known_start", name="known_time_order"),
        CheckConstraint("ingested_end > ingested_start", name="ingested_time_order"),
        CheckConstraint("created_at >= as_of", name="created_time_order"),
        CheckConstraint(
            "(degraded = false AND json_array_length(degradation_reasons) = 0 "
            ") OR (degraded = true AND json_array_length(degradation_reasons) > 0)",
            name="degraded_evidence",
        ),
        Index("ix_dataset_snapshots_asset_created", "data_asset_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_version: Mapped[int] = mapped_column(Integer, nullable=False)
    data_contract_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_code: Mapped[str] = mapped_column(String(128), nullable=False)
    materialization_version: Mapped[int] = mapped_column(Integer, nullable=False)
    materialization_definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    asset_materialization_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_by_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_selection_policy_id: Mapped[str] = mapped_column(String(36), nullable=False)
    quality_policy_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    automation_policy_id: Mapped[str | None] = mapped_column(String(36))
    automation_policy_revision: Mapped[int | None] = mapped_column(Integer)
    canonical_partition_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    coverage: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    effective_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    known_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    known_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    byte_count: Mapped[int] = mapped_column(Integer, nullable=False)
    file_count: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    input_snapshot_refs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    source_provenance: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    watermark_before: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    watermark_after: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    quality_summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    degraded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    degradation_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    fallback_details: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    creation_reason: Mapped[str] = mapped_column(String(96), nullable=False)
    manifest_uri: Mapped[str] = mapped_column(String(2000), nullable=False)
    manifest_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates(
        "data_contract_hash",
        "materialization_definition_hash",
        "schema_hash",
        "manifest_hash",
    )
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("materialization_code")
    def _validate_definition_code(self, _key: str, value: str) -> str:
        DefinitionCode(value)
        return value

    @validates("canonical_partition_ids", "input_snapshot_refs", "source_provenance")
    def _validate_json_list(self, key: str, value: list[object]) -> list[object]:
        _freeze_json(value, field_name=f"dataset_snapshot.{key}")
        return value

    @validates(
        "coverage",
        "watermark_before",
        "watermark_after",
        "quality_summary",
        "fallback_details",
    )
    def _validate_json_object(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"dataset_snapshot.{key}")
        return value

    @validates("degradation_reasons")
    def _validate_reasons(self, _key: str, value: list[str]) -> list[str]:
        _freeze_json(value, field_name="dataset_snapshot.degradation_reasons")
        return value

    @validates("manifest_uri")
    def _validate_manifest_uri(self, _key: str, value: str) -> str:
        _validate_object_uri(value, field_name="dataset_snapshot.manifest_uri")
        return value


class AssetReleaseModel(DataPlatformBase):
    __tablename__ = "asset_releases"
    __table_args__ = (
        UniqueConstraint("data_asset_id", "channel", "generation"),
        UniqueConstraint("id", "data_asset_id", "channel", "generation"),
        UniqueConstraint(
            "id",
            "data_asset_id",
            "channel",
            "generation",
            "snapshot_id",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.dataset_snapshots.id",
                f"{DATA_PLATFORM_SCHEMA}.dataset_snapshots.data_asset_id",
            ],
            name="fk_asset_releases_snapshot_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "previous_release_id",
                "data_asset_id",
                "channel",
                "previous_generation",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.channel",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.generation",
            ],
            name="fk_asset_releases_previous_generation",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "channel IN ('research', 'production')",
            name="channel",
        ),
        CheckConstraint("generation >= 1", name="generation_positive"),
        CheckConstraint(
            "(generation = 1 AND previous_release_id IS NULL "
            "AND previous_generation IS NULL) "
            "OR (generation > 1 AND previous_release_id IS NOT NULL "
            "AND previous_generation = generation - 1)",
            name="generation_chain",
        ),
        Index(
            "ix_asset_releases_asset_channel_published",
            "data_asset_id",
            "channel",
            "published_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_release_id: Mapped[str | None] = mapped_column(String(36))
    previous_generation: Mapped[int | None] = mapped_column(Integer)
    publication_reason: Mapped[str] = mapped_column(String(96), nullable=False)
    fitness_evidence: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    requested_by: Mapped[str] = mapped_column(String(160), nullable=False)
    approved_by: Mapped[str] = mapped_column(String(160), nullable=False)
    published_by: Mapped[str] = mapped_column(String(160), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    release_hash: Mapped[str] = mapped_column(String(71), nullable=False)

    @validates("channel")
    def _validate_channel(self, _key: str, value: str) -> str:
        ReleaseChannel(value)
        return value

    @validates("fitness_evidence")
    def _validate_evidence(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="asset_release.fitness_evidence")
        return value

    @validates("release_hash")
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


class AssetReleaseHeadModel(DataPlatformBase):
    __tablename__ = "asset_release_heads"
    __table_args__ = (
        ForeignKeyConstraint(
            [
                "asset_release_id",
                "data_asset_id",
                "channel",
                "generation",
                "snapshot_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.channel",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.generation",
                f"{DATA_PLATFORM_SCHEMA}.asset_releases.snapshot_id",
            ],
            name="fk_asset_release_heads_release",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "channel IN ('research', 'production')",
            name="channel",
        ),
        CheckConstraint("generation >= 1", name="generation_positive"),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
    )

    data_asset_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    channel: Mapped[str] = mapped_column(String(24), primary_key=True)
    asset_release_id: Mapped[str] = mapped_column(String(36), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(36), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("channel")
    def _validate_channel(self, _key: str, value: str) -> str:
        ReleaseChannel(value)
        return value


def _changed_columns(target: object) -> set[str]:
    state = cast(InstanceState[object], inspect(target))
    return {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }


def _reject_snapshot_mutation(
    _mapper: object,
    _connection: object,
    _target: DatasetSnapshotModel,
) -> None:
    raise ImmutableDatasetSnapshotError("DatasetSnapshot 是不可变事实，不能更新或删除。")


def _reject_release_mutation(
    _mapper: object,
    _connection: object,
    _target: AssetReleaseModel,
) -> None:
    raise ImmutableAssetReleaseError("AssetRelease 是追加事实，不能更新或删除。")


for _event_name in ("before_update", "before_delete"):
    event.listen(DatasetSnapshotModel, _event_name, _reject_snapshot_mutation)
    event.listen(AssetReleaseModel, _event_name, _reject_release_mutation)


@event.listens_for(AssetReleaseHeadModel, "before_insert")
def _validate_head_insert(
    _mapper: object,
    _connection: object,
    target: AssetReleaseHeadModel,
) -> None:
    if target.generation != 1 or target.lock_version != 1:
        raise AssetReleaseHeadMutationError(
            "AssetReleaseHead 必须从 generation=1、lock_version=1 初始化。"
        )


@event.listens_for(AssetReleaseHeadModel, "before_update")
def _protect_head_update(
    _mapper: object,
    connection: Connection,
    target: AssetReleaseHeadModel,
) -> None:
    changed = _changed_columns(target)
    if changed & {"data_asset_id", "channel"}:
        raise AssetReleaseHeadMutationError("AssetReleaseHead 的资产与通道身份不可修改。")
    old = connection.execute(
        select(
            AssetReleaseHeadModel.generation,
            AssetReleaseHeadModel.lock_version,
            AssetReleaseHeadModel.updated_at,
        ).where(
            AssetReleaseHeadModel.data_asset_id == target.data_asset_id,
            AssetReleaseHeadModel.channel == target.channel,
        )
    ).one()
    old_generation, old_lock_version, old_updated_at = old
    if (
        target.generation != old_generation + 1
        or target.lock_version != old_lock_version + 1
        or target.updated_at <= old_updated_at
    ):
        raise AssetReleaseHeadMutationError(
            "AssetReleaseHead 必须按 generation 和 lock_version 严格加一推进。"
        )
    allowed = {
        "asset_release_id",
        "snapshot_id",
        "generation",
        "updated_at",
        "lock_version",
    }
    if changed - allowed:
        raise AssetReleaseHeadMutationError("AssetReleaseHead 更新包含未授权字段。")


@event.listens_for(AssetReleaseHeadModel, "before_delete")
def _protect_head_delete(
    _mapper: object,
    _connection: object,
    _target: AssetReleaseHeadModel,
) -> None:
    raise AssetReleaseHeadMutationError("AssetReleaseHead 不可删除；只能推进到新 generation。")
