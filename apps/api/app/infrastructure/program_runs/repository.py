"""以唯一约束和聚合 CAS 保证请求幂等及状态不丢失。"""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import fields, replace
from datetime import UTC
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionRecord
from app.domain.execution_identity import content_hash
from app.domain.program_run import (
    PROGRAM_RUN_TRANSITIONS,
    ProgramRun,
    ProgramRunConcurrencyError,
    ProgramRunTransitionError,
)
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord

CODEC = TypeAdapter(ProgramRun)


def encode(run: ProgramRun) -> dict[str, Any]:
    return dict(CODEC.dump_python(run, mode="json"))


def decode(row: ProgramRunRecord) -> ExecutionRecord:
    run = CODEC.validate_json(json.dumps(row.snapshot))
    if (
        (
            row.created_at.replace(tzinfo=UTC)
            if row.created_at.tzinfo is None
            else row.created_at.astimezone(UTC)
        )
        != run.created_at.astimezone(UTC)
        or run.run_id != row.id
        or run.owner_ref != row.owner_user_id
        or run.fingerprint != row.fingerprint
        or run.lock_version != row.lock_version
        or run.current_attempt.number != row.attempt_number
        or run.status.value != row.status
        or run.input_snapshots[0].content_hash != content_hash(json.loads(row.input_json))
        or run.environment_hash != content_hash(json.loads(row.environment_json))
    ):
        raise ValueError("运行快照与持久化索引不一致。")
    return ExecutionRecord(
        run,
        row.input_json,
        row.environment_json,
        row.request_hash,
        "published"
        if row.published_at
        else (
            "pending"
            if json.loads(row.environment_json).get("dispatch_enabled")
            else "not_dispatched"
        ),
        row.result_projection,
        row.persist_result,
        row.result_reference,
        row.recovery_attempts,
        row.projection_version,
    )


class SqlExecutionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, run_id: str) -> ExecutionRecord | None:
        row = self.session.get(ProgramRunRecord, run_id, populate_existing=True)
        return None if row is None else decode(row)

    def by_key(self, owner: str, key: str) -> ExecutionRecord | None:
        row = self.session.scalar(
            select(ProgramRunRecord).where(
                ProgramRunRecord.owner_user_id == owner, ProgramRunRecord.idempotency_key == key
            )
        )
        return None if row is None else decode(row)

    def owned(self, owner: str, run_id: str) -> ExecutionRecord | None:
        row = self.session.scalar(
            select(ProgramRunRecord).where(
                ProgramRunRecord.owner_user_id == owner, ProgramRunRecord.id == run_id
            )
        )
        return None if row is None else decode(row)

    def owned_many(self, owner: str, run_ids: Collection[str]) -> dict[str, ExecutionRecord]:
        if not run_ids:
            return {}
        rows = self.session.scalars(
            select(ProgramRunRecord).where(
                ProgramRunRecord.owner_user_id == owner, ProgramRunRecord.id.in_(run_ids)
            )
        )
        return {row.id: decode(row) for row in rows}

    def insert(self, record: ExecutionRecord) -> ExecutionRecord:
        run = record.run
        dialect = self.session.get_bind().dialect.name
        if dialect not in {"sqlite", "postgresql"}:
            raise ValueError("运行持久化仅支持 PostgreSQL 或 SQLite。")
        insert = pg_insert if dialect == "postgresql" else sqlite_insert
        statement = (
            insert(ProgramRunRecord)
            .values(
                id=run.run_id,
                created_at=run.created_at.astimezone(UTC),
                owner_user_id=run.owner_ref,
                idempotency_key=run.idempotency_key,
                request_hash=record.request_hash,
                fingerprint=run.fingerprint,
                status=run.status.value,
                lock_version=run.lock_version,
                input_json=record.input_json,
                environment_json=record.environment_json,
                snapshot=encode(run),
                persist_result=record.persist_result,
                delivery_due_at=run.created_at
                if json.loads(record.environment_json).get("dispatch_enabled")
                else None,
            )
            .on_conflict_do_nothing(index_elements=["owner_user_id", "idempotency_key"])
        )
        inserted = self.session.scalar(statement.returning(ProgramRunRecord.id))
        if inserted is None:
            existing = self.by_key(run.owner_ref, run.idempotency_key)
            if existing is None:
                raise ProgramRunConcurrencyError("并发创建未返回稳定运行，请重新读取。")
            return existing
        self.session.add(
            AuditLog(
                user_id=run.owner_ref,
                action="program_run.submitted",
                entity_type="ProgramRun",
                entity_id=run.run_id,
                message="已登记周期策略运行，等待宿主派发。"
                if run.automation_plan_ref
                else "已登记风险执行请求，尚未派发。",
                details={
                    "fingerprint": run.fingerprint,
                    "request_hash": record.request_hash,
                    "attempt": 1,
                    **(
                        {"automation_plan_ref": run.automation_plan_ref}
                        if run.automation_plan_ref
                        else {}
                    ),
                },
            )
        )
        return replace(
            record,
            dispatch_status="pending"
            if json.loads(record.environment_json).get("dispatch_enabled")
            else "not_dispatched",
        )

    def save_state(self, run: ProgramRun, *, expected_version: int) -> None:
        current = self.owned(run.owner_ref, run.run_id)
        if current is None or current.run.lock_version != expected_version:
            raise ProgramRunConcurrencyError("运行版本已变化，请重新读取。")
        if current.run.terminal or (
            run.status != current.run.status
            and run.status not in PROGRAM_RUN_TRANSITIONS[current.run.status]
        ):
            raise ProgramRunTransitionError("运行状态不可回拨或重开。")
        mutable = {
            "status",
            "progress",
            "logs",
            "artifacts",
            "findings",
            "attempts",
            "failures",
            "checkpoint",
            "cancel_request",
            "started_at",
            "finished_at",
            "updated_at",
            "lock_version",
        }
        if any(
            getattr(run, field.name) != getattr(current.run, field.name)
            for field in fields(run)
            if field.name not in mutable
        ):
            raise ValueError("不能修改运行的固定执行规格。")
        if run.lock_version != expected_version + 1:
            raise ProgramRunConcurrencyError("更新必须基于下一个运行版本。")
        extra: dict[str, Any] = {}
        if len(run.attempts) > len(current.run.attempts):
            extra = {
                "delivery_due_at": run.current_attempt.retry_not_before or run.updated_at,
                "published_at": None,
            }
        elif run.current_attempt.lease is not None or run.terminal:
            extra = {"delivery_due_at": None}
        result = self.session.execute(
            update(ProgramRunRecord)
            .where(
                ProgramRunRecord.id == run.run_id,
                ProgramRunRecord.owner_user_id == run.owner_ref,
                ProgramRunRecord.lock_version == expected_version,
            )
            .values(
                snapshot=encode(run),
                status=run.status.value,
                lock_version=run.lock_version,
                attempt_number=run.current_attempt.number,
                lease_expires_at=run.current_attempt.lease.expires_at
                if run.current_attempt.lease
                else None,
                **extra,
            )
        )
        if result.rowcount != 1:  # type: ignore[attr-defined]
            raise ProgramRunConcurrencyError("运行已被并发更新。")
        self.session.add(
            AuditLog(
                user_id=run.owner_ref,
                action="program_run.cancel_requested"
                if current.run.cancel_request is None and run.cancel_request is not None
                else "program_run.transitioned",
                entity_type="ProgramRun",
                entity_id=run.run_id,
                message="已记录宿主运行状态变化。",
                details={
                    "status": run.status.value,
                    "lock_version": run.lock_version,
                    "attempt": run.current_attempt.number,
                },
            )
        )

    def commit(self) -> None:
        self.session.commit()
