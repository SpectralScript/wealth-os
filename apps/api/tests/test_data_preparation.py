"""S03：公共离线准备、冻结计划恢复、平台 Worker 与授权回读。"""

import json
import shutil
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.api.dependencies.data_platform import get_fixed_data_browser
from app.api.v1.auth import get_current_user
from app.api.v1.data_platform import router as data_router
from app.api.v1.program_runs import router
from app.application.fixed_data import FixedDataBrowser
from app.application.program_runs import submit_execution
from app.application.quant_gateway import (
    QuantDataPreparationRequest,
    QuantGatewayArtifactError,
    QuantGatewayInputError,
)
from app.core.time import now_china
from app.db.session import get_db
from app.domain.data_preparation import DataPreparationSubmission, freeze_preparation_input
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run, reap_expired
from app.infrastructure.wealth_quant.data_preparation import _validate_fixed_benchmark, preflight
from app.infrastructure.wealth_quant.data_preparation_fixture import create_data_preparation_fixture
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import AuditLog, Role, User
from app.models.fixed_data import FixedDataAccessReference
from app.models.source_control import SourceControlConnection

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def prepared(database, tmp_path):
    sessions = sessionmaker(database, expire_on_commit=False)
    with sessions() as db:
        admin = Role(code="admin", name="管理员")
        viewer = Role(code="viewer", name="只读")
        db.get(User, "alice").roles = [admin]
        db.get(User, "bob").roles = [viewer]
        db.add(
            SourceControlConnection(
                id="fixture-source",
                connector_code="tushare",
                connector_revision=1,
                source_key="tushare",
                name="合成归档验收",
                environment="test",
                credential_ref="vault://test/never-resolve",
                enabled=True,
                created_by="user:alice",
                updated_by="user:alice",
            )
        )
        db.commit()
    profile = next(
        e for e in FixedEnvironmentCatalog().entries() if e["operation"] == "data.prepare"
    )
    inputs = freeze_preparation_input(
        source_id="fixture-source",
        source_revision=1,
        symbols=("000001.SZ", "600000.SH"),
        start=date(2026, 9, 1),
        end=date(2026, 9, 4),
        shared=False,
        execution_environment_id=profile["execution_environment_id"],
    )
    root = tmp_path / "quant"
    ids = create_data_preparation_fixture(root, inputs)
    gateway = WealthQuantGateway(runtime_root=root)
    return sessions, root, inputs, profile, gateway, ids


def client(prepared, owner="alice"):
    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.include_router(data_router, prefix="/api/v1")

    def db_session():
        with sessions() as db:
            yield db

    def current_user():
        with sessions() as db:
            return db.get(User, owner)

    app.dependency_overrides[get_db] = db_session
    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_fixed_data_browser] = lambda: FixedDataBrowser(
        sessions, gateway, "s03-test-signing"
    )
    return TestClient(app)


def submit(prepared, key="prepare-1", **changes):
    sessions, _root, inputs, profile, _gateway, _ids = prepared
    values = json.loads(inputs)
    values.update(changes)
    if changes:
        values = json.loads(
            freeze_preparation_input(
                source_id=values["source_id"],
                source_revision=values["source_revision"],
                symbols=tuple(values["symbols"]),
                start=date.fromisoformat(values["start"]),
                end=date.fromisoformat(values["end"]),
                shared=values["shared"],
                execution_environment_id=values["execution_environment_id"],
            )
        )
    from app.domain.execution_identity import canonical

    with sessions() as db:
        record, _ = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=DataPreparationSubmission(canonical(values), profile["profile_id"], key),
            now=now_china(),
            queue="research",
        )
    return record


class PublicExecutor:
    def __init__(self, gateway):
        self.gateway = gateway
        self.calls = 0

    def execute(self, record, pulse):
        self.calls += 1
        pulse()
        return {
            "result": dict(
                self.gateway.prepare_data(QuantDataPreparationRequest(record.input_json))
            ),
            "isolation": {"exit_confirmed": True, "reclaimed": True},
        }


def test固定指数行情授权必须来自已发布Dataset中实际消费指数的因子(prepared):
    from wealth_quant.data import DataVersionId

    _sessions, _root, serialized, _profile, _gateway, ids = prepared
    scope = json.loads(serialized)
    plans = {"daily_prices": ids["plan_id"], "trading_calendar": "sha256:" + "a" * 64}
    index_version_id = "sha256:" + "b" * 64
    arguments = {
        "source_id": scope["source_id"],
        "source_revision": scope["source_revision"],
        "symbols": tuple(scope["symbols"]),
        "start": date.fromisoformat(scope["start"]),
        "end": date.fromisoformat(scope["end"]),
        "shared": False,
        "execution_environment_id": scope["execution_environment_id"],
        "plan_ids": plans,
        "fixed_versions": {"index_prices": index_version_id},
    }
    # 固定历史只允许单股，基准来自 Dataset 的计算参数。
    arguments["symbols"] = ("000001.SZ",)
    with pytest.raises(ValueError, match="须绑定已明确基准"):
        freeze_preparation_input(**arguments, observation_profile="history")
    fixed_id = "sha256:" + "c" * 64
    frozen = freeze_preparation_input(
        **arguments, observation_profile="history", fixed_dataset_id=fixed_id
    )
    assert json.loads(frozen)["fixed_dataset_id"] == fixed_id
    result = SimpleNamespace(
        version_id="factor-version",
        upstream_versions={"input_0": DataVersionId(index_version_id)},
        recipe=SimpleNamespace(
            parameters={"provenance": {"calculation": {"benchmark": "000300.SH"}}}
        ),
    )
    component = SimpleNamespace(
        kind="features",
        parameters={"benchmark": "000300.SH"},
        provenance={"standard_input_assets": ("daily_prices", "index_prices")},
        version_ids=(result.version_id,),
    )
    dataset = SimpleNamespace(manifest=SimpleNamespace(components=(component,), versions=(result,)))
    _validate_fixed_benchmark(dataset, index_version_id, {"000300.SH"})
    with pytest.raises(QuantGatewayInputError, match="实际使用的基准"):
        _validate_fixed_benchmark(dataset, index_version_id, {"000300.SH", "399001.SZ"})
    with pytest.raises(QuantGatewayInputError, match="与因子计算记录不同"):
        _validate_fixed_benchmark(dataset, fixed_id, {"000300.SH"})
    with pytest.raises(QuantGatewayInputError, match="绑定已有 Dataset"):
        _validate_fixed_benchmark(None, index_version_id, {"000300.SH"})
    component.parameters.clear()
    with pytest.raises(QuantGatewayInputError, match="须记录明确基准"):
        _validate_fixed_benchmark(dataset, index_version_id, {"000300.SH"})


def test公共准备无凭证并冻结计划后可恢复发布(prepared, monkeypatch, tmp_path):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.providers.tushare import TushareConfig
    from wealth_quant.workspace.data import WorkspaceData
    from wealth_quant.workspace.raw import WorkspaceRawData

    _sessions, root, inputs, _profile, gateway, ids = prepared
    current = json.loads(inputs)
    independent = tmp_path / "independent-preparation"
    shutil.copytree(ids["root"], independent)
    monkeypatch.setattr(
        TushareConfig, "resolve", Mock(side_effect=AssertionError("离线不得读取凭证"))
    )
    original = WorkspaceData.publish_raw_plan
    monkeypatch.setattr(
        WorkspaceData, "publish_raw_plan", Mock(side_effect=RuntimeError("模拟发布前中断"))
    )
    with pytest.raises(QuantGatewayArtifactError):
        gateway.prepare_data(QuantDataPreparationRequest(inputs))
    assert (Path(ids["root"]) / "preparation-plan.json").is_file()
    monkeypatch.setattr(WorkspaceData, "publish_raw_plan", original)
    monkeypatch.setattr(
        WorkspaceRawData, "prepare", Mock(side_effect=AssertionError("恢复禁止重新选择归档"))
    )
    first = dict(gateway.prepare_data(QuantDataPreparationRequest(inputs)))
    second = dict(gateway.prepare_data(QuantDataPreparationRequest(inputs)))
    assert first == second and first["plan_id"] == ids["plan_id"]
    expected = json.loads(
        (Path(__file__).parent / "fixtures/wealth_os/data_preparation/expected.json").read_text()
    )
    # 历史黄金保留原源码身份；本机的标准版本由相同计划在当前源码单独发布后验真。
    identity = current["execution_environment_id"]
    with open_workspace(
        WorkspaceConfig(
            root=independent,
            raw_maximum_age=None,
            environment={"execution_environment_id": identity},
        )
    ) as workspace:
        direct = workspace.data.publish_raw_plan(workspace.raw.read_plan(ids["plan_id"]))
    assert first == {
        **expected["result"],
        "workspace_key": current["workspace_key"],
        "source_identity": identity,
        "version_id": str(direct.version.version_id),
    }
    if identity == expected["result"]["source_identity"]:
        assert first == expected["result"]
    assert first["history_mode"] == "current_restated" and first["physical_rows"] == 6
    detail = gateway.describe_data_version(first["version_id"], workspace_key=ids["workspace_key"])
    assert detail.data_name == "daily_prices" and detail.source_names == ("tushare",)
    with pytest.raises(QuantGatewayArtifactError):
        gateway.describe_data_version(first["version_id"])
    preflight(root / "preparations" / ids["workspace_key"])


def test真实公共结果由同一Worker登记并按权限回读(prepared):
    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    record = submit(prepared)
    executor = PublicExecutor(gateway)
    execute_run(sessions, record.run.run_id, executor, worker="s03-test")
    execute_run(sessions, record.run.run_id, executor, worker="duplicate")
    assert executor.calls == 1
    with client(prepared) as http:
        detail = http.get(f"/api/v1/program-runs/{record.run.run_id}").json()
        assert detail["run"]["status"] == "SUCCEEDED"
        assert detail["operation"] == "data.prepare"
        reference = detail["result_projection"]["reference_id"]
        version = http.get(f"/api/v1/data/versions/{reference}")
        assert version.status_code == 200, version.text
        assert version.json()["data_name"] == "daily_prices"
        preview = http.post(
            f"/api/v1/data/versions/{reference}/preview",
            json={
                "range_field": "trade_date",
                "range_start": "2026-09-01",
                "range_end": "2026-09-04",
                "columns": ["symbol", "close", "volume"],
            },
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["total_rows"] == 6
        assert preview.json()["rows"][0]["volume"] == 200
    with client(prepared, "bob") as http:
        assert http.get(f"/api/v1/data/versions/{reference}").status_code == 404
        assert http.get(f"/api/v1/program-runs/{record.run.run_id}").status_code == 404
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 1
        event = db.scalar(select(AuditLog).where(AuditLog.action == "data.preparation_registered"))
        assert event.details["shared"] is False
        assert "vault" not in json.dumps(detail) and "credential" not in json.dumps(detail)


def test发布后宿主接收中断通过原计划恢复且不重复登记(prepared, monkeypatch):
    from wealth_quant.workspace.raw import WorkspaceRawData

    from app.infrastructure.program_runs import worker

    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    record = submit(prepared)
    executor = PublicExecutor(gateway)
    original = worker.register_preparation_result
    monkeypatch.setattr(
        worker, "register_preparation_result", Mock(side_effect=RuntimeError("模拟进程失联"))
    )
    with pytest.raises(RuntimeError, match="模拟进程失联"):
        execute_run(sessions, record.run.run_id, executor, worker="lost")
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 0
    monkeypatch.setattr(worker, "register_preparation_result", original)
    later = now_china() + timedelta(seconds=40)
    monkeypatch.setattr(worker, "now_china", lambda: later)
    assert reap_expired(sessions, cleanup=lambda _: True) == 1
    monkeypatch.setattr(
        WorkspaceRawData, "prepare", Mock(side_effect=AssertionError("恢复不得重新规划"))
    )
    from itertools import count

    ticks = count(1)
    monkeypatch.setattr(
        worker, "now_china", lambda: later + timedelta(seconds=6, microseconds=next(ticks))
    )
    execute_run(sessions, record.run.run_id, executor, worker="restored")
    with sessions() as db:
        received = SqlExecutionRepository(db).get(record.run.run_id)
        assert received.run.status == "SUCCEEDED" and len(received.run.attempts) == 2
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 1


def test来源变更后不调用库且失败不登记引用(prepared):
    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    record = submit(prepared)
    with sessions() as db:
        source = db.get(SourceControlConnection, "fixture-source")
        source.lock_version += 1
        db.commit()
    executor = PublicExecutor(gateway)
    execute_run(sessions, record.run.run_id, executor, worker="rejected")
    with sessions() as db:
        result = SqlExecutionRepository(db).get(record.run.run_id)
        assert (
            result.run.status == "FAILED" and result.run.failures[-1].code == "source_unavailable"
        )
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 0
    assert executor.calls == 0


@pytest.mark.parametrize("policy", ["quota_policy", "compliance_policy"])
def test未接入的来源限制不得被离线准备忽略(prepared, policy):
    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    record = submit(prepared)
    with sessions() as db:
        source = db.get(SourceControlConnection, "fixture-source")
        setattr(source, policy, {"restricted": True})
        db.commit()
    executor = PublicExecutor(gateway)
    execute_run(sessions, record.run.run_id, executor, worker="policy-rejected")
    assert executor.calls == 0
    with sessions() as db:
        assert (
            SqlExecutionRepository(db).get(record.run.run_id).run.failures[-1].code
            == "source_unavailable"
        )


def test共享结果可回读且不隐式改变已有授权(prepared):
    sessions, _root, _inputs, _profile, gateway, _ids = prepared
    shared = submit(prepared, shared=True)
    execute_run(sessions, shared.run.run_id, PublicExecutor(gateway), worker="shared")
    with client(prepared, "bob") as http:
        versions = http.get("/api/v1/data/versions?item_code=cn_a_daily_bars").json()
        assert len(versions["items"]) == 1
        assert http.get("/api/v1/data/versions/" + versions["items"][0]["id"]).status_code == 200
    conflicting = submit(prepared, key="different-intent", shared=False)
    execute_run(sessions, conflicting.run.run_id, PublicExecutor(gateway), worker="conflict")
    with sessions() as db:
        received = SqlExecutionRepository(db).get(conflicting.run.run_id)
        assert (
            received.run.status == "FAILED"
            and received.run.failures[-1].code == "data_access_conflict"
        )
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 1


@pytest.mark.parametrize(
    "code", ["data_archive_missing", "memory_limit", "resource_limit", "output_limit"]
)
def test失败和资源限制沿用运行状态且无授权结果(prepared, code):
    sessions, *_rest = prepared
    record = submit(prepared)
    execute_run(
        sessions,
        record.run.run_id,
        Mock(
            execute=Mock(
                return_value={
                    "error": code,
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
            )
        ),
        worker="limited",
    )
    with sessions() as db:
        assert SqlExecutionRepository(db).get(record.run.run_id).run.status == "FAILED"
        assert db.scalar(select(func.count()).select_from(FixedDataAccessReference)) == 0


def test排队取消可在本人控制台重试且沿用输入(prepared):
    record = submit(prepared)
    with client(prepared) as http:
        cancelled = http.post(
            f"/api/v1/program-runs/{record.run.run_id}/cancel",
            json={
                "request_id": "cancel-data",
                "reason": "停止准备",
                "expected_version": record.run.lock_version,
            },
        )
        assert cancelled.status_code == 200
        new = http.post(
            f"/api/v1/program-runs/{record.run.run_id}/retry",
            json={"expected_version": cancelled.json()["run"]["lock_version"]},
            headers={"Idempotency-Key": "retry-data"},
        )
        assert new.status_code == 202, new.text
        assert new.json()["operation"] == "data.prepare"
        assert new.json()["input_snapshot"] == json.loads(record.input_json)


@pytest.mark.parametrize(
    "field,value",
    [
        ("version_id", "latest"),
        ("workspace_key", "forged"),
        ("history_mode", "complete"),
        ("physical_rows", 63),
        ("source_identity", "sha256:" + "f" * 64),
    ],
)
def test伪造准备结果不通过宿主接收契约(prepared, field, value):
    record = submit(prepared)
    gateway = prepared[4]
    result = dict(gateway.prepare_data(QuantDataPreparationRequest(record.input_json)))
    result[field] = value
    with pytest.raises(ValueError, match="冻结请求"):
        validate_record_response({"result": result}, record)


def testHTTP仅登记且阻止越权路径凭证和超范围输入(prepared):
    _sessions, _root, _inputs, profile, gateway, _ids = prepared
    body = {
        "source_id": "fixture-source",
        "environment_profile_id": profile["profile_id"],
        "symbols": ["000001.SZ"],
        "start": "2026-09-01",
        "end": "2026-09-04",
        "shared": False,
    }
    gateway.prepare_data = Mock(side_effect=AssertionError("API 不得准备数据"))
    with client(prepared) as http:
        created = http.post(
            "/api/v1/program-runs/data-preparations",
            json=body,
            headers={"Idempotency-Key": "api-data"},
        )
        assert created.status_code == 202, created.text
        repeated = http.post(
            "/api/v1/program-runs/data-preparations",
            json=body,
            headers={"Idempotency-Key": "api-data"},
        )
        assert repeated.status_code == 200 and repeated.json()["reused"] is True
        for altered in (
            {**body, "token": "secret"},
            {**body, "workspace_key": "../../escape"},
            {**body, "end": "2026-10-04"},
            {**body, "symbols": []},
        ):
            assert (
                http.post(
                    "/api/v1/program-runs/data-preparations",
                    json=altered,
                    headers={"Idempotency-Key": "api-invalid"},
                ).status_code
                == 422
            )
    with client(prepared, "bob") as http:
        assert (
            http.get("/api/v1/program-runs/data-preparations/options").json()["can_submit"] is False
        )
        assert (
            http.post(
                "/api/v1/program-runs/data-preparations",
                json=body,
                headers={"Idempotency-Key": "forbidden"},
            ).status_code
            == 403
        )


def test受管目录拒绝符号链接及超预算文件(tmp_path):
    (tmp_path / "escape").symlink_to("/private/tmp")
    with pytest.raises(QuantGatewayArtifactError):
        preflight(tmp_path)
    (tmp_path / "escape").unlink()
    with (tmp_path / "large").open("wb") as stream:
        stream.truncate(8 * 1024 * 1024 + 1)
    with pytest.raises(QuantGatewayArtifactError, match="预算"):
        preflight(tmp_path)


def test损坏的冻结计划不会伪装为归档缺失(prepared):
    _sessions, _root, inputs, _profile, gateway, ids = prepared
    gateway.prepare_data(QuantDataPreparationRequest(inputs))
    (Path(ids["root"]) / "preparation-plan.json").write_text("{broken")
    with pytest.raises(QuantGatewayArtifactError, match="契约校验"):
        gateway.prepare_data(QuantDataPreparationRequest(inputs))
