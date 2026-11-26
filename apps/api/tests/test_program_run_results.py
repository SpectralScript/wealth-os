"""长期结果的权限、容量和原子接收，不依赖第二套执行事实。"""

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.application.program_runs import submit_execution
from app.core.config import get_settings
from app.core.time import now_china
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
)
from app.infrastructure.program_runs.worker import execute_run
from app.models import AuditLog
from tests.test_program_run_execution import client_for, command, payload
from tests.test_program_run_worker import Executor

pytest_plugins = ["tests.test_program_run_execution"]
REF = {
    "artifact_hash": "sha256:" + "a" * 64,
    "manifest_hash": "sha256:" + "b" * 64,
    "kind": "risk_report",
    "media_type": "application/json",
    "byte_count": 512,
    "locator": "file:private",
}


def create(engine, persist=True):
    with Session(engine) as db:
        record, _ = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=replace(command(), persist_result=persist),
            now=now_china(),
            queue="research",
        )
        return record


class Store:
    def recover(self, record, pulse):
        return None

    def save(self, record, result, pulse):
        pulse()
        return REF


def test_persistence_policy_is_immutable_idempotency_input(database, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "program_run_result_root", tmp_path)
    with client_for(database) as client:
        value = {**payload(), "persist_result": True}
        first = client.post("/api/v1/program-runs", json=value, headers={"Idempotency-Key": "save"})
        assert first.status_code == 202, first.text
        assert first.json()["persist_result"] is True
        assert (
            client.post(
                "/api/v1/program-runs", json=value, headers={"Idempotency-Key": "save"}
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/program-runs",
                json={**value, "persist_result": False},
                headers={"Idempotency-Key": "save"},
            ).status_code
            == 409
        )


def test_result_owner_budget_and_projection_contract(database, monkeypatch):
    record = create(database)
    execute_run(
        sessionmaker(database), record.run.run_id, Executor(), worker="test", results=Store()
    )
    reads = []

    def read(self, value, *, max_bytes):
        reads.append(value)
        if max_bytes < 512:
            raise ResultTooLarge("读取预算不足")
        return Executor().response["result"]

    monkeypatch.setattr(ManagedResults, "read", read)
    url = f"/api/v1/program-runs/{record.run.run_id}/result"
    with client_for(database, "bob") as client:
        assert client.get(url).status_code == 404
    with client_for(database, active=False) as client:
        assert client.get(url).status_code == 403
    assert not reads
    with client_for(database) as client:
        assert client.get(url + "?max_bytes=1").status_code == 413
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "private, no-store"
        assert "locator" not in response.json()["reference"]
        assert response.json()["result"] == Executor().response["result"]


def test_save_failure_cannot_produce_success(database):
    record = create(database)

    class Broken(Store):
        def save(self, *args):
            raise ResultUnavailable("存储失效")

    execute_run(
        sessionmaker(database), record.run.run_id, Executor(), worker="test", results=Broken()
    )
    with Session(database) as db:
        saved = SqlExecutionRepository(db).get(record.run.run_id)
        assert saved.run.status == "FAILED"
        assert saved.result_reference is None and saved.result_projection is None


def test_cancel_during_save_preserves_exit_receipt(database):
    record = create(database)

    class Cancelled(Store):
        def save(self, record, result, pulse):
            with client_for(database) as client:
                run = client.get(f"/api/v1/program-runs/{record.run.run_id}").json()["run"]
                response = client.post(
                    f"/api/v1/program-runs/{record.run.run_id}/cancel",
                    json={
                        "request_id": "io-cancel",
                        "reason": "停止保存",
                        "expected_version": run["lock_version"],
                    },
                )
                assert response.status_code == 200
            raise ResultUnavailable(
                "I/O 已取消", isolation={"exit_confirmed": True, "reclaimed": True}
            )

    execute_run(
        sessionmaker(database), record.run.run_id, Executor(), worker="test", results=Cancelled()
    )
    with Session(database) as db:
        assert SqlExecutionRepository(db).get(record.run.run_id).run.status == "CANCELLED"


def test_reference_success_and_audit_rollback_together(database):
    record = create(database)

    def broken(mapper, connection, target):
        if target.action == "program_run.received":
            raise RuntimeError("审计失败")

    event.listen(AuditLog, "before_insert", broken)
    try:
        with pytest.raises(RuntimeError):
            execute_run(
                sessionmaker(database),
                record.run.run_id,
                Executor(),
                worker="test",
                results=Store(),
            )
    finally:
        event.remove(AuditLog, "before_insert", broken)
    with Session(database) as db:
        saved = SqlExecutionRepository(db).get(record.run.run_id)
        assert saved.run.status == "RUNNING" and saved.result_reference is None


def test_preflight_rejects_symlink_oversize_and_special_files(tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    link = store / "link"
    link.symlink_to(tmp_path)
    with pytest.raises(ResultUnavailable):
        ManagedResults.preflight(store)
    link.unlink()
    large = store / "large"
    large.write_bytes(b"x" * 32769)
    with pytest.raises(ResultTooLarge):
        ManagedResults.preflight(store)
    large.unlink()
    fifo = store / "fifo"
    os.mkfifo(fifo)
    with pytest.raises(ResultUnavailable):
        ManagedResults.preflight(store)
    with pytest.raises(ResultUnavailable):
        ManagedResults.receipt_check(fifo)


def test_capacity_admission_is_atomic(database, tmp_path):
    record = create(database)
    root = tmp_path / "results"
    root.mkdir(mode=0o700)
    for _ in range(255):
        (root / str(uuid4())).mkdir()
    records = [replace(record, run=replace(record.run, run_id=str(uuid4()))) for _ in range(2)]

    def admit(value):
        try:
            ManagedResults(root).directory(value, create=True)
            return True
        except ResultUnavailable:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(admit, records)) == [False, True]
    assert len([p for p in root.iterdir() if p.is_dir()]) == 256


def test_missing_reference_and_tampered_receipt_are_unavailable(database, tmp_path):
    record = create(database)
    with pytest.raises(ResultUnavailable):
        ManagedResults(tmp_path).read(record, max_bytes=32768)
    store = ManagedResults(tmp_path)
    directory = store.directory(record, create=True)
    (directory / "receipt.json").write_text("{}")
    with pytest.raises(ResultUnavailable):
        store.read(replace(record, result_reference=REF), max_bytes=32768)


@pytest.mark.parametrize("kind", ["dependency", "identity", "artifact"])
def test_public_reader_keeps_environment_failure_distinct_from_lost_artifacts(
    database, tmp_path, monkeypatch, kind
):
    import json

    from app.application.quant_gateway import (
        QuantGatewayArtifactError,
        QuantGatewayDependencyError,
        QuantGatewayIncompatibleError,
    )
    from app.infrastructure.program_runs.isolation import IsolationUnavailable

    record = replace(create(database), result_reference=REF)
    store = ManagedResults(tmp_path / "results")
    directory = store.directory(record, create=True)
    (directory / "receipt.json").write_text(
        json.dumps(
            {"run_id": record.run.run_id, "request_hash": record.request_hash, "reference": REF}
        )
    )
    failure = {
        "dependency": QuantGatewayDependencyError,
        "identity": QuantGatewayIncompatibleError,
        "artifact": QuantGatewayArtifactError,
    }[kind]

    class Gateway:
        def read_risk_result(self, *args, **kwargs):
            raise failure("内部路径不得展示")

    monkeypatch.setattr(
        "app.infrastructure.wealth_quant.dependencies.get_quant_gateway", lambda: Gateway()
    )
    expected = ResultUnavailable if kind == "artifact" else IsolationUnavailable
    with pytest.raises(expected) as error:
        store.read(record, max_bytes=32768)
    assert "内部路径" not in str(error.value)
