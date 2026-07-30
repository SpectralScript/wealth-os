"""原始正文写入意图及其可恢复状态机。"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.data.canonical import ContentHash
from app.domain.data.materialization_facts import RawRetentionClass, _validate_object_uri

_KEY_PATTERN = re.compile(r"[A-Za-z0-9.][A-Za-z0-9._:/=-]*")


class RawObjectWriteStatus(StrEnum):
    STAGED = "staged"
    OBJECT_COMMITTED = "object_committed"
    RECLAIMING = "reclaiming"
    FINALIZED = "finalized"
    RECLAIMED = "reclaimed"


@dataclass(frozen=True, slots=True)
class RawObjectWriteIntent:
    """跨对象存储与数据库事务保存的可恢复写入事实。"""

    id: str
    idempotency_key: str
    run_id: str
    task_run_id: str
    run_partition_id: str
    extraction_event_id: str
    staging_key: str
    object_key: str
    object_uri: str
    sha256: ContentHash
    media_type: str
    content_encoding: str
    byte_size: int
    retention_class: RawRetentionClass
    status: RawObjectWriteStatus
    raw_object_id: str | None
    object_committed_at: datetime | None
    finalized_at: datetime | None
    reclaimed_at: datetime | None
    reclaim_after: datetime
    last_error_code: str | None
    created_at: datetime
    updated_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        for name in (
            "id",
            "run_id",
            "task_run_id",
            "run_partition_id",
            "extraction_event_id",
        ):
            _validate_uuid(getattr(self, name), field_name=f"raw_write_intent.{name}")
        if self.raw_object_id is not None:
            _validate_uuid(self.raw_object_id, field_name="raw_write_intent.raw_object_id")
        for name in ("idempotency_key", "staging_key", "object_key"):
            value = getattr(self, name)
            if (
                not isinstance(value, str)
                or not 1 <= len(value) <= 500
                or _KEY_PATTERN.fullmatch(value) is None
            ):
                raise ValueError(f"raw_write_intent.{name} 必须是稳定对象引用。")
        _validate_object_uri(self.object_uri, field_name="raw_write_intent.object_uri")
        if not isinstance(self.sha256, ContentHash):
            raise TypeError("raw_write_intent.sha256 必须是 ContentHash。")
        if not isinstance(self.media_type, str) or not self.media_type:
            raise ValueError("raw_write_intent.media_type 不能为空。")
        if not isinstance(self.content_encoding, str) or not self.content_encoding:
            raise ValueError("raw_write_intent.content_encoding 不能为空。")
        if (
            isinstance(self.byte_size, bool)
            or not isinstance(self.byte_size, int)
            or self.byte_size < 0
        ):
            raise ValueError("raw_write_intent.byte_size 必须是非负整数。")
        if not isinstance(self.retention_class, RawRetentionClass):
            raise TypeError("raw_write_intent.retention_class 类型无效。")
        if not isinstance(self.status, RawObjectWriteStatus):
            raise TypeError("raw_write_intent.status 类型无效。")
        for name in ("reclaim_after", "created_at", "updated_at"):
            _validate_aware(getattr(self, name), field_name=f"raw_write_intent.{name}")
        for name in ("object_committed_at", "finalized_at", "reclaimed_at"):
            value = getattr(self, name)
            if value is not None:
                _validate_aware(value, field_name=f"raw_write_intent.{name}")
        if self.reclaim_after <= self.created_at:
            raise ValueError("reclaim_after 必须晚于 created_at。")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at 不能早于 created_at。")
        if isinstance(self.lock_version, bool) or self.lock_version < 1:
            raise ValueError("lock_version 必须是正整数。")
        if self.last_error_code is not None and (
            not self.last_error_code or len(self.last_error_code) > 64
        ):
            raise ValueError("last_error_code 必须为空或稳定错误码。")
        if self.status is RawObjectWriteStatus.STAGED:
            if any(
                (self.raw_object_id, self.object_committed_at, self.finalized_at, self.reclaimed_at)
            ):
                raise ValueError("staged 写入意图不能包含提交或终态证据。")
        elif self.status is RawObjectWriteStatus.OBJECT_COMMITTED:
            if self.object_committed_at is None or any(
                (self.raw_object_id, self.finalized_at, self.reclaimed_at)
            ):
                raise ValueError("object_committed 写入意图必须且只能包含对象提交时间。")
        elif self.status is RawObjectWriteStatus.FINALIZED:
            if (
                self.object_committed_at is None
                or self.raw_object_id is None
                or self.finalized_at is None
                or self.reclaimed_at is not None
            ):
                raise ValueError("finalized 写入意图缺少数据库完成证据。")
        elif self.status is RawObjectWriteStatus.RECLAIMING:
            if (
                self.raw_object_id is not None
                or self.finalized_at is not None
                or self.reclaimed_at is not None
            ):
                raise ValueError("reclaiming 写入意图不能包含完成或回收证据。")
        elif (
            self.reclaimed_at is None
            or self.raw_object_id is not None
            or self.finalized_at is not None
        ):
            raise ValueError("reclaimed 写入意图必须包含回收时间且不能引用 RawObject。")

    @property
    def content_identity(self) -> tuple[str, str, str, str]:
        return (
            str(self.sha256),
            self.media_type,
            self.content_encoding,
            self.retention_class.value,
        )

    def mark_object_committed(self, *, occurred_at: datetime) -> RawObjectWriteIntent:
        if self.status is not RawObjectWriteStatus.STAGED:
            raise ValueError("只有 staged 写入意图可以标记对象已提交。")
        return replace(
            self,
            status=RawObjectWriteStatus.OBJECT_COMMITTED,
            object_committed_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def finalize(
        self,
        *,
        raw_object_id: str,
        occurred_at: datetime,
    ) -> RawObjectWriteIntent:
        if self.status is not RawObjectWriteStatus.OBJECT_COMMITTED:
            raise ValueError("只有 object_committed 写入意图可以完成。")
        return replace(
            self,
            status=RawObjectWriteStatus.FINALIZED,
            raw_object_id=raw_object_id,
            finalized_at=occurred_at,
            last_error_code=None,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def start_reclaim(
        self,
        *,
        occurred_at: datetime,
        error_code: str,
    ) -> RawObjectWriteIntent:
        if self.status not in {
            RawObjectWriteStatus.STAGED,
            RawObjectWriteStatus.OBJECT_COMMITTED,
        }:
            raise ValueError("只有未完成写入意图可以回收。")
        return replace(
            self,
            status=RawObjectWriteStatus.RECLAIMING,
            last_error_code=error_code,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def finish_reclaim(self, *, occurred_at: datetime) -> RawObjectWriteIntent:
        if self.status is not RawObjectWriteStatus.RECLAIMING:
            raise ValueError("只有 reclaiming 写入意图可以完成回收。")
        return replace(
            self,
            status=RawObjectWriteStatus.RECLAIMED,
            reclaimed_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )


def _validate_uuid(value: str, *, field_name: str) -> None:
    try:
        parsed = UUID(value)
    except (TypeError, ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
