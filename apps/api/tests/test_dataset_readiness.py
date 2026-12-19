"""S05：冻结公共质量策略、真实 Dataset 消费和失败关闭；不实现质量算法。"""

import json
import shutil
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from itertools import count
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.application.dataset_execution import DatasetExecutions
from app.application.dataset_readiness import DatasetChecks, inspection_request
from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.program_runs import submit_execution
from app.application.quant_gateway import QuantDatasetNotReadyError
from app.application.source_control_contracts import CatalogNotFoundError, CatalogPrincipal
from app.core.time import now_china
from app.domain.data_preparation import DataPreparationSubmission, freeze_preparation_input
from app.domain.execution_identity import canonical
from app.domain.input_configuration import InputConfigurationRequest
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run
from app.models import AuditLog, Role, User
from app.models.input_configuration import InputDatasetBinding
from app.models.program_run import ProgramRunRecord
from app.models.source_control import SourceControlConnection
from tests.test_data_preparation import PublicExecutor
from tests.test_fixed_dataset_execution import DatasetExecutor
from tests.test_input_configuration import ADMIN, client

pytest_plugins = ["tests.test_data_preparation"]


@pytest.fixture
def quality_inputs(prepared):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import RawDataRequest
    from wealth_quant.providers.tushare import (
        TushareProvider,
        tushare_feature_input_layouts,
        tushare_market_layouts,
    )

    sessions, root, original, profile, gateway, ids = prepared
    catalog = FixedEnvironmentCatalog()
    service = InputConfigurations(
        sessions,
        gateway,
        DatasetExecutions(sessions, catalog, "research", SqlExecutionRepository).submit,
        DatasetChecks(sessions, catalog, "research", SqlExecutionRepository).submit,
    )

    def prepare(*, missing=False, key="quality-good"):
        class Token:
            def resolve(self):
                return "synthetic-only"

        class Transport:
            def call(self, endpoint, parameters, **_kwargs):
                first = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
                last = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
                rows = []
                for i in range((last - first).days + 1):
                    day = first + timedelta(days=i)
                    if endpoint == "trade_cal":
                        rows.append(
                            {
                                "exchange": "SSE",
                                "cal_date": day.strftime("%Y%m%d"),
                                "is_open": 1,
                                "pretrade_date": None,
                            }
                        )
                    elif endpoint == "daily_basic":
                        rows.append(
                            {
                                "ts_code": parameters["ts_code"],
                                "trade_date": day.strftime("%Y%m%d"),
                                "pb": None if missing and i == 0 else 2.0,
                            }
                        )
                    else:
                        raise AssertionError("本样本只采集合成日历与指标")
                table = pa.Table.from_pylist(rows)
                if endpoint == "daily_basic":
                    table = table.set_column(
                        table.schema.get_field_index("pb"),
                        "pb",
                        pa.array([r["pb"] for r in rows], type=pa.float64()),
                    )
                return table

        clock = datetime(2026, 10, 20, 8 if missing else 9, tzinfo=UTC)
        provider = TushareProvider(
            token=Token(),
            layouts=(*tushare_market_layouts(), *tushare_feature_input_layouts()),
            transport=Transport(),
            clock=lambda: clock,
            monotonic=count(step=10).__next__,
            sleeper=lambda _: None,
        )
        plans = {"daily_prices": ids["plan_id"]}
        with open_workspace(
            WorkspaceConfig(root=ids["root"], raw_maximum_age=None), providers={"tushare": provider}
        ) as ws:
            for name, symbols in (
                ("trading_calendar", ("SSE",)),
                ("daily_indicators", ("000001.SZ", "600000.SH")),
            ):
                plan = ws.raw.prepare(
                    RawDataRequest(
                        name,
                        symbols,
                        date(2026, 8, 1) if name == "trading_calendar" else date(2026, 8, 31),
                        date(2026, 9, 4),
                    ),
                    mode="refresh",
                )
                plans[name] = str(plan.plan_id)
        values = json.loads(original)
        inputs = freeze_preparation_input(
            source_id=values["source_id"],
            source_revision=1,
            symbols=tuple(values["symbols"]),
            start=date(2026, 9, 1),
            end=date(2026, 9, 4),
            shared=False,
            execution_environment_id=profile["execution_environment_id"],
            plan_ids=plans,
        )
        target = root / "preparations" / json.loads(inputs)["workspace_key"]
        shutil.copytree(ids["root"], target)
        with sessions() as db:
            record, _ = submit_execution(
                SqlExecutionRepository(db),
                catalog,
                owner="alice",
                active=True,
                command=DataPreparationSubmission(inputs, profile["profile_id"], key),
                now=now_china(),
                queue="research",
            )
        execute_run(
            sessions, record.run.run_id, worker="s05-prepare", executor=PublicExecutor(gateway)
        )
        with sessions() as db:
            run = db.get(ProgramRunRecord, record.run.run_id)
            assert run.status == "SUCCEEDED"
            ref = run.result_projection["reference_id"]
        return ref

    def build(
        ref, *, name="quality_input", readiness_profile="standard", features=("book_to_price",)
    ):
        frozen = service.freeze(
            ADMIN,
            InputConfigurationRequest(
                name,
                ref,
                ("000001.SZ",),
                date(2026, 9, 1),
                date(2026, 9, 3),
                features=features,
                readiness_profile=readiness_profile,
            ),
        )
        job = service.materialize(ADMIN, frozen["id"])

        class DiagnosticExecutor(DatasetExecutor):
            error = None

            def execute(self, record, pulse):
                try:
                    return super().execute(record, pulse)
                except Exception as error:
                    self.error = repr(error) + " cause=" + repr(error.__cause__)
                    raise

        executor = DiagnosticExecutor(root, gateway)
        execute_run(sessions, job["run_id"], worker="s05-dataset", executor=executor)
        with sessions() as db:
            record = SqlExecutionRepository(db).get(job["run_id"])
            assert record.run.status == "SUCCEEDED", (executor.error, record.run.failures)
        return service.get(ADMIN, frozen["id"])

    return sessions, root, gateway, service, prepare, build


class CheckExecutor:
    calls = 0

    def __init__(self, gateway):
        self.gateway = gateway

    def execute(self, record, pulse):
        self.calls += 1
        pulse()
        values = json.loads(record.input_json)
        frozen = {
            "snapshot": values["configuration"],
            "dataset_id": values["dataset_id"],
            "dataset_workspace_key": values["workspace_key"],
        }
        try:
            report = self.gateway.require_dataset_ready(inspection_request(frozen))
        except QuantDatasetNotReadyError:
            return {
                "error": "input_not_ready",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }
        result = {
            "contract": "wealth-os.dataset-check-result/v1",
            **{
                k: values[k]
                for k in ("configuration_id", "configuration_hash", "dataset_id", "policy_hash")
            },
            "snapshot_id": report["snapshot_id"],
            "source_identity": report["source_identity"],
            "scope": "universe_features",
            "ready": True,
        }
        return {"result": result, "isolation": {"exit_confirmed": True, "reclaimed": True}}


def test公共质量逐项原值与冻结策略及独立恢复一致(quality_inputs, monkeypatch):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy
    from wealth_quant.providers.tushare import TushareConfig

    sessions, root, gateway, service, prepare, build = quality_inputs
    frozen = build(prepare())
    policy = frozen["snapshot"]["readiness_policy"]
    assert frozen["snapshot"]["contract"] == "wealth-os.input-configuration/v3"
    assert policy["policy"] == asdict(ReadinessPolicy())
    monkeypatch.setattr(
        TushareConfig, "resolve", Mock(side_effect=AssertionError("固定检查不得解析凭证"))
    )
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    report = service.inspect(ADMIN, frozen["id"])
    assert report["execution_status"] == "ready" and report["readiness"]["ready"] is True, report[
        "readiness"
    ]
    request = inspection_request(frozen)
    with open_workspace(WorkspaceConfig(root=root / "datasets" / request.workspace_key)) as ws:
        direct = ws.datasets.load(frozen["dataset_id"]).readiness(
            ReadinessPolicy(**policy["policy"])
        )
        direct.require_ready()
        assert report["readiness"]["checks"] == [
            {**asdict(c), "coverage": c.coverage} for c in direct.checks
        ]
        assert report["readiness"]["warnings"] == list(direct.warnings)
        assert report["readiness"]["exclusion_counts"] == dict(direct.exclusion_counts)
    assert report["readiness"]["coverage"] is None and report["readiness"]["missing"] is None
    assert before == {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }
    assert all(d["status"] == "bound" for d in report["dependencies"])
    assert {v["data_name"] for v in report["dataset"]["versions"]} >= {
        "daily_prices",
        "daily_indicators",
        "trading_calendar",
    }
    assert report["impact"]["total_runs"] == 1
    assert report["impact"]["runs"][0]["operation"] == "dataset.create"


def test缺失阻断不能派发且新输入修复保持原窗口与旧身份(quality_inputs):
    sessions, root, gateway, service, prepare, build = quality_inputs
    a = build(prepare(missing=True, key="quality-missing"), name="missing_input")
    blocked = service.inspect(ADMIN, a["id"])
    assert blocked["readiness"]["ready"] is False
    assert blocked["readiness"]["checks"][0]["missing"] == 1
    assert blocked["readiness"]["checks"][0]["expected"] == 2
    with sessions() as db:
        count = db.scalar(select(func.count()).select_from(ProgramRunRecord))
    with pytest.raises(InputConfigurationConflictError):
        service.check(ADMIN, a["id"])
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == count
    b = build(prepare(key="quality-repaired"), name="repaired_input")
    assert service.inspect(ADMIN, b["id"])["readiness"]["ready"] is True
    assert {
        k: v for k, v in a["snapshot"]["selection"].items() if k not in {"name", "reference_id"}
    } == {k: v for k, v in b["snapshot"]["selection"].items() if k not in {"name", "reference_id"}}
    assert a["dataset_id"] != b["dataset_id"]
    assert service.get(ADMIN, a["id"])["configuration_hash"] == a["configuration_hash"]
    assert service.inspect(ADMIN, a["id"])["readiness"]["ready"] is False


def test历史严格策略与空特征均不能冒充就绪(quality_inputs):
    _, _, _, service, prepare, build = quality_inputs
    ref = prepare()
    for name, changes in (
        ("history_blocked", {"readiness_profile": "complete_history"}),
        ("empty_features", {"features": ()}),
    ):
        frozen = build(ref, name=name, **changes)
        report = service.inspect(ADMIN, frozen["id"])
        assert report["readiness"]["ready"] is False
        assert report["readiness"]["blockers"]
        with pytest.raises(InputConfigurationConflictError):
            service.check(ADMIN, frozen["id"])


def test同一Worker验证和幂等审计及本人消费分页(quality_inputs):
    sessions, _, gateway, service, prepare, build = quality_inputs
    frozen = build(prepare())
    submitted = service.check(ADMIN, frozen["id"], "check-1")
    assert service.check(ADMIN, frozen["id"], "same-active")["run_id"] == submitted["run_id"]
    execute_run(sessions, submitted["run_id"], worker="s05-check", executor=CheckExecutor(gateway))
    assert service.check(ADMIN, frozen["id"], "check-1")["run_id"] == submitted["run_id"]
    with sessions() as db:
        record = SqlExecutionRepository(db).get(submitted["run_id"])
        assert record.run.status == "SUCCEEDED" and record.run.runner.name == "dataset.check"
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "input_configuration.readiness_checked")
            )
            == 1
        )
        response = {"result": db.get(ProgramRunRecord, submitted["run_id"]).result_projection}
        for key, value in (
            ("policy_hash", "sha256:" + "f" * 64),
            ("ready", False),
            ("dataset_id", "sha256:" + "f" * 64),
        ):
            with pytest.raises(ValueError):
                validate_record_response({"result": {**response["result"], key: value}}, record)
    first = service.inspect(ADMIN, frozen["id"], limit=1)
    second = service.inspect(
        ADMIN, frozen["id"], limit=1, run_after=first["impact"]["runs_next_cursor"]
    )
    assert first["impact"]["total_runs"] == 2
    assert {first["impact"]["runs"][0]["operation"], second["impact"]["runs"][0]["operation"]} == {
        "dataset.create",
        "dataset.check",
    }
    assert second["impact"]["runs_next_cursor"] is None
    with pytest.raises(CatalogNotFoundError):
        service.inspect(CatalogPrincipal("user:bob", frozenset({"viewer"})), frozen["id"])


@pytest.mark.parametrize("when", ["before", "after"])
def test验证Worker前后复核来源而不登记失权成功(quality_inputs, when):
    sessions, _, gateway, service, prepare, build = quality_inputs
    frozen = build(prepare())
    submitted = service.check(ADMIN, frozen["id"])

    def revoke():
        with sessions() as db:
            db.get(SourceControlConnection, "fixture-source").enabled = False
            db.commit()

    class Revoke(CheckExecutor):
        def execute(self, record, pulse):
            response = super().execute(record, pulse)
            revoke()
            return response

    executor = Revoke(gateway)
    if when == "before":
        revoke()
    execute_run(sessions, submitted["run_id"], worker="s05-revoke", executor=executor)
    with sessions() as db:
        record = SqlExecutionRepository(db).get(submitted["run_id"])
        assert record.run.status == "FAILED"
        assert record.run.failures[-1].code == (
            "source_unavailable" if when == "before" else "data_access_conflict"
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "input_configuration.readiness_checked")
            )
            == 0
        )
    assert executor.calls == (0 if when == "before" else 1)


def test检查错误撤下结论且原字节恢复后同一Dataset重新通过(quality_inputs):
    sessions, root, _, service, prepare, build = quality_inputs
    frozen = build(prepare())
    with sessions() as db:
        key = db.get(InputDatasetBinding, frozen["id"]).workspace_key
    folder = root / "datasets" / key
    hidden = root / "temporarily-unavailable"
    folder.rename(hidden)
    with pytest.raises(FixedDataCorruptionError):
        service.inspect(ADMIN, frozen["id"])
    hidden.rename(folder)
    assert service.inspect(ADMIN, frozen["id"])["readiness"]["ready"] is True
    assert service.get(ADMIN, frozen["id"])["dataset_id"] == frozen["dataset_id"]


def testHTTP门禁只读与不可绕过参数(quality_inputs):
    sessions, _, _, service, prepare, build = quality_inputs
    frozen = build(prepare())
    api = client(service)
    path = f"/api/v1/data/input-configurations/{frozen['id']}"
    assert api.get(path + "/inspection").json()["readiness"]["ready"] is True
    assert api.get(path + "/inspection?run_cursor=bad!").status_code == 422
    assert (
        api.post(path + "/readiness-checks", headers={"Idempotency-Key": "http-check"}).status_code
        == 200
    )
    request = {**frozen["snapshot"]["selection"], "readiness_profile": "bypass"}
    assert api.post("/api/v1/data/input-configurations", json=request).status_code == 422
    readonly = client(service, CatalogPrincipal("user:alice", frozenset({"viewer"})))
    with sessions() as db:
        db.get(User, "alice").roles = [db.scalar(select(Role).where(Role.code == "viewer"))]
        db.commit()
    assert readonly.get(path + "/inspection").json()["recovery"]["can_check"] is False
    assert readonly.post(path + "/readiness-checks").status_code == 403
    with sessions() as db:
        db.get(User, "alice").is_active = False
        db.commit()
    assert api.get(path + "/inspection").status_code == 403


def test排队后公共门禁拒绝时Worker不接收成功(quality_inputs, monkeypatch):
    sessions, _, gateway, service, prepare, build = quality_inputs
    frozen = build(prepare())
    submitted = service.check(ADMIN, frozen["id"], "changed-before-worker")

    def blocked(_request):
        raise QuantDatasetNotReadyError("公共质量未通过")

    monkeypatch.setattr(gateway, "require_dataset_ready", blocked)
    execute_run(
        sessions,
        submitted["run_id"],
        worker="s05-blocked-at-worker",
        executor=CheckExecutor(gateway),
    )
    with sessions() as db:
        record = SqlExecutionRepository(db).get(submitted["run_id"])
        assert record.run.status == "FAILED"
        assert record.run.failures[-1].code == "input_not_ready"
        assert not record.run.failures[-1].retryable
        assert db.get(ProgramRunRecord, submitted["run_id"]).result_projection is None
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "input_configuration.readiness_checked")
            )
            == 0
        )


def test旧配置不回填质量策略且不能派发验证(quality_inputs):
    from app.domain.execution_identity import content_hash
    from app.models.input_configuration import InputConfiguration

    sessions, _, _, service, prepare, build = quality_inputs
    current = build(prepare())
    snapshot = dict(current["snapshot"])
    snapshot["contract"] = "wealth-os.input-configuration/v2"
    snapshot.pop("readiness_policy")
    snapshot["selection"] = dict(snapshot["selection"])
    snapshot["selection"].pop("readiness_profile")
    legacy = canonical(snapshot)
    with sessions() as db:
        original = db.get(InputDatasetBinding, current["id"])
        db.add(
            InputConfiguration(
                id="legacy-v2",
                owner_subject=ADMIN.subject,
                name=current["name"],
                configuration_hash="sha256:" + content_hash(snapshot),
                snapshot_json=legacy,
            )
        )
        db.flush()
        db.add(
            InputDatasetBinding(
                configuration_id="legacy-v2",
                dataset_id=original.dataset_id,
                workspace_key=original.workspace_key,
                run_id=original.run_id,
            )
        )
        db.commit()
    report = service.inspect(ADMIN, "legacy-v2")
    assert report["readiness"]["ready"] is None
    assert report["execution_status"] == "blocked"
    assert any(b["code"] == "INPUT-POLICY" for b in report["blockers"])
    with pytest.raises(InputConfigurationConflictError):
        service.check(ADMIN, "legacy-v2")
    with sessions() as db:
        assert db.get(InputConfiguration, "legacy-v2").snapshot_json == legacy
