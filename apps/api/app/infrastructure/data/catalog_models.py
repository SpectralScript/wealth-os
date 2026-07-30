"""CatalogRevision 的隔离 SQLAlchemy 模型与 ORM 不可变门禁。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    inspect,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.domain.data.configuration import freeze_non_secret_json
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase


class CatalogRevisionMutationError(ValueError):
    """试图改写 compiled artifact 或绕过目录修订生命周期。"""


class CatalogRevisionModel(DataPlatformBase):
    __tablename__ = "catalog_revisions"
    __table_args__ = (
        UniqueConstraint("revision"),
        UniqueConstraint("catalog_hash"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("schema_version >= 1", name="schema_version_positive"),
        CheckConstraint(
            "catalog_hash LIKE 'sha256:%' AND length(catalog_hash) = 71",
            name="catalog_hash_format",
        ),
        CheckConstraint(
            "status IN ('registered', 'active', 'superseded')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'registered' AND activated_by IS NULL AND activated_at IS NULL "
            "AND superseded_by IS NULL AND superseded_at IS NULL) "
            "OR (status = 'active' AND activated_by IS NOT NULL "
            "AND activated_at IS NOT NULL AND superseded_by IS NULL "
            "AND superseded_at IS NULL) "
            "OR (status = 'superseded' AND activated_by IS NOT NULL "
            "AND activated_at IS NOT NULL AND superseded_by IS NOT NULL "
            "AND superseded_at IS NOT NULL)",
            name="lifecycle_audit",
        ),
        CheckConstraint(
            "length(created_by) BETWEEN 1 AND 160 "
            "AND (activated_by IS NULL OR length(activated_by) BETWEEN 1 AND 160) "
            "AND (superseded_by IS NULL OR length(superseded_by) BETWEEN 1 AND 160)",
            name="actor_refs",
        ),
        CheckConstraint(
            "activated_at IS NULL OR activated_at >= created_at",
            name="activation_time_order",
        ),
        CheckConstraint(
            "superseded_at IS NULL OR superseded_at >= activated_at",
            name="superseded_time_order",
        ),
        Index(
            "uq_catalog_revisions_active",
            "status",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "uq_catalog_revisions_registered",
            "status",
            unique=True,
            postgresql_where=text("status = 'registered'"),
            sqlite_where=text("status = 'registered'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    catalog_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    artifact: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    assets: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="registered",
        server_default=text("'registered'"),
    )
    previous_revision_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.catalog_revisions.id",
            ondelete="RESTRICT",
        ),
    )
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    activated_by: Mapped[str | None] = mapped_column(String(160))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[str | None] = mapped_column(String(160))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @validates("artifact")
    def _validate_artifact(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="catalog_revision.artifact")
        return value

    @validates("assets")
    def _validate_assets(
        self,
        _key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        frozen = freeze_non_secret_json(
            {"assets": value},
            field="catalog_revision.assets",
        )
        if not isinstance(frozen["assets"], tuple) or not frozen["assets"]:
            raise ValueError("catalog_revision.assets 必须是非空数组。")
        return value


_CATALOG_IMMUTABLE_FIELDS = (
    "id",
    "revision",
    "catalog_hash",
    "schema_version",
    "artifact",
    "assets",
    "previous_revision_id",
    "created_by",
    "created_at",
)


@event.listens_for(CatalogRevisionModel, "before_update")
def _protect_catalog_revision_update(
    _mapper: object,
    _connection: Connection,
    target: CatalogRevisionModel,
) -> None:
    state = inspect(target)
    if any(
        state.attrs[field_name].history.has_changes() for field_name in _CATALOG_IMMUTABLE_FIELDS
    ):
        raise CatalogRevisionMutationError("CatalogRevision 的 compiled artifact 和身份不可修改。")
    status_history = state.attrs.status.history
    old_status = status_history.deleted[0] if status_history.deleted else target.status
    new_status = status_history.added[0] if status_history.added else target.status
    if (old_status, new_status) not in {
        ("registered", "active"),
        ("active", "superseded"),
    }:
        raise CatalogRevisionMutationError("CatalogRevision 状态转移不合法。")
    allowed_fields = (
        ("activated_by", "activated_at")
        if new_status == "active"
        else ("superseded_by", "superseded_at")
    )
    disallowed_fields = (
        ("superseded_by", "superseded_at")
        if new_status == "active"
        else ("activated_by", "activated_at")
    )
    allowed_changed = all(
        state.attrs[field_name].history.has_changes() for field_name in allowed_fields
    )
    disallowed_changed = any(
        state.attrs[field_name].history.has_changes() for field_name in disallowed_fields
    )
    if not allowed_changed or disallowed_changed:
        raise CatalogRevisionMutationError("CatalogRevision 生命周期时间与状态转移不一致。")


@event.listens_for(CatalogRevisionModel, "before_delete")
def _protect_catalog_revision_delete(
    _mapper: object,
    _connection: Connection,
    _target: CatalogRevisionModel,
) -> None:
    raise CatalogRevisionMutationError("CatalogRevision 是不可变部署历史，不能删除。")


def validate_catalog_artifact_shape(value: Mapping[str, object]) -> None:
    """供 migration/Repository 测试复用的最小 artifact 形状门禁。"""

    frozen = freeze_non_secret_json(value, field="catalog_revision.artifact")
    if set(frozen) != {"schema_version", "assets"}:
        raise ValueError("catalog artifact 只能包含 schema_version 和 assets。")
    if not isinstance(frozen["schema_version"], int) or isinstance(
        frozen["schema_version"],
        bool,
    ):
        raise TypeError("catalog artifact schema_version 必须是整数。")
    if not isinstance(frozen["assets"], tuple) or not frozen["assets"]:
        raise ValueError("catalog artifact assets 必须是非空数组。")
