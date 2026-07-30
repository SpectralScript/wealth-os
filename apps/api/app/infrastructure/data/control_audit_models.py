"""数据平台控制面追加式审计 ORM。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, Index, String, event
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.domain.data.configuration import freeze_non_secret_json
from app.infrastructure.data.database import DataPlatformBase


class ImmutableControlAuditEventError(ValueError):
    """控制面审计事实被尝试更新或删除。"""


class ControlAuditEventModel(DataPlatformBase):
    __tablename__ = "control_audit_events"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('automation_policy', 'data_run')",
            name="resource_type",
        ),
        CheckConstraint(
            "action IN ('automation_created', 'automation_updated', "
            "'automation_status_changed', 'automation_triggered', "
            "'run_created', 'run_retried', 'run_cancelled')",
            name="action",
        ),
        CheckConstraint("length(resource_id) BETWEEN 1 AND 256", name="resource_id_length"),
        CheckConstraint("length(actor) BETWEEN 1 AND 160", name="actor_length"),
        CheckConstraint("length(reason) BETWEEN 1 AND 500", name="reason_length"),
        Index(
            "ix_control_audit_resource_occurred",
            "resource_type",
            "resource_id",
            "occurred_at",
        ),
        Index("ix_control_audit_actor_occurred", "actor", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(256), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    actor: Mapped[str] = mapped_column(String(160), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    changes: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("changes")
    def _validate_changes(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="control_audit_event.changes")
        return value


@event.listens_for(ControlAuditEventModel, "before_update")
@event.listens_for(ControlAuditEventModel, "before_delete")
def _protect_control_audit_event(
    _mapper: object,
    _connection: object,
    _target: ControlAuditEventModel,
) -> None:
    raise ImmutableControlAuditEventError("ControlAuditEvent 是追加式事实，不可更新或删除。")
