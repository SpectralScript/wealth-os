"""数据平台控制面写操作的追加式审计事实。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.data.configuration import freeze_non_secret_json

_REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class ControlAuditResourceType(StrEnum):
    AUTOMATION_POLICY = "automation_policy"
    DATA_RUN = "data_run"


class ControlAuditAction(StrEnum):
    AUTOMATION_CREATED = "automation_created"
    AUTOMATION_UPDATED = "automation_updated"
    AUTOMATION_STATUS_CHANGED = "automation_status_changed"
    AUTOMATION_TRIGGERED = "automation_triggered"
    RUN_CREATED = "run_created"
    RUN_RETRIED = "run_retried"
    RUN_CANCELLED = "run_cancelled"


@dataclass(frozen=True, slots=True)
class ControlAuditEvent:
    """只保存主体、原因和字段级变化，不复制配置值或运行载荷。"""

    id: str
    resource_type: ControlAuditResourceType
    resource_id: str
    action: ControlAuditAction
    actor: str
    reason: str
    changes: Mapping[str, object]
    occurred_at: datetime

    def __post_init__(self) -> None:
        try:
            UUID(self.id)
        except (TypeError, ValueError, AttributeError):
            raise ValueError("control_audit_event.id 必须是规范 UUID。") from None
        if not isinstance(self.resource_type, ControlAuditResourceType):
            raise TypeError("resource_type 必须是 ControlAuditResourceType。")
        if (
            not isinstance(self.resource_id, str)
            or not 1 <= len(self.resource_id) <= 256
            or _REFERENCE_PATTERN.fullmatch(self.resource_id) is None
        ):
            raise ValueError("resource_id 必须是长度不超过 256 的稳定引用。")
        if not isinstance(self.action, ControlAuditAction):
            raise TypeError("action 必须是 ControlAuditAction。")
        for field_name, value, maximum in (
            ("actor", self.actor, 160),
            ("reason", self.reason, 500),
        ):
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > maximum
            ):
                raise ValueError(f"{field_name} 必须非空、无首尾空白且不超过 {maximum} 字符。")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("occurred_at 必须带明确时区。")
        object.__setattr__(
            self,
            "changes",
            freeze_non_secret_json(
                self.changes,
                field="control_audit_event.changes",
            ),
        )
