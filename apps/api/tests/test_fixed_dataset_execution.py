"""S04 补全：精确依赖组到同一 Worker 的 Dataset 闭环及失败关闭。"""

import json
import shutil
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.application.dataset_execution import DatasetExecutions
from app.application.input_configuration import InputConfigurations
from app.application.quant_gateway import QuantDataPreparationRequest, QuantDatasetRequest
from app.application.source_control_contracts import CatalogNotFoundError, CatalogPrincipal
from app.domain.data_preparation import freeze_preparation_input
from app.domain.input_configuration import InputConfigurationRequest
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputDatasetBinding
from tests.test_data_preparation import PublicExecutor

pytest_plugins = ["tests.test_data_preparation"]
ADMIN = CatalogPrincipal("user:alice", frozenset({"admin"}))


@pytest.fixture
def bundled(prepared):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import RawDataRequest
    from wealth_quant.providers.tushare import TushareProvider, tushare_market_layouts

    sessions, root, original, profile, gateway, ids = prepared

    class Token:
        def resolve(self):
            return "synthetic-no-network"

    class Transport:
        def call(self, endpoint, parameters, **_kwargs):
            assert endpoint == "trade_cal"
            first = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
            last = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
            return pa.Table.from_pylist(
                [
                    {
                        "exchange": "SSE",
                        "cal_date": (first + timedelta(days=i)).strftime("%Y%m%d"),
                        "is_open": 1,
                        "pretrade_date": None,
                    }
                    for i in range((last - first).days + 1)
                ]
            )

    provider = TushareProvider(
        token=Token(),
        layouts=tushare_market_layouts(),
        transport=Transport(),
        clock=lambda: datetime(2026, 10, 20, 8, tzinfo=UTC),
    )
    with open_workspace(
        WorkspaceConfig(root=ids["root"], raw_maximum_age=None), providers={"tushare": provider}
    ) as ws:
        calendar = ws.raw.prepare(
            RawDataRequest("trading_calendar", ("SSE",), date(2026, 9, 1), date(2026, 9, 4))
        )
    values = json.loads(original)
    inputs = freeze_preparation_input(
        source_id=values["source_id"],
        source_revision=1,
        symbols=tuple(values["symbols"]),
        start=date.fromisoformat(values["start"]),
        end=date.fromisoformat(values["end"]),
        shared=False,
        execution_environment_id=values["execution_environment_id"],
        plan_ids={"daily_prices": ids["plan_id"], "trading_calendar": str(calendar.plan_id)},
    )
    key = json.loads(inputs)["workspace_key"]
    shutil.copytree(ids["root"], root / "preparations" / key)
    direct = gateway.prepare_data(QuantDataPreparationRequest(inputs))
    assert direct["contract"] == "wealth-os.data-preparation/v2"
    from app.application.program_runs import submit_execution
    from app.core.time import now_china
    from app.domain.data_preparation import DataPreparationSubmission

    with sessions() as db:
        record, _ = submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner="alice",
            active=True,
            command=DataPreparationSubmission(inputs, profile["profile_id"], "bundle-1"),
            now=now_china(),
            queue="research",
        )
    execute_run(sessions, record.run.run_id, worker="test-bundle", executor=PublicExecutor(gateway))
    with sessions() as db:
        ref = db.scalar(
            select(FixedDataAccessReference).where(FixedDataAccessReference.workspace_key == key)
        )
        assert ref is not None
        identifier = ref.id
    materializer = DatasetExecutions(
        sessions, FixedEnvironmentCatalog(), "research", SqlExecutionRepository
    )
    service = InputConfigurations(sessions, gateway, materializer.submit)
    return sessions, root, gateway, service, identifier


class DatasetExecutor:
    def __init__(self, root, gateway):
        self.root, self.gateway = root, gateway

    def execute(self, record, pulse):
        from app.infrastructure.wealth_quant.dataset_execution import dataset_root

        values = json.loads(record.input_json)
        dataset_root(self.root, values["workspace_key"]).mkdir(parents=True, exist_ok=True)
        pulse()
        result = dict(self.gateway.create_dataset(QuantDatasetRequest(record.input_json)))
        response = {"result": result, "isolation": {"exit_confirmed": True, "reclaimed": True}}
        validate_record_response(response, record)
        return response


def freeze(service, identifier, **changes):
    request = InputConfigurationRequest(
        "fixed_input", identifier, ("000001.SZ",), date(2026, 9, 1), date(2026, 9, 3)
    )
    return service.freeze(ADMIN, replace(request, **changes))


def test依赖组冻结到同一Worker且Dataset恢复选择身份不变(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier)
    assert frozen["dataset_status"] == "ready_to_build" and not frozen["blockers"]
    assert frozen["snapshot"]["contract"] == "wealth-os.input-configuration/v3"
    submitted = service.materialize(ADMIN, frozen["id"])
    queued = service.get(ADMIN, frozen["id"])
    assert (
        queued["dataset_status"] == "building" and queued["dataset_run_id"] == submitted["run_id"]
    )
    assert (
        service.materialize(ADMIN, frozen["id"], "another-click")["run_id"] == submitted["run_id"]
    )
    execute_run(
        sessions,
        submitted["run_id"],
        worker="test-dataset",
        executor=DatasetExecutor(root, gateway),
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert restored["dataset"]["dataset_id"] == restored["dataset_id"]
    assert restored["dataset"]["symbols"] == ["000001.SZ"]
    assert (
        restored["dataset"]["start"] == "2026-09-01" and restored["dataset"]["end"] == "2026-09-03"
    )
    assert len(restored["dataset"]["rows"]) == 2
    assert restored["configuration_hash"] == frozen["configuration_hash"]
    viewer = CatalogPrincipal("user:alice", frozenset({"viewer"}))
    assert service.get(viewer, frozen["id"])["dataset_id"] == restored["dataset_id"]
    from app.application.source_control_contracts import CatalogPermissionDeniedError

    with pytest.raises(CatalogPermissionDeniedError):
        service.materialize(viewer, frozen["id"])
    assert service.materialize(ADMIN, frozen["id"])["run_id"] == submitted["run_id"]
    with sessions() as db:
        assert db.get(InputDatasetBinding, frozen["id"]).dataset_id == restored["dataset_id"]


def test固定依赖失权或损坏后撤下成功投影且不改旧绑定(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier)
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    with pytest.raises(CatalogNotFoundError):
        service.get(CatalogPrincipal("user:bob", frozenset({"viewer"})), frozen["id"])
    with sessions() as db:
        binding = db.get(InputDatasetBinding, frozen["id"])
        dataset_id = binding.dataset_id
        key = binding.workspace_key
    output = root / "datasets" / key
    output.rename(root / "unavailable-dataset")
    from app.application.fixed_data import FixedDataCorruptionError

    with pytest.raises(FixedDataCorruptionError):
        service.get(ADMIN, frozen["id"])
    (root / "unavailable-dataset").rename(output)
    assert service.get(ADMIN, frozen["id"])["dataset_id"] == dataset_id


def test缺少所选特征依赖可冻结但不能派发并保留精确原因(bundled):
    _, _, _, service, identifier = bundled
    frozen = freeze(service, identifier, features=("total_return_1d",))
    assert "adjustment_factors" in frozen["snapshot"]["missing_inputs"]
    assert frozen["dataset_status"] == "blocked"
    from app.application.input_configuration import InputConfigurationConflictError

    with pytest.raises(InputConfigurationConflictError):
        service.materialize(ADMIN, frozen["id"])


@pytest.mark.parametrize("when", ["before", "after"])
def testWorker前后均复核来源权限且不登记失权Dataset(bundled, when):
    from app.models.source_control import SourceControlConnection

    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier)
    run = service.materialize(ADMIN, frozen["id"])

    def revoke():
        with sessions() as db:
            db.get(SourceControlConnection, "fixture-source").enabled = False
            db.commit()

    class RevokingExecutor(DatasetExecutor):
        calls = 0

        def execute(self, record, pulse):
            self.calls += 1
            response = super().execute(record, pulse)
            revoke()
            return response

    executor = RevokingExecutor(root, gateway)
    if when == "before":
        revoke()
    execute_run(sessions, run["run_id"], worker="revoked-dataset", executor=executor)
    assert executor.calls == (0 if when == "before" else 1)
    with sessions() as db:
        assert db.get(InputDatasetBinding, frozen["id"]) is None
        record = SqlExecutionRepository(db).get(run["run_id"])
        assert record.run.status == "FAILED"
        assert record.run.failures[-1].code == (
            "source_unavailable" if when == "before" else "data_access_conflict"
        )


def test失败重开页面仍有原运行且重新提交保留旧证据(bundled):
    sessions, _, _, service, identifier = bundled
    frozen = freeze(service, identifier)
    first = service.materialize(ADMIN, frozen["id"])

    class FailedExecutor:
        def execute(self, _record, _pulse):
            return {
                "error": "data_archive_missing",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }

    execute_run(sessions, first["run_id"], worker="failed-dataset", executor=FailedExecutor())
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_run_id"] == first["run_id"]
    assert restored["dataset_status"] == "ready_to_build" and restored["dataset_id"] is None
    second = service.materialize(ADMIN, frozen["id"], "fixed-and-explicitly-retried")
    assert second["run_id"] != first["run_id"]
    with sessions() as db:
        assert SqlExecutionRepository(db).get(first["run_id"]).run.status == "FAILED"


def testDataset结果伪造版本或升级历史在接收前失败(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier)
    submitted = service.materialize(ADMIN, frozen["id"])
    with sessions() as db:
        record = SqlExecutionRepository(db).get(submitted["run_id"])
    response = DatasetExecutor(root, gateway).execute(record, lambda: None)
    for changes in (
        {"history_mode": "complete"},
        {"configuration_hash": "sha256:" + "f" * 64},
        {"standard_inputs": [{"data_name": "daily_prices", "version_id": "sha256:" + "f" * 64}]},
    ):
        with pytest.raises(ValueError):
            validate_record_response(
                {**response, "result": {**response["result"], **changes}}, record
            )


@pytest.mark.parametrize("key", ["", "../outside", "a" * 63])
def testDataset不接受空或无效命名空间而回退根目录(tmp_path, key):
    from app.application.quant_gateway import QuantGatewayInputError
    from app.infrastructure.wealth_quant.dataset_execution import dataset_root

    with pytest.raises(QuantGatewayInputError):
        dataset_root(tmp_path, key)
    assert not list(tmp_path.iterdir())
