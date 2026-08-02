"""Source 控制面只追加审计事实的 SQLAlchemy 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    event,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.domain.data.configuration import freeze_non_secret_json
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase

_AUDITED_FIELD_NAMES = frozenset(
    {
        "compliance_policy",
        "config",
        "coverage_constraints",
        "enabled",
        "environment",
        "health_check_interval_seconds",
        "name",
        "permission_evidence",
        "quota_policy",
        "rate_limit_override",
        "source_key",
        "stream_definition",
        "timeout_override",
        "vault_binding",
    }
)


class ImmutableSourceConfigurationAuditError(ValueError):
    """Source 配置审计事实被尝试更新或删除。"""


class SourceConfigurationAuditEventModel(DataPlatformBase):
    __tablename__ = "source_configuration_audit_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id"],
            [f"{DATA_PLATFORM_SCHEMA}.data_sources.id"],
            name="fk_source_configuration_audits_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_configuration_audits_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "action IN ('source_created', 'source_updated', "
            "'source_stream_configured', 'source_stream_enabled', "
            "'source_stream_disabled')",
            name="action",
        ),
        CheckConstraint(
            "(action IN ('source_created', 'source_updated') "
            "AND source_stream_id IS NULL) "
            "OR (action IN ('source_stream_configured', 'source_stream_enabled', "
            "'source_stream_disabled') AND source_stream_id IS NOT NULL)",
            name="action_context",
        ),
        CheckConstraint(
            "length(actor) BETWEEN 1 AND 160",
            name="actor_length",
        ),
        Index(
            "ix_source_configuration_audits_source_occurred",
            "source_id",
            "occurred_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_stream_id: Mapped[str | None] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    changes: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    actor: Mapped[str] = mapped_column(String(160), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("changes")
    def _validate_changes(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="source_configuration_audit.changes")
        if set(value) != {"changed_fields", "vault_binding_changed"}:
            raise ValueError("Source 配置审计只能保存字段名和 vault 绑定变化标记。")
        changed_fields = value["changed_fields"]
        if (
            not isinstance(changed_fields, (list, tuple))
            or not changed_fields
            or any(not isinstance(item, str) for item in changed_fields)
            or len(changed_fields) != len(set(changed_fields))
            or not set(changed_fields) <= _AUDITED_FIELD_NAMES
        ):
            raise ValueError("Source 配置审计包含重复或未知字段名。")
        if not isinstance(value["vault_binding_changed"], bool):
            raise TypeError("Source 配置审计的 vault 绑定变化标记必须是 bool。")
        return value


def _reject_source_configuration_audit_mutation() -> None:
    raise ImmutableSourceConfigurationAuditError(
        "Source 配置审计是不可变追加事实，不能更新或删除。"
    )


@event.listens_for(SourceConfigurationAuditEventModel, "before_update")
def _protect_source_configuration_audit_update(
    _mapper: object,
    _connection: Connection,
    _target: SourceConfigurationAuditEventModel,
) -> None:
    _reject_source_configuration_audit_mutation()


@event.listens_for(SourceConfigurationAuditEventModel, "before_delete")
def _protect_source_configuration_audit_delete(
    _mapper: object,
    _connection: Connection,
    _target: SourceConfigurationAuditEventModel,
) -> None:
    _reject_source_configuration_audit_mutation()
