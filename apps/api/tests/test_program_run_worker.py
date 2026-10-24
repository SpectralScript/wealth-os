"""派发、重复投递、租约及原子结果接收。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.application.program_run_worker import LeaseLostError, claim, heartbeat
from app.application.program_runs import submit_execution
from app.core.time import now_china
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run, reap_expired, relay
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord
from tests.test_program_run_execution import client_for, command

pytest_plugins = ["tests.test_program_run_execution"]


class Executor:
    def __init__(self, response=None):
        self.calls = 0
        self.response = response or {
            "result": {
                "daily_variance": 0.0004,
                "annualized_volatility": 0.3,
                "daily_var_95": 0.02,
                "daily_expected_shortfall_95": 0.03,
                "concentration_hhi": 1.0,
                "variance_contributions": {"A": 0.0004},
            }
        }

    def execute(self, record, pulse):
        self.calls += 1
        pulse()
        return self.response


def create(engine):
    with Session(engine) as db:
        record, _ = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=command(),
            now=now_china(),
            queue="research",
        )
        return record.run.run_id


def test_outbox_broker_failure_and_duplicate_delivery(database):
    run_id = create(database)
    sessions = sessionmaker(database, expire_on_commit=False)

    def broken(*args):
        raise ConnectionError("broker")

    assert relay(sessions, broken) == 0
    with Session(database) as db:
        assert db.get(ProgramRunRecord, run_id).published_at is None
    sent = []
    assert relay(sessions, lambda *args: sent.append(args)) == 1
    assert sent == [(run_id, "research")]
    executor = Executor()
    execute_run(sessions, run_id, executor, worker="test")
    execute_run(sessions, run_id, executor, worker="duplicate")
    assert executor.calls == 1
    with client_for(database) as client:
        result = client.get(f"/api/v1/program-runs/{run_id}").json()
        assert result["run"]["status"] == "SUCCEEDED"
        assert result["dispatch_status"] == "published"
        assert result["result_projection"] == executor.response["result"]
    with Session(database) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "program_run.transitioned")
            )
            == 3
        )


def test_concurrent_duplicate_claim(database):
    run_id = create(database)
    sessions = sessionmaker(database, expire_on_commit=False)
    executor = Executor()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: execute_run(sessions, run_id, executor, worker="test"), range(2)))
    assert executor.calls == 1


@pytest.mark.parametrize(
    "code,category",
    [
        ("input_invalid", "INPUT"),
        ("environment_mismatch", "INFRASTRUCTURE"),
        ("execution_timeout", "TIMEOUT"),
        ("execution_failed", "PROGRAM"),
    ],
)
def test_worker_failure_category(database, code, category):
    run_id = create(database)
    execute_run(sessionmaker(database), run_id, Executor({"error": code}), worker="test")
    with Session(database) as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.status == "FAILED"
        assert record.run.failures[-1].category == category
        assert record.result_projection is None


def test_expired_worker_and_wrong_token_cannot_receive_or_renew(database):
    run_id = create(database)
    sessions = sessionmaker(database)
    now = now_china()
    with sessions() as db:
        repo = SqlExecutionRepository(db)
        claim(repo, run_id, "secret", "lost", now)
        with pytest.raises(LeaseLostError):
            heartbeat(repo, run_id, "wrong", now + timedelta(seconds=1))
        with pytest.raises(LeaseLostError):
            heartbeat(repo, run_id, "secret", now + timedelta(seconds=31))
    from unittest.mock import patch

    with patch(
        "app.infrastructure.program_runs.worker.now_china", return_value=now + timedelta(seconds=31)
    ):
        assert reap_expired(sessions) == 1
    executor = Executor()
    execute_run(sessions, run_id, executor, worker="redelivery")
    assert executor.calls == 0
    with sessions() as db:
        assert (
            SqlExecutionRepository(db).get(run_id).run.failures[-1].code == "worker_lease_expired"
        )


def test_invalid_result_never_succeeds(database):
    run_id = create(database)
    execute_run(
        sessionmaker(database),
        run_id,
        Executor({"result": {"daily_variance": float("nan")}}),
        worker="test",
    )
    with Session(database) as db:
        assert SqlExecutionRepository(db).get(run_id).run.status == "FAILED"


def test_publish_before_receipt_crash_is_redelivered(database):
    run_id = create(database)
    sessions = sessionmaker(database)
    sent = []

    def ambiguous(*args):
        sent.append(args)
        raise ConnectionError("发送后丢失确认")

    assert relay(sessions, ambiguous) == 0
    assert relay(sessions, lambda *args: sent.append(args)) == 1
    assert len(sent) == 2
    executor = Executor()
    for _ in sent:
        execute_run(sessions, run_id, executor, worker="test")
    assert executor.calls == 1


def test_result_and_success_rollback_when_receipt_audit_fails(database):
    from sqlalchemy import event

    run_id = create(database)

    def fail_receipt(mapper, connection, target):
        if target.action == "program_run.received":
            raise RuntimeError("审计存储失败")

    event.listen(AuditLog, "before_insert", fail_receipt)
    try:
        with pytest.raises(RuntimeError, match="审计存储失败"):
            execute_run(sessionmaker(database), run_id, Executor(), worker="test")
    finally:
        event.remove(AuditLog, "before_insert", fail_receipt)
    with Session(database) as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.status == "RUNNING"
        assert record.result_projection is None


def test_late_result_after_reaping_is_discarded(database):
    from unittest.mock import patch

    run_id = create(database)
    sessions = sessionmaker(database)

    class LateExecutor(Executor):
        def execute(self, record, pulse):
            with patch(
                "app.infrastructure.program_runs.worker.now_china",
                return_value=now_china() + timedelta(seconds=31),
            ):
                assert reap_expired(sessions) == 1
            return self.response

    execute_run(sessions, run_id, LateExecutor(), worker="lost")
    with sessions() as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.status == "FAILED"
        assert record.result_projection is None


def test_candidate_process_is_killed_if_heartbeat_loses_lease(tmp_path, monkeypatch):
    import subprocess
    from types import SimpleNamespace

    from app.infrastructure.program_runs.process import CandidateProcess

    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").touch()

    class Child:
        killed = False
        waited = False

        def communicate(self, *args, **kwargs):
            raise subprocess.TimeoutExpired("test", 1)

        def poll(self):
            return None

        def kill(self):
            self.killed = True

        def wait(self):
            self.waited = True

    child = Child()

    def launch(*args, **kwargs):
        assert "DATABASE_URL" not in kwargs["env"]
        assert "REDIS_URL" not in kwargs["env"]
        assert "-I" in args[0]
        return child

    monkeypatch.setattr(subprocess, "Popen", launch)

    def lost():
        raise LeaseLostError("租约丢失")

    with pytest.raises(LeaseLostError):
        CandidateProcess(tmp_path).execute(
            SimpleNamespace(input_json="{}", environment_json="{}"), lost
        )
    assert child.killed and child.waited
