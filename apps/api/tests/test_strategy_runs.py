"""策略复用原 ProgramRun 生命周期，并区分技术失败、宿主失败与结果权限。"""

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_applications import StrategyApplications
from app.application.strategy_versions import StrategyVersions
from app.core.config import get_settings
from app.domain.strategy_runs import NATIVE_CONTRACT, strategy_result_view
from app.domain.strategy_versions import StrategyPackageError
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.strategy import require_strategy_access
from app.infrastructure.program_runs.worker import execute_run, relay
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from tests.test_strategy_applications import application_case as application_case

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/strategy-applications"
FIXTURE = Path(__file__).parent / "fixtures/wealth_os/strategy_package"


def digest(char):
    return "sha256:" + char * 64


@pytest.fixture
def runtime_case(database, application_case, tmp_path, monkeypatch):
    client, actor, packages, gateway, configs, plan = application_case
    settings = get_settings()
    monkeypatch.setattr(settings, "program_run_dispatch_enabled", True)
    monkeypatch.setattr(settings, "program_run_result_root", tmp_path / "results")

    def applications(db, owner):
        roles = frozenset({"researcher"})
        return StrategyApplications(
            db,
            StrategyVersions(db, packages, owner=owner, roles=roles),
            configs,
            gateway,
            CatalogPrincipal(f"user:{owner}", roles),
        )

    monkeypatch.setattr(
        "app.infrastructure.program_runs.strategy.strategy_service_for_owner", applications
    )
    actor()
    preview = client.post(PATH + "/preflight", json=plan).json()
    response = client.post(
        PATH, json={"plan": plan, "expected_snapshot_hash": preview["snapshot_hash"]}
    )
    assert response.status_code == 200, response.json()
    application = response.json()
    endpoint = f"{PATH}/{application['id']}/runs"
    return client, actor, configs, application, endpoint


def native_result(saved, *, failed=False):
    snapshot = saved["snapshot"]
    implementation = snapshot["receipt"]["reference"]["implementation_hash"]
    dataset = snapshot["datasets"]["market"]
    timestamp = snapshot["logical_time"]
    native = {
        "schema_version": NATIVE_CONTRACT,
        "status": "failed" if failed else "succeeded",
        "run_id": digest("1"),
        "record_hash": digest("2"),
        "decision_hash": None if failed else digest("3"),
        "strategy_hash": implementation,
        "logical_time": timestamp,
        "fingerprint": {"input_bindings_hash": digest("4"), "environment_hash": digest("5")},
        "observed_elapsed_seconds": 0.001,
        "steps": [],
        "failure": {
            "code": "strategy_execution_failed",
            "stage": "strategy_call",
            "message": "原异常只放在原生制品",
            "error_type": "ValueError",
        }
        if failed
        else None,
        "signals": []
        if failed
        else [
            {
                "signal_id": digest("6"),
                "decision_index": 0,
                "run_id": digest("1"),
                "strategy_hash": implementation,
                "dataset_inputs": {dataset["name"]: dataset["dataset_id"]},
                "portfolio_hash": snapshot["portfolio"]["view_hash"],
                "generated_at": timestamp,
                "effective_at": timestamp,
                "decision": {
                    "kind": "target_weights",
                    "reason": "固定目标",
                    "values": {"600000.SH": "0.35"},
                },
            }
        ],
    }
    return native


def dispatch(client, endpoint, application, request_id):
    return client.post(
        endpoint,
        headers={"Idempotency-Key": request_id},
        json={"expected_snapshot_hash": application["snapshot_hash"]},
    )


def test_strategy_dispatch_idempotency_revocation_and_recovery(database, runtime_case):
    client, actor, configs, application, endpoint = runtime_case
    assert client.post(endpoint, json={}).status_code == 422
    assert (
        dispatch(client, endpoint, {**application, "snapshot_hash": digest("0")}, "bad").status_code
        == 409
    )
    first = dispatch(client, endpoint, application, "run-1")
    assert first.status_code == 202, first.json()
    run_id = first.json()["run_id"]
    assert dispatch(client, endpoint, application, "run-1").json() == {
        **first.json(),
        "reused": True,
    }
    assert [row["run_id"] for row in client.get(endpoint).json()["items"]] == [run_id]
    actor("bob")
    assert client.get(endpoint).status_code == 404
    assert dispatch(client, endpoint, application, "cross").status_code == 404
    actor("alice", "viewer")
    assert dispatch(client, endpoint, application, "readonly").status_code == 403
    actor()

    def sessions():
        return Session(database)

    messages = []
    assert relay(sessions, lambda run, queue: messages.append(run)) == 1
    assert messages == [run_id]
    good = native_result(application)

    class Executor:
        calls = 0

        def execute(self, record, pulse):
            self.calls += 1
            return {"result": good, "isolation": {"exit_confirmed": True, "reclaimed": True}}

    class Store:
        def save(self, record, value, pulse):
            assert value is good
            return {"kind": "strategy_run_result", "artifact_hash": digest("7")}

        def recover(self, record, pulse):
            return None

    runner = Executor()
    with sessions() as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.domain_run_ref == application["id"]
        validate_record_response({"result": good}, record)
        forged = {**good, "signals": [{**good["signals"][0], "dataset_inputs": {}}]}
        with pytest.raises(ValueError, match="信号身份"):
            validate_record_response({"result": forged}, record)
    execute_run(sessions, run_id, runner, worker="existing", results=Store())
    execute_run(sessions, run_id, runner, worker="duplicate", results=Store())
    assert runner.calls == 1
    with sessions() as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.status == "SUCCEEDED"
        assert record.result_projection == strategy_result_view(good)
        assert record.result_projection["signals"][0]["targets"] == {"600000.SH": "0.35"}
        configs.drifted = True
        require_strategy_access(db, record, execute=False)
        with pytest.raises(ValueError, match="固定来源"):
            require_strategy_access(db, record, execute=True)
        configs.drifted = False

    blocked = dispatch(client, endpoint, application, "run-2").json()["run_id"]
    configs.revoked = True
    assert relay(sessions, lambda run, queue: pytest.fail("授权撤销后不得派发")) == 0
    with sessions() as db:
        removed = SqlExecutionRepository(db).get(blocked)
        assert removed.run.status == "FAILED"
        assert removed.run.failures[-1].code == "source_unavailable"
        with pytest.raises(ValueError, match="固定来源"):
            require_strategy_access(db, SqlExecutionRepository(db).get(run_id), execute=False)


def test_runner_failure_has_native_artifact_without_leaking_exception(database, runtime_case):
    client, _, _, application, endpoint = runtime_case
    run_id = dispatch(client, endpoint, application, "failed-run").json()["run_id"]
    value = native_result(application, failed=True)

    def sessions():
        return Session(database)

    class Executor:
        def execute(self, record, pulse):
            return {"result": value}

    class Store:
        def save(self, record, native, pulse):
            assert native["failure"]["message"]
            return {"kind": "strategy_run_result"}

        def recover(self, record, pulse):
            return None

    execute_run(sessions, run_id, Executor(), worker="existing", results=Store())
    with sessions() as db:
        record = SqlExecutionRepository(db).get(run_id)
        assert record.run.status == "SUCCEEDED"
        assert record.result_reference["kind"] == "strategy_run_result"
        assert record.result_projection["technical_status"] == "failed"
        assert record.result_projection["failure"] == {
            "code": "strategy_execution_failed",
            "stage": "strategy_call",
        }
        assert record.result_projection["signals"] == []


def test_runtime_binding_allows_platform_identity_only(tmp_path, monkeypatch):
    gateway = WealthQuantGateway()
    packages = StrategyPackages(tmp_path.resolve() / "installed")
    receipt = packages.install(gateway, FIXTURE / "manifest.json", FIXTURE / "strategy.py")
    different = receipt.reference.model_copy(
        update={"identity_hash": digest("a"), "reference_hash": digest("b")}
    )

    def bind(*args):
        return receipt.model_copy(update={"reference": different})

    monkeypatch.setattr("app.infrastructure.strategy_packages._bind", bind)
    with pytest.raises(StrategyPackageError), packages.load(gateway, receipt):
        pytest.fail("管理员复验须保持完整逻辑引用")
    with packages.load(gateway, receipt, rebind_runtime=True) as entry:
        assert entry.__name__ == "decide"
    different = different.model_copy(update={"implementation_hash": digest("0")})
    with pytest.raises(StrategyPackageError), packages.load(gateway, receipt, rebind_runtime=True):
        pytest.fail("隔离加载必须拒绝实现漂移")
    with packages.stage(receipt) as mount:
        assert not mount.stat().st_mode & 0o022
        assert len(list(mount.iterdir())) == 1
    assert not mount.exists()
