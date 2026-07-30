"""DM-19 watermark 与 Source/Stream 配额持久化模型。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, validates

from app.domain.data import (
    ContentHash,
    PartitionKey,
    QuotaCircuitStatus,
    QuotaLedgerEventType,
    ReleaseChannel,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase


def _utc_now() -> datetime:
    return datetime.now(UTC)


class DataWatermarkMutationError(ValueError):
    """Watermark 身份、证据或单调位置被非法改写。"""


class SourceQuotaAccountMutationError(ValueError):
    """配额账户身份、窗口或余额被非法改写。"""


class ImmutableSourceQuotaLedgerEntryError(ValueError):
    """配额账本事件只能追加。"""


class DataWatermarkModel(DataPlatformBase):
    __tablename__ = "data_watermarks"
    __table_args__ = (
        UniqueConstraint(
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
            "logical_scope_hash",
            "partition_key_hash",
            "release_channel",
            name="uq_data_watermarks_context",
        ),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_watermarks_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_data_watermarks_definition_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "release_channel IN ('research', 'production')",
            name="release_channel",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index(
            "ix_data_watermarks_snapshot_id",
            "snapshot_id",
        ),
        Index(
            "ix_data_watermarks_release_id",
            "release_id",
        ),
        Index(
            "ix_data_watermarks_updated_by_run_id",
            "updated_by_run_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    logical_scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    logical_scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    partition_key: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    partition_key_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    release_channel: Mapped[str] = mapped_column(String(16), nullable=False)
    effective_through: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    known_through: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.dataset_snapshots.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    release_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.asset_releases.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    updated_by_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("logical_scope")
    def _validate_scope(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="data_watermark.logical_scope")
        return value

    @validates("partition_key")
    def _validate_partition_key(
        self,
        _key: str,
        value: dict[str, str],
    ) -> dict[str, str]:
        PartitionKey(value)
        return value

    @validates("logical_scope_hash", "partition_key_hash")
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("release_channel")
    def _validate_release_channel(self, _key: str, value: str) -> str:
        ReleaseChannel(value)
        return value


class SourceQuotaAccountModel(DataPlatformBase):
    __tablename__ = "source_quota_accounts"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "source_stream_id",
            name="uq_source_quota_accounts_source_stream",
        ),
        UniqueConstraint(
            "id",
            "source_id",
            "source_stream_id",
            name="uq_source_quota_accounts_identity_context",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_quota_accounts_stream_source",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "max_requests_per_minute IS NULL OR max_requests_per_minute >= 1",
            name="minute_limit_positive",
        ),
        CheckConstraint(
            "max_requests_per_day IS NULL OR max_requests_per_day >= 1",
            name="day_request_limit_positive",
        ),
        CheckConstraint(
            "max_rows_per_day IS NULL OR max_rows_per_day >= 1",
            name="day_row_limit_positive",
        ),
        CheckConstraint(
            "max_bytes_per_day IS NULL OR max_bytes_per_day >= 1",
            name="day_byte_limit_positive",
        ),
        CheckConstraint(
            "max_concurrent_requests IS NULL OR max_concurrent_requests >= 1",
            name="concurrent_limit_positive",
        ),
        CheckConstraint(
            "minute_window_end > minute_window_start",
            name="minute_window_order",
        ),
        CheckConstraint(
            "day_window_end > day_window_start",
            name="day_window_order",
        ),
        CheckConstraint(
            "minute_requests_used >= 0 AND minute_requests_reserved >= 0 "
            "AND day_requests_used >= 0 AND day_requests_reserved >= 0 "
            "AND day_rows_used >= 0 AND day_rows_reserved >= 0 "
            "AND day_bytes_used >= 0 AND day_bytes_reserved >= 0 "
            "AND concurrent_requests >= 0",
            name="balances_non_negative",
        ),
        CheckConstraint(
            "max_requests_per_minute IS NULL OR "
            "minute_requests_used + minute_requests_reserved "
            "<= max_requests_per_minute",
            name="minute_request_balance",
        ),
        CheckConstraint(
            "max_requests_per_day IS NULL OR "
            "day_requests_used + day_requests_reserved <= max_requests_per_day",
            name="day_request_balance",
        ),
        CheckConstraint(
            "max_rows_per_day IS NULL OR day_rows_used + day_rows_reserved <= max_rows_per_day",
            name="day_row_balance",
        ),
        CheckConstraint(
            "max_bytes_per_day IS NULL OR day_bytes_used + day_bytes_reserved <= max_bytes_per_day",
            name="day_byte_balance",
        ),
        CheckConstraint(
            "max_concurrent_requests IS NULL OR concurrent_requests <= max_concurrent_requests",
            name="concurrent_balance",
        ),
        CheckConstraint(
            "provider_remaining_requests IS NULL OR provider_remaining_requests >= 0",
            name="provider_remaining_non_negative",
        ),
        CheckConstraint(
            "circuit_status IN ('closed', 'open', 'half_open')",
            name="circuit_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_sources.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    source_stream_id: Mapped[str] = mapped_column(String(36), nullable=False)
    policy_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    max_requests_per_minute: Mapped[int | None] = mapped_column(Integer)
    max_requests_per_day: Mapped[int | None] = mapped_column(Integer)
    max_rows_per_day: Mapped[int | None] = mapped_column(BigInteger)
    max_bytes_per_day: Mapped[int | None] = mapped_column(BigInteger)
    max_concurrent_requests: Mapped[int | None] = mapped_column(Integer)
    minute_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    minute_window_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    minute_requests_used: Mapped[int] = mapped_column(Integer, nullable=False)
    minute_requests_reserved: Mapped[int] = mapped_column(Integer, nullable=False)
    day_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    day_window_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    day_requests_used: Mapped[int] = mapped_column(Integer, nullable=False)
    day_requests_reserved: Mapped[int] = mapped_column(Integer, nullable=False)
    day_rows_used: Mapped[int] = mapped_column(BigInteger, nullable=False)
    day_rows_reserved: Mapped[int] = mapped_column(BigInteger, nullable=False)
    day_bytes_used: Mapped[int] = mapped_column(BigInteger, nullable=False)
    day_bytes_reserved: Mapped[int] = mapped_column(BigInteger, nullable=False)
    concurrent_requests: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_remaining_requests: Mapped[int | None] = mapped_column(Integer)
    provider_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    backoff_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    circuit_status: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    lock_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("policy_hash")
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("circuit_status")
    def _validate_circuit_status(self, _key: str, value: str) -> str:
        QuotaCircuitStatus(value)
        return value


class SourceQuotaLedgerEntryModel(DataPlatformBase):
    __tablename__ = "source_quota_ledger_entries"
    __table_args__ = (
        UniqueConstraint(
            "idempotency_key",
            name="uq_source_quota_ledger_entries_idempotency_key",
        ),
        ForeignKeyConstraint(
            ["quota_account_id", "source_id", "source_stream_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_quota_accounts.id",
                f"{DATA_PLATFORM_SCHEMA}.source_quota_accounts.source_id",
                f"{DATA_PLATFORM_SCHEMA}.source_quota_accounts.source_stream_id",
            ],
            name="fk_source_quota_ledger_entries_account_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_source_quota_ledger_entries_partition_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "event_type IN ('reserved', 'consumed', 'released', 'rejected', 'reconciled')",
            name="event_type",
        ),
        CheckConstraint(
            "request_count >= 1 AND row_count >= 0 AND byte_count >= 0 AND concurrency_units >= 1",
            name="estimate_positive",
        ),
        CheckConstraint(
            "(event_type = 'rejected' AND reason_code IS NOT NULL) "
            "OR (event_type <> 'rejected' AND reason_code IS NULL "
            "AND retry_at IS NULL)",
            name="rejection_evidence",
        ),
        Index(
            "ix_source_quota_ledger_entries_account_occurred",
            "quota_account_id",
            "occurred_at",
        ),
        Index(
            "ix_source_quota_ledger_entries_run_event",
            "run_id",
            "event_type",
            "occurred_at",
        ),
        Index(
            "ix_source_quota_ledger_entries_run_partition_id",
            "run_partition_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    quota_account_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_stream_id: Mapped[str] = mapped_column(String(36), nullable=False)
    run_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    run_partition_id: Mapped[str | None] = mapped_column(String(36))
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(500), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    byte_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    concurrency_units: Mapped[int] = mapped_column(Integer, nullable=False)
    minute_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    day_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    reason_code: Mapped[str | None] = mapped_column(String(96))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_evidence: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("event_type")
    def _validate_event_type(self, _key: str, value: str) -> str:
        QuotaLedgerEventType(value)
        return value

    @validates("provider_evidence")
    def _validate_provider_evidence(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="source_quota_ledger.provider_evidence")
        return value


@event.listens_for(Session, "before_flush")
def _protect_planning_models(
    session: Session,
    _flush_context: object,
    _instances: object,
) -> None:
    for target in session.deleted:
        if isinstance(target, DataWatermarkModel):
            raise DataWatermarkMutationError("DataWatermark 不能删除。")
        if isinstance(target, SourceQuotaAccountModel):
            raise SourceQuotaAccountMutationError("SourceQuotaAccount 不能删除。")
        if isinstance(target, SourceQuotaLedgerEntryModel):
            raise ImmutableSourceQuotaLedgerEntryError("配额账本事件不能删除。")

    for target in session.dirty:
        state = inspect(target)
        changed = {attribute.key for attribute in state.attrs if attribute.history.has_changes()}
        if isinstance(target, SourceQuotaLedgerEntryModel) and changed:
            raise ImmutableSourceQuotaLedgerEntryError("配额账本事件不可修改。")
        if isinstance(target, DataWatermarkModel):
            immutable = {
                "id",
                "data_asset_id",
                "data_contract_id",
                "materialization_definition_id",
                "logical_scope",
                "logical_scope_hash",
                "partition_key",
                "partition_key_hash",
                "release_channel",
            }
            if changed & immutable:
                raise DataWatermarkMutationError("DataWatermark 身份不可修改。")
            old_lock = state.attrs.lock_version.history.deleted
            if old_lock and target.lock_version != old_lock[0] + 1:
                raise DataWatermarkMutationError("Watermark lock_version 必须严格加一。")
            for field_name in ("effective_through", "known_through", "updated_at"):
                history = getattr(state.attrs, field_name).history
                if history.deleted and getattr(target, field_name) <= history.deleted[0]:
                    raise DataWatermarkMutationError(f"{field_name} 不能倒退。")
        if isinstance(target, SourceQuotaAccountModel):
            if changed & {"id", "source_id", "source_stream_id"}:
                raise SourceQuotaAccountMutationError("SourceQuotaAccount 身份不可修改。")
            old_lock = state.attrs.lock_version.history.deleted
            if old_lock and target.lock_version != old_lock[0] + 1:
                raise SourceQuotaAccountMutationError(
                    "SourceQuotaAccount lock_version 必须严格加一。"
                )
            for field_name in ("minute_window_start", "day_window_start", "updated_at"):
                history = getattr(state.attrs, field_name).history
                if history.deleted and getattr(target, field_name) < history.deleted[0]:
                    raise SourceQuotaAccountMutationError(f"{field_name} 不能倒退。")
