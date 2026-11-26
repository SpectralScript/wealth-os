"""宿主执行规格的真实数据库与 HTTP 契约。"""

from __future__ import annotations

import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.api.v1.auth import get_current_user
from app.api.v1.program_runs import router
from app.application.program_runs import submit_execution
from app.db.base import Base
from app.db.session import get_db
from app.domain.program_run import Lease, ProgramRunConcurrencyError, ProgramRunStatus
from app.domain.risk_execution import ExecutionSubmission, freeze_risk_input
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.models import AuditLog, User
from app.models.program_run import ProgramRunRecord

NOW = datetime(2026, 9, 21, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path):
    url = os.environ.get("WEALTH_OS_EXECUTION_TEST_DATABASE_URL")
    admin = None
    schema = "execution_test_" + uuid4().hex
    if url:
        assert url.startswith("postgresql")
        admin = create_engine(url)
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        engine = create_engine(
            f"sqlite:///{tmp_path / 'execution.db'}", connect_args={"check_same_thread": False}
        )

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, record):
        if not url:
            connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for owner in ("alice", "bob"):
            session.add(
                User(
                    id=owner,
                    email=f"{owner}@example.test",
                    display_name=owner,
                    password_hash="unused",
                    is_active=True,
                )
            )
        session.commit()
    yield engine
    engine.dispose()
    if admin:
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()


def payload() -> dict:
    return {
        "operation": "risk.calculate",
        "environment_profile_id": FixedEnvironmentCatalog().entries()[0]["profile_id"],
        "covariance": {"A": {"A": 0.0004}},
        "weights": {"A": 1.0},
        "annualization_factor": 252,
    }


def command(key: str = "request-1") -> ExecutionSubmission:
    value = payload()
    return ExecutionSubmission(
        freeze_risk_input(value["covariance"], value["weights"], 252),
        value["environment_profile_id"],
        key,
    )


def client_for(engine, owner: str = "alice", active: bool = True) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_current_user] = lambda: User(id=owner, is_active=active)
    return TestClient(app)


def test_submit_replay_query_and_frozen_attempt(database) -> None:
    with client_for(database) as client:
        body = payload()
        response = client.post(
            "/api/v1/program-runs", json=body, headers={"Idempotency-Key": "first"}
        )
        assert response.status_code == 202, response.text
        saved = response.json()
        assert saved["dispatch_status"] == "pending"
        assert saved["run"]["status"] == "QUEUED"
        assert saved["run"]["attempts"][0]["number"] == 1
        assert saved["run"]["attempts"][0]["lease"] is None
        assert saved["run"]["task_id"] is None and saved["run"]["domain_run_ref"] is None
        assert saved["run"]["artifacts"] == []
        replay = client.post(
            "/api/v1/program-runs", json=body, headers={"Idempotency-Key": "first"}
        )
        assert replay.status_code == 200 and replay.json()["reused"]
        assert replay.json()["run"] == saved["run"]
        detail = client.get("/api/v1/program-runs/" + saved["run"]["run_id"])
        assert detail.json() == saved
        body["weights"]["A"] = 0.5
        conflict = client.post(
            "/api/v1/program-runs", json=body, headers={"Idempotency-Key": "first"}
        )
        assert conflict.status_code == 409
        new = client.post("/api/v1/program-runs", json=body, headers={"Idempotency-Key": "second"})
        assert (
            new.status_code == 202
            and new.json()["run"]["fingerprint"] != saved["run"]["fingerprint"]
        )
    with Session(database) as session:
        assert session.scalar(select(func.count()).select_from(ProgramRunRecord)) == 2
        assert session.scalar(select(func.count()).select_from(AuditLog)) == 2


def test_owner_isolation_and_inactive_user(database) -> None:
    with client_for(database) as alice, client_for(database, "bob") as bob:
        saved = alice.post(
            "/api/v1/program-runs", json=payload(), headers={"Idempotency-Key": "same"}
        ).json()
        assert bob.get("/api/v1/program-runs/" + saved["run"]["run_id"]).status_code == 404
        other = bob.post(
            "/api/v1/program-runs", json=payload(), headers={"Idempotency-Key": "same"}
        )
        assert other.status_code == 202 and other.json()["run"]["owner_ref"] == "bob"
    with client_for(database, active=False) as client:
        assert (
            client.post(
                "/api/v1/program-runs", json=payload(), headers={"Idempotency-Key": "blocked"}
            ).status_code
            == 403
        )
        assert client.get("/api/v1/program-runs/" + saved["run"]["run_id"]).status_code == 403
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    with TestClient(app) as unauthenticated:
        assert unauthenticated.get("/api/v1/program-runs/environments").status_code in (401, 403)


@pytest.mark.parametrize(
    "change,status",
    [
        ({"operation": "model.train"}, 422),
        ({"owner_user_id": "bob"}, 422),
        ({"status": "SUCCEEDED"}, 422),
        ({"environment_profile_id": "sha256:" + "0" * 64}, 503),
        ({"annualization_factor": True}, 422),
        ({"weights": {"B": 1.0}}, 422),
        ({"weights": {"A": -1.0}}, 422),
        ({"weights": {"A": True}}, 422),
        ({"credentials": {"token": "not-allowed"}}, 422),
    ],
)
def test_invalid_or_unadmitted_request_never_persists(database, change: dict, status: int) -> None:
    with client_for(database) as client:
        result = client.post(
            "/api/v1/program-runs", json={**payload(), **change}, headers={"Idempotency-Key": "bad"}
        )
        assert result.status_code == status, result.text
    with Session(database) as session:
        assert session.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        assert session.scalar(select(func.count()).select_from(AuditLog)) == 0


def test_environment_change_with_same_key_conflicts(database) -> None:
    with client_for(database) as client:
        body = payload()
        assert (
            client.post(
                "/api/v1/program-runs", json=body, headers={"Idempotency-Key": "env"}
            ).status_code
            == 202
        )
        body["environment_profile_id"] = "sha256:" + "1" * 64
        assert (
            client.post(
                "/api/v1/program-runs", json=body, headers={"Idempotency-Key": "env"}
            ).status_code
            == 409
        )


def test_concurrent_submission_has_one_run_and_one_audit(database) -> None:
    barrier = Barrier(2)

    class RacingRepository(SqlExecutionRepository):
        initial = True

        def by_key(self, owner, key):
            if self.initial:
                self.initial = False
                barrier.wait(timeout=10)
                return None
            return super().by_key(owner, key)

    def submit_one():
        with Session(database) as session:
            return submit_execution(
                RacingRepository(session),
                FixedEnvironmentCatalog(),
                owner="alice",
                active=True,
                command=command("concurrent"),
                now=NOW,
                queue="research",
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = list(executor.map(lambda _: submit_one(), range(2)))
    assert first[0].run.run_id == second[0].run.run_id
    assert sorted((first[1], second[1])) == [False, True]
    with Session(database) as session:
        assert session.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        assert session.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_state_roundtrip_and_stale_update_rejected(database) -> None:
    with Session(database) as session:
        repo = SqlExecutionRepository(session)
        record, _ = submit_execution(
            repo,
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=command(),
            now=NOW,
            queue="research",
        )
        lease = Lease("worker:test", "a" * 64, NOW, NOW + timedelta(minutes=1), NOW)
        running = record.run.claim_current_attempt(lease=lease, occurred_at=NOW, expected_version=1)
        repo.save_state(running, expected_version=1)
        repo.commit()
    with Session(database) as session:
        repo = SqlExecutionRepository(session)
        restored = repo.owned("alice", record.run.run_id)
        assert restored.run == running
        assert restored.run.status is ProgramRunStatus.RUNNING
        assert restored.run.current_attempt.lease.token_hash == "a" * 64
        with pytest.raises(ProgramRunConcurrencyError):
            repo.save_state(running, expected_version=1)


def test_audit_failure_rolls_back_run(database) -> None:
    with Session(database) as session:

        @event.listens_for(session, "before_flush")
        def fail_audit(db, context, instances):
            if any(isinstance(item, AuditLog) for item in db.new):
                raise RuntimeError("模拟审计保存失败")

        with pytest.raises(RuntimeError, match="审计"):
            submit_execution(
                SqlExecutionRepository(session),
                FixedEnvironmentCatalog(),
                owner="alice",
                active=True,
                command=command(),
                now=NOW,
                queue="research",
            )
        session.rollback()
    with Session(database) as session:
        assert session.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


def test_snapshot_mutation_is_rejected(database) -> None:
    from dataclasses import replace

    with Session(database) as session:
        repo = SqlExecutionRepository(session)
        record, _ = submit_execution(
            repo,
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=command(),
            now=NOW,
            queue="research",
        )
        with pytest.raises(ValueError, match="固定执行规格"):
            repo.save_state(
                replace(record.run, max_attempts=record.run.max_attempts + 1, lock_version=2),
                expected_version=1,
            )


def test_program_run_migration_round_trip(database) -> None:
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    ProgramRunRecord.__table__.drop(database)
    revision = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "alembic/versions/20260921_0128_program_runs.py")
    )
    delivery = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/20260921_0129_program_run_delivery.py"
        )
    )
    result = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/20261024_0130_program_run_results.py"
        )
    )
    recovery = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/20261024_0131_program_run_recovery.py"
        )
    )
    console = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/20261024_0132_program_run_console.py"
        )
    )
    with database.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            revision["upgrade"]()
            delivery["upgrade"]()
            result["upgrade"]()
            recovery["upgrade"]()
            console["upgrade"]()
    assert {column["name"] for column in inspect(database).get_columns("program_runs")} == set(
        ProgramRunRecord.__table__.columns.keys()
    )
    with Session(database) as session:
        record, _ = submit_execution(
            SqlExecutionRepository(session),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=command(),
            now=NOW,
            queue="research",
        )
        assert SqlExecutionRepository(session).owned("alice", record.run.run_id).run == record.run
    with database.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            console["downgrade"]()
            recovery["downgrade"]()
            result["downgrade"]()
            delivery["downgrade"]()
            revision["downgrade"]()
    assert not inspect(database).has_table("program_runs")
