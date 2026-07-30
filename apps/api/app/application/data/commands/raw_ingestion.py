"""原始响应正文的流式、幂等与可恢复提交。"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol, runtime_checkable
from uuid import uuid4

from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    ExtractionCompleteness,
    ExtractionEvent,
    ExtractionResult,
    RawObject,
    RawObjectWriteIntent,
    RawObjectWriteStatus,
    RawRetentionClass,
)
from app.domain.data.configuration import freeze_non_secret_json


class RawIngestionError(RuntimeError):
    """原始正文提交的稳定应用错误。"""


class RawObjectTooLargeError(RawIngestionError):
    pass


class RawObjectStoreError(RawIngestionError):
    pass


class RawIngestionConflictError(RawIngestionError):
    pass


class RawIngestionPersistenceError(RawIngestionError):
    pass


@dataclass(frozen=True, slots=True)
class RawObjectStageRequest:
    body: Iterable[bytes]
    media_type: str
    content_encoding: str
    retention_class: RawRetentionClass
    max_bytes: int


@dataclass(frozen=True, slots=True)
class StagedRawObject:
    staging_key: str
    object_key: str
    object_uri: str
    sha256: ContentHash
    byte_size: int
    media_type: str
    content_encoding: str
    retention_class: RawRetentionClass

    @property
    def content_identity(self) -> tuple[str, str, str, str]:
        return (
            str(self.sha256),
            self.media_type,
            self.content_encoding,
            self.retention_class.value,
        )


@dataclass(frozen=True, slots=True)
class CommittedRawObject:
    object_key: str
    object_uri: str
    reused: bool


@runtime_checkable
class RawObjectStore(Protocol):
    """对象存储端口；实现必须支持同文件系统内的原子 staging 提交。"""

    def stage(self, request: RawObjectStageRequest) -> StagedRawObject: ...

    def commit(self, staged: StagedRawObject) -> CommittedRawObject: ...

    def abort(self, staging_key: str) -> None: ...

    def delete(self, object_key: str) -> None: ...


@dataclass(frozen=True, slots=True)
class RawExtractionWrite:
    idempotency_key: str
    extraction_event_id: str
    run_id: str
    task_run_id: str
    run_partition_id: str
    event_sequence: int
    source_id: str
    source_stream_id: str
    request_fingerprint: ContentHash
    request_summary: Mapping[str, object]
    source_request_id: str | None
    page_cursor: Mapping[str, object]
    requested_at: datetime
    responded_at: datetime
    source_event_at: datetime | None
    protocol_status: str | None
    completeness: ExtractionCompleteness
    row_count: int | None
    quota_evidence: Mapping[str, object]
    rate_limit_evidence: Mapping[str, object]
    connector_code: ConnectorCode
    connector_revision: int
    body: Iterable[bytes]
    media_type: str
    content_encoding: str
    retention_class: RawRetentionClass
    schema_fingerprint: ContentHash | None = None
    encryption_key_ref: str | None = None
    retention_until: datetime | None = None
    legal_hold: bool = False
    max_bytes: int = 64 * 1024 * 1024

    def __post_init__(self) -> None:
        for field_name in (
            "request_summary",
            "page_cursor",
            "quota_evidence",
            "rate_limit_evidence",
        ):
            object.__setattr__(
                self,
                field_name,
                freeze_non_secret_json(
                    getattr(self, field_name),
                    field=f"raw_extraction_write.{field_name}",
                ),
            )
        if isinstance(self.max_bytes, bool) or self.max_bytes < 1:
            raise ValueError("max_bytes 必须是正整数。")
        if self.completeness is ExtractionCompleteness.UNKNOWN:
            raise ValueError("成功正文写入必须声明明确 completeness。")


@dataclass(frozen=True, slots=True)
class RawIngestionResult:
    raw_object: RawObject
    extraction_event: ExtractionEvent
    content_reused: bool
    idempotent_replay: bool


@dataclass(frozen=True, slots=True)
class RawRecoveryResult:
    inspected: int
    reclaimed: int
    skipped: int
    failed: int


class RawObjectIngestionService:
    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        object_store: RawObjectStore,
        clock: Callable[[], datetime] | None = None,
        recovery_delay: timedelta = timedelta(hours=1),
    ) -> None:
        self._uow_factory = uow_factory
        self._object_store = object_store
        self._clock = clock or (lambda: datetime.now(UTC))
        self._recovery_delay = recovery_delay

    def ingest(self, command: RawExtractionWrite) -> RawIngestionResult:
        staged = self._object_store.stage(
            RawObjectStageRequest(
                body=command.body,
                media_type=command.media_type,
                content_encoding=command.content_encoding,
                retention_class=command.retention_class,
                max_bytes=command.max_bytes,
            )
        )
        try:
            intent, replay = self._register(command, staged)
            if intent.status is RawObjectWriteStatus.FINALIZED:
                self._object_store.abort(staged.staging_key)
                return self._load_result(intent, replay=True)
            if intent.status in {
                RawObjectWriteStatus.RECLAIMING,
                RawObjectWriteStatus.RECLAIMED,
            }:
                raise RawIngestionConflictError("该幂等写入已进入回收流程，不能继续完成。")

            if intent.status is RawObjectWriteStatus.STAGED:
                if replay:
                    self._object_store.abort(staged.staging_key)
                    staged = StagedRawObject(
                        staging_key=intent.staging_key,
                        object_key=intent.object_key,
                        object_uri=intent.object_uri,
                        sha256=intent.sha256,
                        byte_size=intent.byte_size,
                        media_type=intent.media_type,
                        content_encoding=intent.content_encoding,
                        retention_class=intent.retention_class,
                    )
                self._object_store.commit(staged)
                intent = self._mark_object_committed(intent.id)
            else:
                self._object_store.commit(staged)
            return self._finalize(command, intent, replay=replay)
        except RawIngestionError:
            self._object_store.abort(staged.staging_key)
            raise
        except (DataPersistenceError, OSError) as exc:
            self._object_store.abort(staged.staging_key)
            raise RawIngestionPersistenceError("原始正文提交失败，可通过写入意图恢复。") from exc

    def record_failure(
        self,
        *,
        event: ExtractionEvent,
    ) -> ExtractionEvent:
        if event.result is not ExtractionResult.FAILED or event.raw_object_id is not None:
            raise ValueError("失败审计必须是没有 RawObject 的 failed ExtractionEvent。")
        with self._uow_factory() as uow:
            existing = uow.extraction_events.get(event.id)
            if existing is not None:
                return existing
            uow.extraction_events.append(event)
            uow.commit()
        return event

    def _register(
        self,
        command: RawExtractionWrite,
        staged: StagedRawObject,
    ) -> tuple[RawObjectWriteIntent, bool]:
        now = self._clock()
        candidate = RawObjectWriteIntent(
            id=str(uuid4()),
            idempotency_key=command.idempotency_key,
            run_id=command.run_id,
            task_run_id=command.task_run_id,
            run_partition_id=command.run_partition_id,
            extraction_event_id=command.extraction_event_id,
            staging_key=staged.staging_key,
            object_key=staged.object_key,
            object_uri=staged.object_uri,
            sha256=staged.sha256,
            media_type=staged.media_type,
            content_encoding=staged.content_encoding,
            byte_size=staged.byte_size,
            retention_class=staged.retention_class,
            status=RawObjectWriteStatus.STAGED,
            raw_object_id=None,
            object_committed_at=None,
            finalized_at=None,
            reclaimed_at=None,
            reclaim_after=now + self._recovery_delay,
            last_error_code=None,
            created_at=now,
            updated_at=now,
            lock_version=1,
        )
        try:
            with self._uow_factory() as uow:
                existing = uow.raw_object_write_intents.get_by_idempotency_key(
                    command.idempotency_key
                )
                if existing is not None:
                    self._assert_same_request(existing, candidate)
                    return existing, True
                uow.raw_object_write_intents.add(candidate)
                uow.commit()
            return candidate, False
        except DataConcurrencyError:
            with self._uow_factory() as uow:
                winner = uow.raw_object_write_intents.get_by_idempotency_key(
                    command.idempotency_key
                )
            if winner is None:
                raise
            self._assert_same_request(winner, candidate)
            return winner, True

    def _mark_object_committed(self, intent_id: str) -> RawObjectWriteIntent:
        for _ in range(3):
            with self._uow_factory() as uow:
                current = uow.raw_object_write_intents.get(intent_id)
                if current is None:
                    raise RawIngestionPersistenceError("写入意图在对象提交后缺失。")
                if current.status in {
                    RawObjectWriteStatus.OBJECT_COMMITTED,
                    RawObjectWriteStatus.FINALIZED,
                }:
                    return current
                if current.status is not RawObjectWriteStatus.STAGED:
                    raise RawIngestionConflictError("写入意图已被回收任务领取。")
                updated = current.mark_object_committed(occurred_at=self._clock())
                if not uow.raw_object_write_intents.update_state(
                    updated,
                    expected_status=current.status,
                    expected_lock_version=current.lock_version,
                ):
                    continue
                uow.commit()
                return updated
        raise RawIngestionConflictError("标记对象提交状态时发生持续并发冲突。")

    def _finalize(
        self,
        command: RawExtractionWrite,
        intent: RawObjectWriteIntent,
        *,
        replay: bool,
    ) -> RawIngestionResult:
        for _ in range(3):
            try:
                with self._uow_factory() as uow:
                    current = uow.raw_object_write_intents.get(intent.id)
                    if current is None:
                        raise RawIngestionPersistenceError("写入意图在完成事务前缺失。")
                    if current.status is RawObjectWriteStatus.FINALIZED:
                        return self._load_result(current, replay=True)
                    if current.status is not RawObjectWriteStatus.OBJECT_COMMITTED:
                        raise RawIngestionConflictError("写入意图不处于可完成状态。")
                    raw = uow.raw_objects.get_by_content_identity(*current.content_identity)
                    content_reused = raw is not None
                    if raw is None:
                        raw = self._new_raw_object(command, current)
                        uow.raw_objects.add(raw)
                    existing_event = uow.extraction_events.get(command.extraction_event_id)
                    if existing_event is None:
                        event = self._new_event(command, raw.id)
                        uow.extraction_events.append(event)
                    else:
                        event = existing_event
                    finalized = current.finalize(
                        raw_object_id=raw.id,
                        occurred_at=self._clock(),
                    )
                    if not uow.raw_object_write_intents.update_state(
                        finalized,
                        expected_status=current.status,
                        expected_lock_version=current.lock_version,
                    ):
                        raise DataConcurrencyError("写入意图完成状态发生并发冲突。")
                    uow.commit()
                    return RawIngestionResult(raw, event, content_reused, replay)
            except DataConcurrencyError:
                continue
        raise RawIngestionConflictError("原始正文去重完成事务发生持续并发冲突。")

    def _load_result(
        self,
        intent: RawObjectWriteIntent,
        *,
        replay: bool,
    ) -> RawIngestionResult:
        assert intent.raw_object_id is not None
        with self._uow_factory() as uow:
            raw = uow.raw_objects.get(intent.raw_object_id)
            event = uow.extraction_events.get(intent.extraction_event_id)
        if raw is None or event is None:
            raise RawIngestionPersistenceError("已完成写入意图缺少 RawObject 或 ExtractionEvent。")
        return RawIngestionResult(raw, event, True, replay)

    @staticmethod
    def _assert_same_request(
        existing: RawObjectWriteIntent,
        candidate: RawObjectWriteIntent,
    ) -> None:
        if (
            existing.extraction_event_id != candidate.extraction_event_id
            or existing.run_id != candidate.run_id
            or existing.task_run_id != candidate.task_run_id
            or existing.run_partition_id != candidate.run_partition_id
            or existing.content_identity != candidate.content_identity
            or existing.byte_size != candidate.byte_size
            or existing.object_key != candidate.object_key
        ):
            raise RawIngestionConflictError("幂等键已被不同请求或正文占用。")

    def _new_raw_object(
        self,
        command: RawExtractionWrite,
        intent: RawObjectWriteIntent,
    ) -> RawObject:
        return RawObject(
            id=str(uuid4()),
            sha256=intent.sha256,
            uri=intent.object_uri,
            media_type=intent.media_type,
            content_encoding=intent.content_encoding,
            byte_size=intent.byte_size,
            retention_class=intent.retention_class,
            schema_fingerprint=command.schema_fingerprint,
            encryption_key_ref=command.encryption_key_ref,
            retention_until=command.retention_until,
            legal_hold=command.legal_hold,
            created_at=self._clock(),
        )

    def _new_event(self, command: RawExtractionWrite, raw_object_id: str) -> ExtractionEvent:
        return ExtractionEvent(
            id=command.extraction_event_id,
            run_id=command.run_id,
            task_run_id=command.task_run_id,
            run_partition_id=command.run_partition_id,
            event_sequence=command.event_sequence,
            source_id=command.source_id,
            source_stream_id=command.source_stream_id,
            raw_object_id=raw_object_id,
            request_fingerprint=command.request_fingerprint,
            request_summary=command.request_summary,
            source_request_id=command.source_request_id,
            page_cursor=command.page_cursor,
            requested_at=command.requested_at,
            responded_at=command.responded_at,
            source_event_at=command.source_event_at,
            protocol_status=command.protocol_status,
            completeness=command.completeness,
            row_count=command.row_count,
            quota_evidence=command.quota_evidence,
            rate_limit_evidence=command.rate_limit_evidence,
            result=ExtractionResult.SUCCEEDED,
            error_code=None,
            connector_code=command.connector_code,
            connector_revision=command.connector_revision,
            created_at=max(self._clock(), command.responded_at),
        )


class RawObjectWriteRecoveryService:
    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        object_store: RawObjectStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._object_store = object_store
        self._clock = clock or (lambda: datetime.now(UTC))

    def reclaim_expired(self, *, limit: int = 100) -> RawRecoveryResult:
        now = self._clock()
        with self._uow_factory() as uow:
            candidates = tuple(
                uow.raw_object_write_intents.list_reclaimable(due_at=now, limit=limit)
            )
        reclaimed = skipped = failed = 0
        for candidate in candidates:
            try:
                if self._reclaim_one(candidate.id, observed_at=now):
                    reclaimed += 1
                else:
                    skipped += 1
            except (RawIngestionError, DataPersistenceError, OSError):
                failed += 1
        return RawRecoveryResult(len(candidates), reclaimed, skipped, failed)

    def _reclaim_one(self, intent_id: str, *, observed_at: datetime) -> bool:
        with self._uow_factory() as uow:
            current = uow.raw_object_write_intents.get(intent_id)
            if current is None or current.status in {
                RawObjectWriteStatus.FINALIZED,
                RawObjectWriteStatus.RECLAIMED,
            }:
                return False
            if current.status is not RawObjectWriteStatus.RECLAIMING:
                raw = uow.raw_objects.get_by_content_identity(*current.content_identity)
                if raw is not None:
                    return False
                claimed = current.start_reclaim(
                    occurred_at=observed_at,
                    error_code="recovery_expired",
                )
                if not uow.raw_object_write_intents.update_state(
                    claimed,
                    expected_status=current.status,
                    expected_lock_version=current.lock_version,
                ):
                    return False
                uow.commit()
            else:
                claimed = current

        self._object_store.abort(claimed.staging_key)
        self._object_store.delete(claimed.object_key)

        with self._uow_factory() as uow:
            current = uow.raw_object_write_intents.get(intent_id)
            if current is None or current.status is RawObjectWriteStatus.RECLAIMED:
                return current is not None
            if current.status is not RawObjectWriteStatus.RECLAIMING:
                return False
            finished = current.finish_reclaim(occurred_at=self._clock())
            if not uow.raw_object_write_intents.update_state(
                finished,
                expected_status=current.status,
                expected_lock_version=current.lock_version,
            ):
                return False
            uow.commit()
        return True
