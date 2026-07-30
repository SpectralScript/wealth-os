"""分区规划所需的 watermark 与 Source/Stream 配额领域事实。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.scope import PartitionKey, ReleaseChannel

_STABLE_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_REASON_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _aware_utc(value: datetime, *, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} 必须是 datetime。")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


def _positive_or_none(value: int | None, *, field_name: str) -> None:
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
        raise ValueError(f"{field_name} 必须为空或正整数。")


def _non_negative(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} 必须是非负整数。")


def _stable_ref(value: str, *, field_name: str, maximum: int = 256) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= maximum
        or _STABLE_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {maximum} 的稳定引用。")


class QuotaCircuitStatus(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class QuotaLedgerEventType(StrEnum):
    RESERVED = "reserved"
    CONSUMED = "consumed"
    RELEASED = "released"
    REJECTED = "rejected"
    RECONCILED = "reconciled"


@dataclass(frozen=True, slots=True)
class QuotaEstimate:
    """一次分区来源请求在规划时冻结的最坏情况预算。"""

    request_count: int
    row_count: int
    byte_count: int
    concurrency_units: int = 1

    def __post_init__(self) -> None:
        for field_name in (
            "request_count",
            "row_count",
            "byte_count",
            "concurrency_units",
        ):
            _non_negative(getattr(self, field_name), field_name=f"quota_estimate.{field_name}")
        if self.request_count < 1:
            raise ValueError("quota_estimate.request_count 必须至少为 1。")
        if self.concurrency_units < 1:
            raise ValueError("quota_estimate.concurrency_units 必须至少为 1。")

    def __add__(self, other: QuotaEstimate) -> QuotaEstimate:
        if not isinstance(other, QuotaEstimate):
            raise TypeError("QuotaEstimate 只能与同类型相加。")
        return QuotaEstimate(
            request_count=self.request_count + other.request_count,
            row_count=self.row_count + other.row_count,
            byte_count=self.byte_count + other.byte_count,
            concurrency_units=self.concurrency_units + other.concurrency_units,
        )

    def to_canonical_value(self) -> Mapping[str, int]:
        return MappingProxyType(
            {
                "request_count": self.request_count,
                "row_count": self.row_count,
                "byte_count": self.byte_count,
                "concurrency_units": self.concurrency_units,
            }
        )


@dataclass(frozen=True, slots=True)
class SourceQuotaPolicy:
    """从 Source 与 SourceStream 配置解析出的封闭硬限制。"""

    max_requests_per_minute: int | None
    max_requests_per_day: int | None
    max_rows_per_day: int | None
    max_bytes_per_day: int | None
    max_concurrent_requests: int | None
    policy_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "max_requests_per_minute",
            "max_requests_per_day",
            "max_rows_per_day",
            "max_bytes_per_day",
            "max_concurrent_requests",
        ):
            _positive_or_none(
                getattr(self, field_name),
                field_name=f"source_quota_policy.{field_name}",
            )
        if (
            self.max_requests_per_minute is not None
            and self.max_requests_per_day is not None
            and self.max_requests_per_day < self.max_requests_per_minute
        ):
            raise ValueError("每日请求上限不能小于每分钟请求上限。")
        expected_hash = stable_hash(self.policy_payload())
        if self.policy_hash is not None and self.policy_hash != expected_hash:
            raise ValueError("policy_hash 与 canonical SourceQuotaPolicy 不一致。")
        object.__setattr__(self, "policy_hash", expected_hash)

    @classmethod
    def from_mappings(
        cls,
        source_policy: Mapping[str, object],
        stream_override: Mapping[str, object],
    ) -> SourceQuotaPolicy:
        allowed = {
            "max_requests_per_minute",
            "max_requests_per_day",
            "max_rows_per_day",
            "max_bytes_per_day",
            "max_concurrent_requests",
        }
        unknown = (set(source_policy) | set(stream_override)) - allowed
        if unknown:
            raise ValueError("quota policy 包含未知字段：" + ", ".join(sorted(unknown)) + "。")
        values: dict[str, int | None] = {}
        for name in sorted(allowed):
            source_value = source_policy.get(name)
            override_value = stream_override.get(name)
            for label, value in (
                (f"source.quota_policy.{name}", source_value),
                (f"source_stream.rate_limit_override.{name}", override_value),
            ):
                if value is not None and (
                    isinstance(value, bool) or not isinstance(value, int) or value < 1
                ):
                    raise ValueError(f"{label} 必须为空或正整数。")
            source_limit = source_value if isinstance(source_value, int) else None
            override_limit = override_value if isinstance(override_value, int) else None
            if (
                source_limit is not None
                and override_limit is not None
                and override_limit > source_limit
            ):
                raise ValueError(f"SourceStream 不能放宽 Source 的硬限制：{name}。")
            values[name] = override_limit if override_limit is not None else source_limit
        return cls(
            max_requests_per_minute=values["max_requests_per_minute"],
            max_requests_per_day=values["max_requests_per_day"],
            max_rows_per_day=values["max_rows_per_day"],
            max_bytes_per_day=values["max_bytes_per_day"],
            max_concurrent_requests=values["max_concurrent_requests"],
        )

    def policy_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "max_requests_per_minute": self.max_requests_per_minute,
                "max_requests_per_day": self.max_requests_per_day,
                "max_rows_per_day": self.max_rows_per_day,
                "max_bytes_per_day": self.max_bytes_per_day,
                "max_concurrent_requests": self.max_concurrent_requests,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **self.policy_payload(),
                "policy_hash": self.policy_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class QuotaAvailability:
    allowed: bool
    reason_code: str | None
    retry_at: datetime | None

    def __post_init__(self) -> None:
        if self.allowed:
            if self.reason_code is not None or self.retry_at is not None:
                raise ValueError("允许配额时不能声明拒绝原因或重试时间。")
            return
        if self.reason_code is None or _REASON_CODE_PATTERN.fullmatch(self.reason_code) is None:
            raise ValueError("拒绝配额时必须声明小写 snake_case reason_code。")
        if self.retry_at is not None:
            object.__setattr__(
                self,
                "retry_at",
                _aware_utc(self.retry_at, field_name="quota_availability.retry_at"),
            )


@dataclass(frozen=True, slots=True)
class SourceQuotaAccount:
    """Source/Stream 当前配额窗口投影；历史变化由账本事件保留。"""

    id: str
    source_id: str
    source_stream_id: str
    policy_hash: ContentHash
    max_requests_per_minute: int | None
    max_requests_per_day: int | None
    max_rows_per_day: int | None
    max_bytes_per_day: int | None
    max_concurrent_requests: int | None
    minute_window_start: datetime
    minute_window_end: datetime
    minute_requests_used: int
    minute_requests_reserved: int
    day_window_start: datetime
    day_window_end: datetime
    day_requests_used: int
    day_requests_reserved: int
    day_rows_used: int
    day_rows_reserved: int
    day_bytes_used: int
    day_bytes_reserved: int
    concurrent_requests: int
    provider_remaining_requests: int | None
    provider_reset_at: datetime | None
    backoff_until: datetime | None
    circuit_status: QuotaCircuitStatus
    updated_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        for field_name in ("id", "source_id", "source_stream_id"):
            _validate_uuid(getattr(self, field_name), field_name=f"quota_account.{field_name}")
        if not isinstance(self.policy_hash, ContentHash):
            raise TypeError("quota_account.policy_hash 必须是 ContentHash。")
        for field_name in (
            "max_requests_per_minute",
            "max_requests_per_day",
            "max_rows_per_day",
            "max_bytes_per_day",
            "max_concurrent_requests",
            "provider_remaining_requests",
        ):
            value = getattr(self, field_name)
            if field_name == "provider_remaining_requests":
                if value is not None:
                    _non_negative(value, field_name=f"quota_account.{field_name}")
            else:
                _positive_or_none(value, field_name=f"quota_account.{field_name}")
        for field_name in (
            "minute_requests_used",
            "minute_requests_reserved",
            "day_requests_used",
            "day_requests_reserved",
            "day_rows_used",
            "day_rows_reserved",
            "day_bytes_used",
            "day_bytes_reserved",
            "concurrent_requests",
        ):
            _non_negative(
                getattr(self, field_name),
                field_name=f"quota_account.{field_name}",
            )
        for prefix in ("minute", "day"):
            start = _aware_utc(
                getattr(self, f"{prefix}_window_start"),
                field_name=f"quota_account.{prefix}_window_start",
            )
            end = _aware_utc(
                getattr(self, f"{prefix}_window_end"),
                field_name=f"quota_account.{prefix}_window_end",
            )
            if start >= end:
                raise ValueError(f"{prefix} quota window 必须满足 start < end。")
            object.__setattr__(self, f"{prefix}_window_start", start)
            object.__setattr__(self, f"{prefix}_window_end", end)
        for field_name in ("provider_reset_at", "backoff_until"):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(
                    self,
                    field_name,
                    _aware_utc(value, field_name=f"quota_account.{field_name}"),
                )
        if not isinstance(self.circuit_status, QuotaCircuitStatus):
            raise TypeError("quota_account.circuit_status 必须是 QuotaCircuitStatus。")
        object.__setattr__(
            self,
            "updated_at",
            _aware_utc(self.updated_at, field_name="quota_account.updated_at"),
        )
        if isinstance(self.lock_version, bool) or not isinstance(self.lock_version, int):
            raise TypeError("quota_account.lock_version 必须是整数。")
        if self.lock_version < 1:
            raise ValueError("quota_account.lock_version 必须为正整数。")
        self._validate_balances()

    def _validate_balances(self) -> None:
        checks = (
            (
                self.max_requests_per_minute,
                self.minute_requests_used + self.minute_requests_reserved,
                "每分钟请求",
            ),
            (
                self.max_requests_per_day,
                self.day_requests_used + self.day_requests_reserved,
                "每日请求",
            ),
            (
                self.max_rows_per_day,
                self.day_rows_used + self.day_rows_reserved,
                "每日行数",
            ),
            (
                self.max_bytes_per_day,
                self.day_bytes_used + self.day_bytes_reserved,
                "每日字节数",
            ),
            (
                self.max_concurrent_requests,
                self.concurrent_requests,
                "并发请求",
            ),
        )
        for limit, actual, label in checks:
            if limit is not None and actual > limit:
                raise ValueError(f"{label}已用量与预留量超过硬限制。")

    def availability(
        self,
        estimate: QuotaEstimate,
        *,
        observed_at: datetime,
    ) -> QuotaAvailability:
        now = _aware_utc(observed_at, field_name="observed_at")
        if not self.minute_window_start <= now < self.minute_window_end:
            raise ValueError("检查配额前必须先刷新分钟窗口。")
        if not self.day_window_start <= now < self.day_window_end:
            raise ValueError("检查配额前必须先刷新日窗口。")
        if self.circuit_status is QuotaCircuitStatus.OPEN:
            return QuotaAvailability(False, "circuit_open", self.backoff_until)
        if self.backoff_until is not None and now < self.backoff_until:
            return QuotaAvailability(False, "source_backoff", self.backoff_until)
        checks = (
            (
                self.max_requests_per_minute,
                self.minute_requests_used + self.minute_requests_reserved + estimate.request_count,
                "minute_requests_exhausted",
                self.minute_window_end,
            ),
            (
                self.max_requests_per_day,
                self.day_requests_used + self.day_requests_reserved + estimate.request_count,
                "day_requests_exhausted",
                self.day_window_end,
            ),
            (
                self.max_rows_per_day,
                self.day_rows_used + self.day_rows_reserved + estimate.row_count,
                "day_rows_exhausted",
                self.day_window_end,
            ),
            (
                self.max_bytes_per_day,
                self.day_bytes_used + self.day_bytes_reserved + estimate.byte_count,
                "day_bytes_exhausted",
                self.day_window_end,
            ),
        )
        for limit, projected, reason, retry_at in checks:
            if limit is not None and projected > limit:
                return QuotaAvailability(False, reason, retry_at)
        if (
            self.max_concurrent_requests is not None
            and self.concurrent_requests + estimate.concurrency_units > self.max_concurrent_requests
        ):
            return QuotaAvailability(False, "concurrency_exhausted", None)
        if (
            self.provider_remaining_requests is not None
            and estimate.request_count > self.provider_remaining_requests
        ):
            return QuotaAvailability(
                False,
                "provider_remaining_exhausted",
                self.provider_reset_at,
            )
        return QuotaAvailability(True, None, None)

    def reserve(
        self,
        estimate: QuotaEstimate,
        *,
        observed_at: datetime,
    ) -> SourceQuotaAccount:
        availability = self.availability(estimate, observed_at=observed_at)
        if not availability.allowed:
            raise ValueError(f"当前配额不可预留：{availability.reason_code}。")
        return replace(
            self,
            minute_requests_reserved=self.minute_requests_reserved + estimate.request_count,
            day_requests_reserved=self.day_requests_reserved + estimate.request_count,
            day_rows_reserved=self.day_rows_reserved + estimate.row_count,
            day_bytes_reserved=self.day_bytes_reserved + estimate.byte_count,
            concurrent_requests=self.concurrent_requests + estimate.concurrency_units,
            provider_remaining_requests=(
                None
                if self.provider_remaining_requests is None
                else self.provider_remaining_requests - estimate.request_count
            ),
            updated_at=_aware_utc(observed_at, field_name="observed_at"),
            lock_version=self.lock_version + 1,
        )

    def refresh(
        self,
        policy: SourceQuotaPolicy,
        *,
        observed_at: datetime,
        minute_window_start: datetime,
        minute_window_end: datetime,
        day_window_start: datetime,
        day_window_end: datetime,
    ) -> SourceQuotaAccount:
        now = _aware_utc(observed_at, field_name="observed_at")
        minute_start = _aware_utc(minute_window_start, field_name="minute_window_start")
        minute_end = _aware_utc(minute_window_end, field_name="minute_window_end")
        day_start = _aware_utc(day_window_start, field_name="day_window_start")
        day_end = _aware_utc(day_window_end, field_name="day_window_end")
        minute_reset = not self.minute_window_start <= now < self.minute_window_end
        day_reset = not self.day_window_start <= now < self.day_window_end
        assert policy.policy_hash is not None
        return replace(
            self,
            policy_hash=policy.policy_hash,
            max_requests_per_minute=policy.max_requests_per_minute,
            max_requests_per_day=policy.max_requests_per_day,
            max_rows_per_day=policy.max_rows_per_day,
            max_bytes_per_day=policy.max_bytes_per_day,
            max_concurrent_requests=policy.max_concurrent_requests,
            minute_window_start=minute_start if minute_reset else self.minute_window_start,
            minute_window_end=minute_end if minute_reset else self.minute_window_end,
            minute_requests_used=0 if minute_reset else self.minute_requests_used,
            minute_requests_reserved=0 if minute_reset else self.minute_requests_reserved,
            day_window_start=day_start if day_reset else self.day_window_start,
            day_window_end=day_end if day_reset else self.day_window_end,
            day_requests_used=0 if day_reset else self.day_requests_used,
            day_requests_reserved=0 if day_reset else self.day_requests_reserved,
            day_rows_used=0 if day_reset else self.day_rows_used,
            day_rows_reserved=0 if day_reset else self.day_rows_reserved,
            day_bytes_used=0 if day_reset else self.day_bytes_used,
            day_bytes_reserved=0 if day_reset else self.day_bytes_reserved,
            concurrent_requests=(0 if minute_reset or day_reset else self.concurrent_requests),
            provider_remaining_requests=(
                None
                if self.provider_reset_at is not None and now >= self.provider_reset_at
                else self.provider_remaining_requests
            ),
            provider_reset_at=(
                None
                if self.provider_reset_at is not None and now >= self.provider_reset_at
                else self.provider_reset_at
            ),
            updated_at=now,
            lock_version=self.lock_version + 1,
        )


@dataclass(frozen=True, slots=True)
class SourceQuotaLedgerEntry:
    """不可变配额事件；账户只是可以从事件重建的当前窗口投影。"""

    id: str
    quota_account_id: str
    source_id: str
    source_stream_id: str
    run_id: str
    run_partition_id: str | None
    event_type: QuotaLedgerEventType
    idempotency_key: str
    estimate: QuotaEstimate
    minute_window_start: datetime
    day_window_start: datetime
    reason_code: str | None
    retry_at: datetime | None
    provider_evidence: Mapping[str, object]
    occurred_at: datetime

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "quota_account_id",
            "source_id",
            "source_stream_id",
            "run_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=f"quota_ledger.{field_name}")
        if self.run_partition_id is not None:
            _validate_uuid(
                self.run_partition_id,
                field_name="quota_ledger.run_partition_id",
            )
        if not isinstance(self.event_type, QuotaLedgerEventType):
            raise TypeError("quota_ledger.event_type 必须是 QuotaLedgerEventType。")
        _stable_ref(
            self.idempotency_key,
            field_name="quota_ledger.idempotency_key",
            maximum=500,
        )
        if not isinstance(self.estimate, QuotaEstimate):
            raise TypeError("quota_ledger.estimate 必须是 QuotaEstimate。")
        for field_name in ("minute_window_start", "day_window_start", "occurred_at"):
            object.__setattr__(
                self,
                field_name,
                _aware_utc(
                    getattr(self, field_name),
                    field_name=f"quota_ledger.{field_name}",
                ),
            )
        if self.retry_at is not None:
            object.__setattr__(
                self,
                "retry_at",
                _aware_utc(self.retry_at, field_name="quota_ledger.retry_at"),
            )
        if self.event_type is QuotaLedgerEventType.REJECTED:
            if self.reason_code is None or _REASON_CODE_PATTERN.fullmatch(self.reason_code) is None:
                raise ValueError("rejected 配额事件必须保存 reason_code。")
        elif self.reason_code is not None or self.retry_at is not None:
            raise ValueError("非 rejected 配额事件不能保存拒绝原因或 retry_at。")
        object.__setattr__(
            self,
            "provider_evidence",
            freeze_non_secret_json(
                self.provider_evidence,
                field="quota_ledger.provider_evidence",
            ),
        )


@dataclass(frozen=True, slots=True)
class WatermarkPosition:
    partition_key: PartitionKey
    effective_through: datetime
    known_through: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.partition_key, PartitionKey):
            raise TypeError("watermark_position.partition_key 必须是 PartitionKey。")
        object.__setattr__(
            self,
            "effective_through",
            _aware_utc(
                self.effective_through,
                field_name="watermark_position.effective_through",
            ),
        )
        object.__setattr__(
            self,
            "known_through",
            _aware_utc(
                self.known_through,
                field_name="watermark_position.known_through",
            ),
        )


@dataclass(frozen=True, slots=True)
class DataWatermark:
    """发布成功后推进的当前位置投影，保留具体 Snapshot/Release 证据。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    materialization_definition_id: str
    logical_scope: Mapping[str, object]
    partition_key: PartitionKey
    release_channel: ReleaseChannel
    effective_through: datetime
    known_through: datetime
    snapshot_id: str
    release_id: str
    updated_by_run_id: str
    updated_at: datetime
    lock_version: int
    logical_scope_hash: ContentHash | None = field(default=None)
    partition_key_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
            "snapshot_id",
            "release_id",
            "updated_by_run_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=f"watermark.{field_name}")
        scope = freeze_non_secret_json(
            self.logical_scope,
            field="watermark.logical_scope",
        )
        if set(scope) != {"entity_ids"}:
            raise ValueError("watermark.logical_scope 只能包含 entity_ids。")
        entity_ids = scope["entity_ids"]
        if not isinstance(entity_ids, tuple) or any(
            not isinstance(item, str) or not item for item in entity_ids
        ):
            raise ValueError("watermark.logical_scope.entity_ids 必须是字符串 tuple。")
        if tuple(sorted(set(entity_ids))) != entity_ids:
            raise ValueError("watermark logical entity_ids 必须排序且不重复。")
        object.__setattr__(self, "logical_scope", scope)
        if not isinstance(self.partition_key, PartitionKey):
            raise TypeError("watermark.partition_key 必须是 PartitionKey。")
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("watermark.release_channel 必须是 ReleaseChannel。")
        for field_name in ("effective_through", "known_through", "updated_at"):
            object.__setattr__(
                self,
                field_name,
                _aware_utc(
                    getattr(self, field_name),
                    field_name=f"watermark.{field_name}",
                ),
            )
        if isinstance(self.lock_version, bool) or not isinstance(self.lock_version, int):
            raise TypeError("watermark.lock_version 必须是整数。")
        if self.lock_version < 1:
            raise ValueError("watermark.lock_version 必须为正整数。")
        expected_scope_hash = stable_hash(scope)
        expected_partition_hash = stable_hash(self.partition_key)
        if self.logical_scope_hash is not None and self.logical_scope_hash != expected_scope_hash:
            raise ValueError("logical_scope_hash 与 canonical logical_scope 不一致。")
        if (
            self.partition_key_hash is not None
            and self.partition_key_hash != expected_partition_hash
        ):
            raise ValueError("partition_key_hash 与 canonical PartitionKey 不一致。")
        object.__setattr__(self, "logical_scope_hash", expected_scope_hash)
        object.__setattr__(self, "partition_key_hash", expected_partition_hash)

    def advance(
        self,
        position: WatermarkPosition,
        *,
        snapshot_id: str,
        release_id: str,
        updated_by_run_id: str,
        updated_at: datetime,
    ) -> DataWatermark:
        if position.partition_key != self.partition_key:
            raise ValueError("后继 watermark partition_key 与当前身份不一致。")
        if (
            position.effective_through < self.effective_through
            or position.known_through < self.known_through
        ):
            raise ValueError("watermark effective/known through 均不得倒退。")
        when = _aware_utc(updated_at, field_name="updated_at")
        if when <= self.updated_at:
            raise ValueError("后继 watermark.updated_at 必须严格前进。")
        for field_name, value in (
            ("snapshot_id", snapshot_id),
            ("release_id", release_id),
            ("updated_by_run_id", updated_by_run_id),
        ):
            _validate_uuid(value, field_name=f"watermark.{field_name}")
        if (
            position.effective_through == self.effective_through
            and position.known_through == self.known_through
            and snapshot_id == self.snapshot_id
            and release_id == self.release_id
            and updated_by_run_id == self.updated_by_run_id
        ):
            return self
        return replace(
            self,
            effective_through=position.effective_through,
            known_through=position.known_through,
            snapshot_id=snapshot_id,
            release_id=release_id,
            updated_by_run_id=updated_by_run_id,
            updated_at=when,
            lock_version=self.lock_version + 1,
        )
