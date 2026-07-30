"""数据平台 transactional outbox 领域契约。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json

_EVENT_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
_ACTOR_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_ERROR_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class OutboxAggregateType(StrEnum):
    DATA_RUN = "data_run"


class OutboxEventType(StrEnum):
    DATA_RUN_QUEUED = "data_run.queued"


class OutboxEventStatus(StrEnum):
    PENDING = "pending"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    DEAD_LETTER = "dead_letter"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_time(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


@dataclass(frozen=True, slots=True)
class DataOutboxEvent:
    """不可变业务事件加可比较交换的投递状态。"""

    id: str
    aggregate_type: OutboxAggregateType
    aggregate_id: str
    event_type: OutboxEventType
    event_version: int
    payload: Mapping[str, object] = field(repr=False)
    payload_hash: ContentHash | None
    status: OutboxEventStatus
    available_at: datetime
    claimed_by: str | None
    claim_expires_at: datetime | None
    published_at: datetime | None
    attempt_count: int
    last_error_code: str | None
    created_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="outbox_event.id")
        if not isinstance(self.aggregate_type, OutboxAggregateType):
            raise TypeError("aggregate_type 必须是 OutboxAggregateType。")
        _validate_uuid(self.aggregate_id, field_name="outbox_event.aggregate_id")
        if not isinstance(self.event_type, OutboxEventType):
            raise TypeError("event_type 必须是 OutboxEventType。")
        if _EVENT_NAME_PATTERN.fullmatch(self.event_type.value) is None:
            raise ValueError("event_type 必须使用分段小写命名。")
        if (
            isinstance(self.event_version, bool)
            or not isinstance(self.event_version, int)
            or self.event_version < 1
        ):
            raise ValueError("event_version 必须是正整数。")
        payload = freeze_non_secret_json(self.payload, field="outbox_event.payload")
        expected_hash = stable_hash(payload)
        if self.payload_hash is not None and self.payload_hash != expected_hash:
            raise ValueError("payload_hash 与 canonical outbox payload 不一致。")
        if not isinstance(self.status, OutboxEventStatus):
            raise TypeError("status 必须是 OutboxEventStatus。")
        for field_name in (
            "available_at",
            "claim_expires_at",
            "published_at",
            "created_at",
        ):
            _validate_time(getattr(self, field_name), field_name=field_name)
        if self.available_at is None or self.created_at is None:
            raise ValueError("available_at 和 created_at 必须带明确时区。")
        if self.claimed_by is not None and (
            not isinstance(self.claimed_by, str)
            or not 1 <= len(self.claimed_by) <= 160
            or _ACTOR_PATTERN.fullmatch(self.claimed_by) is None
        ):
            raise ValueError("claimed_by 必须是稳定主体引用。")
        claimed = self.claimed_by is not None or self.claim_expires_at is not None
        if claimed != (self.claimed_by is not None and self.claim_expires_at is not None):
            raise ValueError("claimed_by 与 claim_expires_at 必须同时为空或存在。")
        if self.status is OutboxEventStatus.PUBLISHING:
            if not claimed or self.published_at is not None:
                raise ValueError("publishing outbox 必须持有未发布 claim。")
        elif claimed:
            raise ValueError("只有 publishing outbox 可以持有 claim。")
        if self.status is OutboxEventStatus.PUBLISHED:
            if self.published_at is None:
                raise ValueError("published outbox 必须保存 published_at。")
        elif self.published_at is not None:
            raise ValueError("非 published outbox 不能保存 published_at。")
        if (
            isinstance(self.attempt_count, bool)
            or not isinstance(self.attempt_count, int)
            or self.attempt_count < 0
        ):
            raise ValueError("attempt_count 必须是非负整数。")
        if self.last_error_code is not None and (
            not isinstance(self.last_error_code, str)
            or len(self.last_error_code) > 96
            or _ERROR_CODE_PATTERN.fullmatch(self.last_error_code) is None
        ):
            raise ValueError("last_error_code 必须是长度不超过 96 的小写 snake_case。")
        if self.status is OutboxEventStatus.PUBLISHED and self.last_error_code is not None:
            raise ValueError("published outbox 不能保存 last_error_code。")
        if self.status is OutboxEventStatus.DEAD_LETTER and self.last_error_code is None:
            raise ValueError("dead_letter outbox 必须保存 last_error_code。")
        if (
            isinstance(self.lock_version, bool)
            or not isinstance(self.lock_version, int)
            or self.lock_version < 1
        ):
            raise ValueError("lock_version 必须是正整数。")
        object.__setattr__(self, "payload", payload)
        object.__setattr__(self, "payload_hash", expected_hash)

    def claim(
        self,
        *,
        claimed_by: str,
        claimed_at: datetime,
        claim_expires_at: datetime,
    ) -> DataOutboxEvent:
        if self.status is not OutboxEventStatus.PENDING:
            raise ValueError("只有 pending outbox 可以领取。")
        _validate_time(claimed_at, field_name="claimed_at")
        _validate_time(claim_expires_at, field_name="claim_expires_at")
        if claimed_at < self.available_at:
            raise ValueError("尚未到 available_at 的 outbox 不能领取。")
        if claim_expires_at <= claimed_at:
            raise ValueError("claim_expires_at 必须晚于 claimed_at。")
        return replace(
            self,
            status=OutboxEventStatus.PUBLISHING,
            claimed_by=claimed_by,
            claim_expires_at=claim_expires_at,
            attempt_count=self.attempt_count + 1,
            lock_version=self.lock_version + 1,
        )

    def mark_published(self, *, published_at: datetime) -> DataOutboxEvent:
        if self.status is not OutboxEventStatus.PUBLISHING:
            raise ValueError("只有 publishing outbox 可以标记发布。")
        return replace(
            self,
            status=OutboxEventStatus.PUBLISHED,
            claimed_by=None,
            claim_expires_at=None,
            published_at=published_at,
            last_error_code=None,
            lock_version=self.lock_version + 1,
        )

    def release_for_retry(
        self,
        *,
        available_at: datetime,
        error_code: str,
    ) -> DataOutboxEvent:
        if self.status is not OutboxEventStatus.PUBLISHING:
            raise ValueError("只有 publishing outbox 可以释放重试。")
        return replace(
            self,
            status=OutboxEventStatus.PENDING,
            available_at=available_at,
            claimed_by=None,
            claim_expires_at=None,
            last_error_code=error_code,
            lock_version=self.lock_version + 1,
        )

    def mark_dead_letter(self, *, error_code: str) -> DataOutboxEvent:
        if self.status is not OutboxEventStatus.PUBLISHING:
            raise ValueError("只有 publishing outbox 可以进入 dead_letter。")
        return replace(
            self,
            status=OutboxEventStatus.DEAD_LETTER,
            claimed_by=None,
            claim_expires_at=None,
            last_error_code=error_code,
            lock_version=self.lock_version + 1,
        )

    def to_log_value(self) -> Mapping[str, object]:
        return {
            "outbox_event_id": self.id,
            "aggregate_type": self.aggregate_type.value,
            "aggregate_id": self.aggregate_id,
            "event_type": self.event_type.value,
            "event_version": self.event_version,
            "payload_hash": str(self.payload_hash),
            "status": self.status.value,
            "attempt_count": self.attempt_count,
            "lock_version": self.lock_version,
        }
