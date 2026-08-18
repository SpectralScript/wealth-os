from __future__ import annotations

import copy
import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Self, cast

import pytest

from app.application.data import (
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
    RawExtractionWrite,
    RawIngestionPersistenceError,
    RawObjectIngestionService,
    RawObjectTooLargeError,
    RawObjectWriteRecoveryService,
)
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    ExtractionCompleteness,
    ExtractionEvent,
    RawObject,
    RawObjectWriteIntent,
    RawObjectWriteStatus,
    RawRetentionClass,
)
from app.infrastructure.data import LocalRawObjectStore

API_ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 7, 29, 16, tzinfo=UTC)
RUN_ID = "b1000000-0000-0000-0000-000000000001"
TASK_ID = "b2000000-0000-0000-0000-000000000001"
PARTITION_ID = "b3000000-0000-0000-0000-000000000001"
SOURCE_ID = "b4000000-0000-0000-0000-000000000001"
STREAM_ID = "b5000000-0000-0000-0000-000000000001"


class _RawRepository:
    def __init__(self, state: _State) -> None:
        self._state = state

    def add(self, raw: RawObject) -> None:
        self._state.raw[raw.id] = raw

    def get(self, raw_object_id: str) -> RawObject | None:
        return self._state.raw.get(raw_object_id)

    def get_by_content_identity(
        self,
        sha256: str,
        media_type: str,
        content_encoding: str,
        retention_class: str,
    ) -> RawObject | None:
        identity = (sha256, media_type, content_encoding, retention_class)
        return next(
            (raw for raw in self._state.raw.values() if raw.content_identity == identity),
            None,
        )


class _EventRepository:
    def __init__(self, state: _State) -> None:
        self._state = state

    def append(self, event: ExtractionEvent) -> None:
        self._state.events[event.id] = event

    def get(self, event_id: str) -> ExtractionEvent | None:
        return self._state.events.get(event_id)


class _IntentRepository:
    def __init__(self, state: _State) -> None:
        self._state = state

    def add(self, intent: RawObjectWriteIntent) -> None:
        self._state.intents[intent.id] = intent

    def get(self, intent_id: str) -> RawObjectWriteIntent | None:
        return self._state.intents.get(intent_id)

    def get_by_idempotency_key(self, key: str) -> RawObjectWriteIntent | None:
        return next(
            (item for item in self._state.intents.values() if item.idempotency_key == key),
            None,
        )

    def list_reclaimable(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> tuple[RawObjectWriteIntent, ...]:
        return tuple(
            sorted(
                (
                    item
                    for item in self._state.intents.values()
                    if item.status
                    in {
                        RawObjectWriteStatus.STAGED,
                        RawObjectWriteStatus.OBJECT_COMMITTED,
                        RawObjectWriteStatus.RECLAIMING,
                    }
                    and item.reclaim_after <= due_at
                ),
                key=lambda item: (item.reclaim_after, item.id),
            )[:limit]
        )

    def update_state(
        self,
        intent: RawObjectWriteIntent,
        *,
        expected_status: RawObjectWriteStatus,
        expected_lock_version: int,
    ) -> bool:
        current = self._state.intents.get(intent.id)
        if (
            current is None
            or current.status is not expected_status
            or current.lock_version != expected_lock_version
        ):
            return False
        self._state.intents[intent.id] = intent
        return True


class _State:
    def __init__(self) -> None:
        self.raw: dict[str, RawObject] = {}
        self.events: dict[str, ExtractionEvent] = {}
        self.intents: dict[str, RawObjectWriteIntent] = {}
        self.commit_count = 0
        self.fail_commit_number: int | None = None


class _FakeUnitOfWork:
    def __init__(self, state: _State) -> None:
        self._state = state
        self._snapshot: tuple[
            dict[str, RawObject],
            dict[str, ExtractionEvent],
            dict[str, RawObjectWriteIntent],
        ]
        self._committed = False
        self.raw_objects = _RawRepository(state)
        self.extraction_events = _EventRepository(state)
        self.raw_object_write_intents = _IntentRepository(state)

    def __enter__(self) -> Self:
        self._snapshot = (
            copy.copy(self._state.raw),
            copy.copy(self._state.events),
            copy.copy(self._state.intents),
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not self._committed or exc_type is not None:
            self._state.raw, self._state.events, self._state.intents = self._snapshot

    def commit(self) -> None:
        self._state.commit_count += 1
        if self._state.fail_commit_number == self._state.commit_count:
            raise DataPersistenceError("注入数据库提交失败。")
        self._committed = True


def command(
    *,
    suffix: int,
    event_sequence: int,
    body: tuple[bytes, ...] = (b'{"value":', b"1}"),
) -> RawExtractionWrite:
    return RawExtractionWrite(
        idempotency_key=f"raw:test:{suffix}",
        extraction_event_id=f"b6000000-0000-0000-0000-{suffix:012d}",
        run_id=RUN_ID,
        task_run_id=TASK_ID,
        run_partition_id=PARTITION_ID,
        event_sequence=event_sequence,
        source_id=SOURCE_ID,
        source_stream_id=STREAM_ID,
        request_fingerprint=ContentHash("sha256:" + f"{suffix:064x}"),
        request_summary={"symbol": "000001.SZ"},
        source_request_id=f"request-{suffix}",
        page_cursor={"page": suffix},
        requested_at=NOW,
        responded_at=NOW + timedelta(seconds=1),
        source_event_at=None,
        protocol_status="http:200",
        completeness=ExtractionCompleteness.COMPLETE,
        row_count=1,
        quota_evidence={"remaining": 10},
        rate_limit_evidence={},
        connector_code=ConnectorCode("test_http"),
        connector_revision=1,
        body=body,
        media_type="application/json",
        content_encoding="identity",
        retention_class=RawRetentionClass.STANDARD,
    )


def service(
    state: _State,
    store: LocalRawObjectStore,
    *,
    now: datetime = NOW + timedelta(seconds=2),
) -> RawObjectIngestionService:
    return RawObjectIngestionService(
        uow_factory=cast(
            DataPlatformUnitOfWorkFactory,
            lambda: _FakeUnitOfWork(state),
        ),
        object_store=store,
        clock=lambda: now,
        recovery_delay=timedelta(minutes=5),
    )


def test_streaming_hash_content_dedup_and_independent_events(tmp_path: Path) -> None:
    state = _State()
    store = LocalRawObjectStore(tmp_path)
    writer = service(state, store)

    first = writer.ingest(command(suffix=1, event_sequence=1))
    second = writer.ingest(command(suffix=2, event_sequence=2))
    replay = writer.ingest(command(suffix=1, event_sequence=1))

    assert first.raw_object.id == second.raw_object.id == replay.raw_object.id
    assert len(state.raw) == 1
    assert len(state.events) == 2
    assert not first.content_reused
    assert second.content_reused
    assert replay.idempotent_replay
    assert first.raw_object.sha256 == ContentHash(
        "sha256:48208f9428d64634bd8e28ff345bf0eab60d53c18fa2fbdb0b9bc1e84df2b5f6"
    )


def test_secret_metadata_is_rejected_before_body_is_consumed() -> None:
    consumed = False

    def body() -> object:
        nonlocal consumed
        consumed = True
        yield b"secret"

    with pytest.raises(ValueError, match="敏感字段"):
        replace(
            command(suffix=3, event_sequence=3),
            request_summary={"headers": {"authorization": "Bearer secret"}},
            body=body(),  # type: ignore[arg-type]
        )
    assert not consumed


def test_size_limit_removes_staging_file(tmp_path: Path) -> None:
    state = _State()
    store = LocalRawObjectStore(tmp_path)
    oversized = replace(
        command(suffix=4, event_sequence=4, body=(b"123", b"456")),
        max_bytes=5,
    )
    with pytest.raises(RawObjectTooLargeError):
        service(state, store).ingest(oversized)
    assert not tuple((tmp_path / ".staging").iterdir())
    assert not state.intents


def test_object_success_database_failure_is_reclaimed(tmp_path: Path) -> None:
    state = _State()
    state.fail_commit_number = 3
    store = LocalRawObjectStore(tmp_path)
    writer = service(state, store)

    with pytest.raises(RawIngestionPersistenceError, match="恢复"):
        writer.ingest(command(suffix=5, event_sequence=5))

    intent = next(iter(state.intents.values()))
    assert intent.status is RawObjectWriteStatus.OBJECT_COMMITTED
    assert (tmp_path / intent.object_key).is_file()
    assert not state.raw
    assert not state.events

    state.fail_commit_number = None
    recovery = RawObjectWriteRecoveryService(
        uow_factory=cast(
            DataPlatformUnitOfWorkFactory,
            lambda: _FakeUnitOfWork(state),
        ),
        object_store=store,
        clock=lambda: NOW + timedelta(minutes=10),
    )
    result = recovery.reclaim_expired()
    recovered = next(iter(state.intents.values()))
    assert result.reclaimed == 1
    assert recovered.status is RawObjectWriteStatus.RECLAIMED
    assert not (tmp_path / recovered.object_key).exists()


def run_alembic(database_url: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_sqlite_migration_adds_recovery_table_and_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "dm20.sqlite"
    upgrade = run_alembic(f"sqlite:///{database_path}", "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        indexes = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        triggers = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }
    assert revision == ("20260818_0125",)
    assert "ix_raw_object_write_intents_reclaim" in indexes
    assert {
        "trg_raw_object_write_intents_no_delete",
        "trg_raw_object_write_intents_protect_update",
    } <= triggers
