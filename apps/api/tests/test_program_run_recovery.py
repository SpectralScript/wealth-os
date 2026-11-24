"""失联、孤儿结果、有限重跑和本人恢复命令的行为验证。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.application.program_run_worker import (
    LeaseLostError,
    claim,
    heartbeat,
)
from app.application.program_runs import ExecutionEnvironmentError, submit_execution
from app.core.time import now_china
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.recovery import recover_expired, restore_projection
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import ResultUnavailable
from app.infrastructure.program_runs.worker import execute_run, reap_expired, relay
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord
from tests.test_program_run_execution import client_for, command
from tests.test_program_run_results import REF
from tests.test_program_run_worker import Executor

pytest_plugins = ["tests.test_program_run_execution"]


class Clock:
    def __init__(self):
        self.value = now_china()

    def __call__(self):
        self.value += timedelta(microseconds=1)
        return self.value

    def advance(self, seconds):
        self.value += timedelta(seconds=seconds)


class Results:
    def __init__(self, saved=False, error=None):
        self.saved = saved
        self.error = error
        self.reads = 0

    def recover(self, record, pulse):
        self.reads += 1
        if self.error:
            raise self.error
        return (REF, Executor().response["result"]) if self.saved else None

    def read(self, record, *, max_bytes):
        self.reads += 1
        return Executor().response["result"]

    def save(self, record, value, pulse):
        self.saved = True
        return REF


def seed(engine, clock, persist=False, *, expired=True):
    past = clock() - timedelta(seconds=60)
    with Session(engine) as db:
        repo = SqlExecutionRepository(db)
        record, _ = submit_execution(
            repo,
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=replace(command(), persist_result=persist),
            now=past,
            queue="research",
        )
        if expired:
            record = claim(
                repo, record.run.run_id, "old-token", "lost-worker", past + timedelta(seconds=1)
            )
        return record


def get(engine, run_id):
    with Session(engine) as db:
        return SqlExecutionRepository(db).get(run_id)


def test_persisted_orphan_restores_same_attempt_without_computing(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, True)
    results = Results(saved=True)
    sessions = sessionmaker(database)
    assert reap_expired(sessions, cleanup=lambda _: True, results=results) == 1
    restored = get(database, record.run.run_id)
    assert restored.run.status == "SUCCEEDED" and len(restored.run.attempts) == 1
    assert restored.result_reference == REF
    assert restored.run.fingerprint == record.run.fingerprint
    executor = Executor()
    execute_run(sessions, record.run.run_id, executor, worker="duplicate", results=results)
    assert executor.calls == 0 and results.reads == 1
    with sessions() as db:
        with pytest.raises(LeaseLostError):
            heartbeat(SqlExecutionRepository(db), record.run.run_id, "old-token", clock())


def test_upgrade_recovers_verified_orphan_and_blocks_old_profile_reexecution(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    orphan = seed(database, clock, True)
    sessions = sessionmaker(database)
    with sessions() as db:
        queued, _ = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=replace(command(), idempotency_key="upgrade-queued"),
            now=clock(),
            queue="research",
        )

    def obsolete(_self, _profile_id):
        raise ExecutionEnvironmentError("旧执行配置已下线。")

    monkeypatch.setattr(FixedEnvironmentCatalog, "resolve", obsolete)
    results = Results(saved=True)
    assert reap_expired(sessions, cleanup=lambda _: True, results=results) == 1
    restored = get(database, orphan.run.run_id)
    assert restored.run.status == "SUCCEEDED" and len(restored.run.attempts) == 1
    assert restored.result_reference == REF and results.reads == 1
    assert restored.environment_json == orphan.environment_json
    assert restored.input_json == orphan.input_json

    executor = Executor()
    execute_run(sessions, queued.run.run_id, executor, worker="new-version")
    blocked = get(database, queued.run.run_id)
    assert blocked.run.status == "FAILED" and executor.calls == 0
    assert blocked.run.failures[-1].code == "environment_mismatch"
    assert (
        blocked.environment_json == queued.environment_json
        and blocked.input_json == queued.input_json
    )


def test_memory_loss_gets_new_attempt_and_obeys_backoff(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock)
    sessions = sessionmaker(database)
    assert reap_expired(sessions, cleanup=lambda _: True) == 1
    pending = get(database, record.run.run_id)
    assert pending.run.status == "RUNNING" and pending.run.current_attempt.status == "QUEUED"
    assert (
        len(pending.run.attempts) == 2 and pending.run.failures[-1].code == "worker_lease_expired"
    )
    executor = Executor()
    execute_run(sessions, record.run.run_id, executor, worker="too-early")
    assert executor.calls == 0 and relay(sessions, lambda *args: None) == 0
    clock.advance(6)
    assert relay(sessions, lambda *args: None) == 1
    execute_run(sessions, record.run.run_id, executor, worker="retry")
    restored = get(database, record.run.run_id)
    assert restored.run.status == "SUCCEEDED" and executor.calls == 1
    assert (
        restored.run.input_snapshots == record.run.input_snapshots
        and restored.environment_json == record.environment_json
    )


def test_timeout_retry_budget_is_finite(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, expired=False)
    executor = Executor(
        {"error": "execution_timeout", "isolation": {"exit_confirmed": True, "reclaimed": True}}
    )
    sessions = sessionmaker(database)
    execute_run(sessions, record.run.run_id, executor, worker="timeout")
    assert get(database, record.run.run_id).run.current_attempt.number == 2
    clock.advance(6)
    execute_run(sessions, record.run.run_id, executor, worker="timeout")
    failed = get(database, record.run.run_id)
    assert failed.run.status == "FAILED" and len(failed.run.attempts) == 2
    execute_run(sessions, record.run.run_id, executor, worker="duplicate")
    assert executor.calls == 2


@pytest.mark.parametrize(
    "error",
    [
        ResultUnavailable("凭据不属于运行"),
        ResultUnavailable("没有凭据的对象"),
        ResultUnavailable("hash 失效"),
    ],
)
def test_unsafe_orphan_is_rejected_without_recomputation(database, monkeypatch, error):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, True)
    assert (
        reap_expired(sessionmaker(database), cleanup=lambda _: True, results=Results(error=error))
        == 1
    )
    failed = get(database, record.run.run_id)
    assert failed.run.status == "FAILED" and failed.run.failures[-1].code == "artifact_invalid"
    assert len(failed.run.attempts) == 1 and failed.result_reference is None


def test_recovery_io_unavailability_is_bounded(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, True)
    results = Results(error=IsolationUnavailable("reader不可用"))
    sessions = sessionmaker(database)
    for _ in range(2):
        assert reap_expired(sessions, cleanup=lambda _: True, results=results) == 0
        clock.advance(31)
    assert reap_expired(sessions, cleanup=lambda _: True, results=results) == 1
    failed = get(database, record.run.run_id)
    assert failed.run.status == "FAILED" and failed.run.failures[-1].code == "recovery_unavailable"
    assert results.reads == 2 and failed.recovery_attempts == 2


def test_cancel_has_priority_over_saved_orphan(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, True)
    monkeypatch.setattr("app.api.v1.program_runs.now_china", clock)
    with client_for(database) as client:
        response = client.post(
            f"/api/v1/program-runs/{record.run.run_id}/cancel",
            json={
                "request_id": "cancel",
                "reason": "停止",
                "expected_version": record.run.lock_version,
            },
        )
        assert response.status_code == 200
    results = Results(saved=True)
    assert reap_expired(sessionmaker(database), cleanup=lambda _: True, results=results) == 1
    assert get(database, record.run.run_id).run.status == "CANCELLED" and results.reads == 0


def test_concurrent_recovery_only_receives_once(database):
    clock = Clock()
    record = seed(database, clock, True)
    sessions = sessionmaker(database)
    results = Results(saved=True)
    barrier = Barrier(2)

    def recover(_):
        barrier.wait()
        return recover_expired(sessions, record.run.run_id, cleanup=lambda _: True, results=results)

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(recover, range(2))) == 1
    assert results.reads == 1
    with sessions() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "program_run.recovery_received")
            )
            == 1
        )


def test_failed_recovery_commit_keeps_reference_unassociated(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, True)
    sessions = sessionmaker(database)
    results = Results(saved=True)

    def fail(mapper, connection, target):
        if target.action == "program_run.recovery_received":
            raise RuntimeError("接收审计失败")

    event.listen(AuditLog, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError):
            reap_expired(sessions, cleanup=lambda _: True, results=results)
    finally:
        event.remove(AuditLog, "before_insert", fail)
    pending = get(database, record.run.run_id)
    assert pending.run.status == "RUNNING" and pending.result_reference is None
    clock.advance(31)
    assert reap_expired(sessions, cleanup=lambda _: True, results=results) == 1
    assert get(database, record.run.run_id).run.status == "SUCCEEDED"


def test_projection_repair_keeps_terminal_immutable_and_is_idempotent(database):
    clock = Clock()
    record = seed(database, clock, True, expired=False)
    sessions = sessionmaker(database)
    results = Results()
    execute_run(sessions, record.run.run_id, Executor(), worker="test", results=results)
    original = get(database, record.run.run_id)
    with sessions() as db:
        db.execute(
            update(ProgramRunRecord)
            .where(ProgramRunRecord.id == record.run.run_id)
            .values(result_projection=None)
        )
        db.commit()
    restored, reused = restore_projection(
        sessions,
        results,
        owner="alice",
        active=True,
        run_id=record.run.run_id,
        expected_version=original.run.lock_version,
    )
    assert not reused and restored.run == original.run
    assert restored.projection_version == original.projection_version + 1
    assert restore_projection(
        sessions,
        results,
        owner="alice",
        active=True,
        run_id=record.run.run_id,
        expected_version=original.run.lock_version,
    )[1]


def test_retry_permission_immutable_input_and_idempotency(database):
    clock = Clock()
    record = seed(database, clock, expired=False)
    url = f"/api/v1/program-runs/{record.run.run_id}"
    with client_for(database) as client:
        version = client.post(
            url + "/cancel", json={"request_id": "cancel", "reason": "停止", "expected_version": 1}
        ).json()["run"]["lock_version"]
    body = {"expected_version": version}
    headers = {"Idempotency-Key": "retry-1"}
    with client_for(database, "bob") as client:
        assert client.post(url + "/retry", json=body, headers=headers).status_code == 404
    with client_for(database, active=False) as client:
        assert client.post(url + "/retry", json=body, headers=headers).status_code == 403
    with client_for(database) as client:
        first = client.post(url + "/retry", json=body, headers=headers)
        assert first.status_code == 202, first.text
        replay = client.post(url + "/retry", json=body, headers=headers)
        assert (
            replay.status_code == 200
            and replay.json()["run"]["run_id"] == first.json()["run"]["run_id"]
        )
        assert first.json()["run"]["retry_of_run_id"] == record.run.run_id
        assert first.json()["run"]["fingerprint"] == record.run.fingerprint
        assert client.get(url).json()["run"]["status"] == "CANCELLED"
        assert (
            client.post(
                url + "/retry", json={"expected_version": 99}, headers={"Idempotency-Key": "stale"}
            ).status_code
            == 409
        )
        assert (
            client.post(url + "/retry", json={**body, "owner": "bob"}, headers=headers).status_code
            == 422
        )


def test_retry_use_case_without_http_or_database():
    from app.application.program_run_recovery import request_retry
    from app.domain.program_run import FailureCategory, Lease, RunFailure
    from tests.test_execution_specification import Catalog, MemoryRepository

    clock = Clock()
    repo = MemoryRepository()
    record, _ = submit_execution(
        repo,
        Catalog(),
        owner="alice",
        active=True,
        command=command(),
        now=clock(),
        queue="research",
    )
    now = clock()
    run = record.run.claim_current_attempt(
        lease=Lease("worker", "a" * 64, now, now + timedelta(seconds=30), now),
        occurred_at=now,
        expected_version=1,
    )
    run = run.fail_current_attempt(
        RunFailure(FailureCategory.TIMEOUT, "execution_timeout", "计算超时", True, clock()),
        retry=False,
        expected_version=2,
    )
    repo.records[("alice", run.idempotency_key)] = replace(record, run=run)
    child, reused = request_retry(
        repo,
        Catalog(),
        owner="alice",
        active=True,
        run_id=run.run_id,
        key="recovery",
        expected_version=3,
        now=clock(),
    )
    assert not reused and child.run.retry_of_run_id == run.run_id
    assert repo.owned("alice", run.run_id).run.status == "FAILED"
    assert request_retry(
        repo,
        Catalog(),
        owner="alice",
        active=True,
        run_id=run.run_id,
        key="recovery",
        expected_version=3,
        now=clock(),
    )[1]


def test_late_publisher_cannot_overwrite_next_attempt_backoff(database, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("app.infrastructure.program_runs.worker.now_china", clock)
    record = seed(database, clock, expired=False)
    sessions = sessionmaker(database)

    def publish(run_id, queue):
        execute_run(
            sessions,
            run_id,
            Executor(
                {
                    "error": "execution_timeout",
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
            ),
            worker="fast-worker",
        )

    relay(sessions, publish)
    pending = get(database, record.run.run_id)
    assert pending.run.current_attempt.number == 2 and pending.dispatch_status == "pending"
    with sessions() as db:
        row = db.get(ProgramRunRecord, record.run.run_id)
        assert row.published_at is None
        due = row.delivery_due_at
        if due.tzinfo is None:
            due = due.replace(tzinfo=clock.value.tzinfo)
        assert due == pending.run.current_attempt.retry_not_before
    clock.advance(6)
    assert relay(sessions, lambda *args: None) == 1


def test_unsafe_receipt_at_worker_entry_never_calls_algorithm(database):
    clock = Clock()
    record = seed(database, clock, True, expired=False)
    executor = Executor()
    execute_run(
        sessionmaker(database),
        record.run.run_id,
        executor,
        worker="test",
        results=Results(error=ResultUnavailable("凭据不一致")),
    )
    failed = get(database, record.run.run_id)
    assert executor.calls == 0 and failed.run.failures[-1].code == "artifact_invalid"
    assert failed.run.status == "FAILED"


@pytest.mark.parametrize("mode", ["mismatch", "missing_receipt", "missing_reference", "malformed"])
def test_managed_recovery_rejects_unsafe_receipts_before_reader(
    database, tmp_path, monkeypatch, mode
):
    import json

    from app.infrastructure.program_runs.results import ManagedResults

    record = seed(database, Clock(), True, expired=False)
    store = ManagedResults(tmp_path)
    directory = store.directory(record, create=True)
    receipt = {"run_id": record.run.run_id, "request_hash": record.request_hash, "reference": REF}
    if mode == "missing_reference":
        record = replace(record, result_reference=REF)
    elif mode == "missing_receipt":
        (directory / "store" / "orphan.json").write_text("{}")
    else:
        if mode == "mismatch":
            receipt["request_hash"] = "0" * 64
        (directory / "receipt.json").write_text(
            "[]" if mode == "malformed" else json.dumps(receipt)
        )
    monkeypatch.setattr(
        store, "_read", lambda *args, **kwargs: pytest.fail("不安全凭据不能进入 reader")
    )
    with pytest.raises(ResultUnavailable):
        store.recover(record, lambda: None)


def test_managed_recovery_distinguishes_empty_store_and_valid_receipt(
    database, tmp_path, monkeypatch
):
    import json

    from app.infrastructure.program_runs.results import ManagedResults

    record = seed(database, Clock(), True, expired=False)
    store = ManagedResults(tmp_path)
    assert store.recover(record, lambda: None) is None
    directory = store.directory(record, create=True)
    assert store.recover(record, lambda: None) is None
    (directory / "receipt.json").write_text(
        json.dumps(
            {
                "run_id": record.run.run_id,
                "request_hash": record.request_hash,
                "reference": REF,
            }
        )
    )
    value = Executor().response["result"]

    def read(candidate, *, max_bytes, pulse):
        assert candidate.result_reference == REF and max_bytes == 32768
        pulse()
        return value

    monkeypatch.setattr(store, "_read", read)
    assert store.recover(record, lambda: None) == (REF, value)


def test_persistent_retry_requires_configured_storage(database, monkeypatch):
    from app.core.config import get_settings

    record = seed(database, Clock(), True, expired=False)
    monkeypatch.setattr(get_settings(), "program_run_result_root", None)
    url = f"/api/v1/program-runs/{record.run.run_id}"
    with client_for(database) as client:
        cancelled = client.post(
            url + "/cancel",
            json={
                "request_id": "cancel",
                "reason": "停止",
                "expected_version": 1,
            },
        ).json()
        assert (
            client.post(
                url + "/retry",
                json={
                    "expected_version": cancelled["run"]["lock_version"],
                },
                headers={"Idempotency-Key": "no-storage"},
            ).status_code
            == 503
        )
        assert client.get(url).json()["run"] == cancelled["run"]


def test_projection_http_permissions_and_invalid_reference_preserve_terminal(database, monkeypatch):
    from app.infrastructure.program_runs.results import ManagedResults

    record = seed(database, Clock(), True, expired=False)
    sessions = sessionmaker(database)
    execute_run(sessions, record.run.run_id, Executor(), worker="test", results=Results())
    original = get(database, record.run.run_id)
    url = f"/api/v1/program-runs/{record.run.run_id}/restore-result"
    body = {"expected_version": original.run.lock_version}
    reads = []

    def broken_read(self, candidate, *, max_bytes):
        reads.append(candidate)
        raise ResultUnavailable("制品失效")

    monkeypatch.setattr(ManagedResults, "read", broken_read)
    with client_for(database, "bob") as client:
        assert client.post(url, json=body).status_code == 404
    with client_for(database, active=False) as client:
        assert client.post(url, json=body).status_code == 403
    with client_for(database) as client:
        assert client.post(url, json={"expected_version": 99}).status_code == 409
        assert not reads
        assert client.post(url, json=body).status_code == 410
        assert len(reads) == 1
    assert get(database, record.run.run_id) == original
