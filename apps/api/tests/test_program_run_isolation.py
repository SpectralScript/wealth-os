"""取消权限、取消与退出分离，以及隔离失效时的保守接收。"""

from datetime import timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.application.program_run_worker import claim
from app.core.time import now_china
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run, reap_expired
from tests.test_program_run_execution import client_for
from tests.test_program_run_worker import Executor, create

pytest_plugins = ["tests.test_program_run_execution"]


def cancel_body(version=1):
    return {"request_id": "cancel-1", "reason": "不再需要本次计算", "expected_version": version}


def test_queued_cancel_authority_idempotency_and_no_execution(database):
    run_id = create(database)
    with client_for(database, "bob") as client:
        assert (
            client.post(f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body()).status_code
            == 404
        )
    with client_for(database, active=False) as client:
        assert (
            client.post(f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body()).status_code
            == 403
        )
    with client_for(database) as client:
        response = client.post(f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body())
        assert response.status_code == 200, response.text
        assert response.json()["run"]["status"] == "CANCELLED"
        assert (
            client.post(f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body()).status_code
            == 200
        )
    executor = Executor()
    execute_run(sessionmaker(database), run_id, executor, worker="cancel-test")
    assert executor.calls == 0


def test_running_cancel_waits_for_confirmed_exit(database):
    run_id = create(database)
    sessions = sessionmaker(database)

    class CancellingExecutor(Executor):
        def execute(self, record, pulse):
            with client_for(database) as client:
                detail = client.get(f"/api/v1/program-runs/{run_id}").json()
                version = detail["run"]["lock_version"]
                response = client.post(
                    f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body(version)
                )
                assert response.status_code == 200, response.text
                assert response.json()["run"]["status"] == "RUNNING"
                assert response.json()["run"]["finished_at"] is None
            return {
                "error": "execution_cancelled",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }

    execute_run(sessions, run_id, CancellingExecutor(), worker="cancel-test")
    with sessions() as db:
        run = SqlExecutionRepository(db).get(run_id).run
        assert run.status == "CANCELLED"
        assert run.finished_at >= run.cancel_request.requested_at


def test_no_exit_confirmation_does_not_complete_running_cancel(database):
    run_id = create(database)
    sessions = sessionmaker(database)
    with sessions() as db:
        record = claim(SqlExecutionRepository(db), run_id, "token", "worker", now_china())
    with client_for(database) as client:
        assert (
            client.post(
                f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body(record.run.lock_version)
            ).status_code
            == 200
        )
    from unittest.mock import patch

    with patch(
        "app.infrastructure.program_runs.worker.now_china",
        return_value=now_china() + timedelta(seconds=40),
    ):
        assert reap_expired(sessions, cleanup=lambda _: False) == 0
        with sessions() as db:
            assert SqlExecutionRepository(db).get(run_id).run.status == "RUNNING"
        assert reap_expired(sessions, cleanup=lambda _: True) == 1
    with sessions() as db:
        assert SqlExecutionRepository(db).get(run_id).run.status == "CANCELLED"


def test_isolation_control_failure_does_not_claim_exit(database):
    run_id = create(database)

    class BrokenExecutor(Executor):
        def execute(self, record, pulse):
            raise IsolationUnavailable("无法确认退出")

    execute_run(sessionmaker(database), run_id, BrokenExecutor(), worker="test")
    with Session(database) as db:
        assert SqlExecutionRepository(db).get(run_id).run.status == "RUNNING"


def test_stale_cancel_is_rejected(database):
    run_id = create(database)
    with client_for(database) as client:
        assert (
            client.post(f"/api/v1/program-runs/{run_id}/cancel", json=cancel_body(99)).status_code
            == 409
        )


def test_reaper_does_not_kill_lease_renewed_after_scan(database, monkeypatch):
    from app.application.program_run_worker import heartbeat

    run_id = create(database)
    sessions = sessionmaker(database)
    now = now_china()
    with sessions() as db:
        claim(SqlExecutionRepository(db), run_id, "token", "worker", now)
    original = SqlExecutionRepository.get
    renewed = False

    def racing_get(self, identifier):
        nonlocal renewed
        record = original(self, identifier)
        if not renewed:
            renewed = True
            with sessions() as db:
                heartbeat(SqlExecutionRepository(db), run_id, "token", now + timedelta(seconds=29))
        return record

    monkeypatch.setattr(SqlExecutionRepository, "get", racing_get)
    monkeypatch.setattr(
        "app.infrastructure.program_runs.worker.now_china", lambda: now + timedelta(seconds=31)
    )
    killed = []
    assert reap_expired(sessions, cleanup=lambda identifier: killed.append(identifier) or True) == 0
    assert killed == []


def test源码沙箱只挂入源文件及身份而非凭证和运行数据(tmp_path, monkeypatch):
    from app.infrastructure.program_runs import isolation

    quant = tmp_path / "quant"
    (quant / "src").mkdir(parents=True)
    (quant / ".git/refs/heads/codex").mkdir(parents=True)
    (quant / ".git/HEAD").write_text("ref: refs/heads/codex/fixed-input\n")
    (quant / ".git/refs/heads/codex/fixed-input").write_text("a" * 40 + "\n")
    (quant / "pyproject.toml").write_text("[project]\n")
    (quant / ".env").write_text("synthetic-private=not-for-sandbox\n")
    (quant / "var").mkdir()
    monkeypatch.setattr(isolation, "source_root", lambda: quant)
    mounts = isolation.DockerSandbox().source_mounts()
    destinations = {value.split("dst=")[1].removesuffix(",readonly") for value in mounts[1::2]}
    assert destinations == {
        "/wealth-quant/src",
        "/wealth-quant/pyproject.toml",
        "/wealth-quant/.git/HEAD",
        "/wealth-quant/.git/refs/heads/codex/fixed-input",
    }
    assert all(value.endswith(",readonly") for value in mounts[1::2])


def test就绪验证沙箱只读挂载固定Dataset且没有来源输入(tmp_path, monkeypatch):
    import subprocess

    from app.infrastructure.program_runs.isolation import DockerSandbox

    calls = []
    sandbox = DockerSandbox(dataset_workspace=tmp_path, dataset_key="a" * 64, dataset_readonly=True)
    monkeypatch.setattr(sandbox, "source_mounts", lambda: [])

    def docker(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "container-test\n", "")

    monkeypatch.setattr(sandbox, "docker", docker)
    assert sandbox.create("run-test") == "container-test"
    args = calls[0]
    assert f"type=bind,src={tmp_path},dst=/data-root/datasets/{'a' * 64},readonly" in args
    assert not any("/data-root/preparations/" in str(value) for value in args)
    assert args[args.index("--network") + 1] == "none"
    assert "--read-only" in args
