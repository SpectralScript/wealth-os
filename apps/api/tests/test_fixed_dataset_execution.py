"""S04 补全：精确依赖组到同一 Worker 的 Dataset 闭环及失败关闭。"""

import json
import shutil
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.v1.data_platform import get_data_platform_principal, get_input_configurations
from app.application.dataset_execution import DatasetExecutions
from app.application.input_configuration import InputConfigurations
from app.application.quant_gateway import (
    QuantDataPreparationRequest,
    QuantDatasetRequest,
)
from app.application.source_control_contracts import CatalogNotFoundError, CatalogPrincipal
from app.domain.data_preparation import freeze_preparation_input
from app.domain.input_configuration import FactorTransformSelection, InputConfigurationRequest
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.worker import execute_run
from app.main import create_app
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputDatasetBinding
from tests.test_data_preparation import PublicExecutor

pytest_plugins = ["tests.test_data_preparation"]
ADMIN = CatalogPrincipal("user:alice", frozenset({"admin"}))


@pytest.fixture
def bundled(prepared, request):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import MARKET_SCOPE, RawDataRequest
    from wealth_quant.providers.tushare import TushareProvider, tushare_market_layouts
    from wealth_quant.providers.tushare.fundamentals import tushare_fundamental_layouts
    from wealth_quant.providers.tushare.microstructure import tushare_microstructure_layouts
    from wealth_quant.providers.tushare.positioning import tushare_positioning_layouts
    from wealth_quant.providers.tushare.relative_sources import tushare_relative_layouts
    from wealth_quant.providers.tushare.sentiment_events import tushare_sentiment_event_layouts

    sessions, root, original, profile, gateway, ids = prepared

    class Token:
        def resolve(self):
            return "synthetic-no-network"

    class Transport:
        def call(self, endpoint, parameters, **_kwargs):
            if endpoint == "fina_indicator":
                return pa.Table.from_pylist(
                    [
                        {
                            "ts_code": parameters["ts_code"],
                            "end_date": "20260630",
                            "ann_date": "20260831",
                            "roe": 12.0,
                        }
                    ]
                )
            if endpoint == "stk_mins":
                assert parameters["freq"] == "1min"
                tail_times = [f"14:{minute:02d}" for minute in range(46, 60)] + ["15:00"]
                return pa.Table.from_pylist(
                    [
                        {
                            "ts_code": parameters["ts_code"],
                            "trade_time": f"2026-09-{day:02d} {clock}:00",
                            "open": 10.0,
                            "high": 10.0,
                            "low": 10.0,
                            "close": 10.0,
                            "vol": 1.0,
                            "amount": 10.0,
                        }
                        for day in range(1, 3)
                        for clock in tail_times
                    ]
                )
            if endpoint == "block_trade":
                return pa.Table.from_pylist(
                    [
                        {
                            "ts_code": parameters["ts_code"],
                            "trade_date": f"2026090{day}",
                            "price": 10.0,
                            "vol": 2.0,
                            "amount": 20.0,
                            "buyer": "甲",
                            "seller": "乙",
                        }
                        for day in (1, 2)
                    ]
                )
            if endpoint == "top_list":
                if parameters["trade_date"] != "20260901":
                    return pa.table({field: [] for field in parameters["fields"].split(",")})
                return pa.Table.from_pylist(
                    [{
                        "ts_code": parameters["ts_code"],
                        "trade_date": "20260901",
                        "reason": "日换手率达20%",
                        "net_amount": 1000.0,
                        "amount": 3000.0,
                    }]
                )
            if endpoint == "stk_ah_comparison":
                return pa.Table.from_pylist([
                    {"ts_code": parameters["ts_code"], "trade_date": f"2026090{day}",
                     "hk_code": "00001.HK", "close": 12.0, "hk_close": 10.0,
                     "ah_premium": 18.25 + day}
                    for day in (1, 2)
                ])
            if endpoint == "sw_daily":
                return pa.Table.from_pylist([{
                    "ts_code": "801010.SI", "trade_date": parameters["trade_date"],
                    "close": 100.5, "change": 0.5,
                }])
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
        layouts=(
            *tushare_market_layouts(),
            *tushare_fundamental_layouts(),
            *tushare_microstructure_layouts(),
            *tushare_positioning_layouts(),
            *tushare_sentiment_event_layouts(),
            *tushare_relative_layouts(),
        ),
        transport=Transport(),
        clock=lambda: datetime(2026, 10, 20, 8, tzinfo=UTC),
    )
    with open_workspace(
        WorkspaceConfig(root=ids["root"], raw_maximum_age=None), providers={"tushare": provider}
    ) as ws:
        calendar = ws.raw.prepare(
            RawDataRequest("trading_calendar", ("SSE",), date(2026, 9, 1), date(2026, 9, 4))
        )
        plan_ids = {"daily_prices": ids["plan_id"], "trading_calendar": str(calendar.plan_id)}
        fixture = getattr(request, "param", False)
        if fixture == "microstructure":
            minutes = ws.raw.prepare(
                RawDataRequest(
                    "equity_minute_bars", ("000001.SZ", "600000.SH"),
                    date(2026, 9, 1), date(2026, 9, 4),
                )
            )
            plan_ids["equity_minute_bars"] = str(minutes.plan_id)
        elif fixture == "positioning":
            blocks = ws.raw.prepare(
                RawDataRequest(
                    "block_trade_totals", ("000001.SZ", "600000.SH"),
                    date(2026, 9, 1), date(2026, 9, 4),
                )
            )
            plan_ids["block_trade_totals"] = str(blocks.plan_id)
        elif fixture == "sentiment":
            dragon = ws.raw.prepare(
                RawDataRequest(
                    "dragon_list_disclosures", ("000001.SZ", "600000.SH"),
                    date(2026, 9, 1), date(2026, 9, 4),
                )
            )
            plan_ids["dragon_list_disclosures"] = str(dragon.plan_id)
        elif fixture == "relative":
            for asset, entities in (
                ("ah_daily_comparisons", ("000001.SZ", "600000.SH")),
                ("shenwan_industry_daily_returns", (MARKET_SCOPE,)),
            ):
                plan = ws.raw.prepare(
                    RawDataRequest(asset, entities, date(2026, 9, 1), date(2026, 9, 4))
                )
                plan_ids[asset] = str(plan.plan_id)
        fixed_versions = None
        if fixture is True:
            ws.data.fundamental_metrics(symbol="000001.SZ")
            (report,) = ws.data.catalog_versions(data_name="fundamental_metrics")
            fixed_versions = {"fundamental_metrics": str(report.version_id)}
    values = json.loads(original)
    inputs = freeze_preparation_input(
        source_id=values["source_id"],
        source_revision=1,
        symbols=tuple(values["symbols"]),
        start=date.fromisoformat(values["start"]),
        end=date.fromisoformat(values["end"]),
        shared=False,
        execution_environment_id=values["execution_environment_id"],
        plan_ids=plan_ids,
        fixed_versions=fixed_versions,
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


def test因子目录只读发布结果并逐份检查授权(bundled):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.workspace import (
        FactorCorrelationSelection,
        FactorObservationScope,
        publish_factor_comparison,
    )

    from app.infrastructure.wealth_quant.data_preparation import workspace_root

    sessions, root, _, service, reference = bundled
    with sessions() as db:
        ref = db.get(FixedDataAccessReference, reference)
        assert ref and ref.input_versions_json
        versions = tuple(
            DataVersionId(item["version_id"])
            for item in json.loads(ref.input_versions_json).values()
        )
        config = WorkspaceConfig(root=workspace_root(root, ref.workspace_key))
    with open_workspace(config, allowed_standard_versions=versions) as workspace:
        publication = publish_factor_comparison(
            workspace, (
                FactorCorrelationSelection("log_daily_traded_amount"),
                FactorCorrelationSelection("security.microstructure.candle_body_ratio"),
            ),
            FactorObservationScope(
                "stock", date(2026, 9, 1), date(2026, 9, 3), ("000001.SZ",),
            ),
        )
    app = create_app()
    app.dependency_overrides[get_input_configurations] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: ADMIN
    path = "/api/v1/data/factor-publications/comparison"
    with TestClient(app) as client:
        listed = client.get(path, params={"subject": "log_daily_traded_amount"})
        assert listed.status_code == 200, listed.text
        assert [row["id"] for row in listed.json()] == [publication]
        assert "upstream" not in listed.json()[0]
        result = client.get(f"{path}/{publication}")
        assert result.status_code == 200, result.text
        columns = result.json()["comparison"]["columns"]
        assert columns[0]["definition_id"] == "log_daily_traded_amount"
        assert client.get(path, params={"subject": "unrelated"}).json() == []
        assert client.post("/api/v1/data/factor-correlations", json={}).status_code == 404
        assert client.get("/api/v1/data/factor-research/log_daily_traded_amount").status_code == 404
        preview_url = "/api/v1/data/factor-previews/log_daily_traded_amount"
        preview = client.post(preview_url)
        assert preview.status_code == 200, preview.text
        assert preview.json()["state"] == "available"
        assert (preview.json()["evaluation"] or {}).get("evaluation_id") is None
        evaluation = preview.json()["evaluation"]
        assert evaluation["horizon"] == 20
        assert [row["horizon"] for row in evaluation["horizon_comparison"]] == [1, 5, 20, 60]
        assert evaluation["parameter_comparison"] is None
        summary = client.post(preview_url, json={"view": "report"}).json()
        assert summary["rows"] == [] and summary["evaluation"] == evaluation
        assert summary["value_rows_total"] == preview.json()["value_rows_total"]
        values = client.post(preview_url, json={"view": "values"}).json()
        assert values["rows"] == preview.json()["rows"] and values["rows"]
        assert values["evaluation"] is None and values["horizon_views"] == []
        views = {item["horizon"]: item for item in preview.json()["horizon_views"]}
        assert list(views) == [1, 5, 60]
        selected = client.post(preview_url, json={"horizon": 60})
        assert selected.status_code == 200, selected.text
        assert selected.json()["evaluation"] == views[60]
        assert views[60]["horizon_comparison"] == evaluation["horizon_comparison"]
        for invalid in (
            {"horizon": 3},
            {"horizon": 250},
            {"parameter_horizons": [20, 60]},
            {"parameter_definitions": ["candle_body_ratio"]},
        ):
            assert client.post(preview_url, json=invalid).status_code == 422
        assert client.get("/api/v1/data/factor-publications/study").json() == []
        assert client.post(f"/api/v1/data/input-configurations/{reference}/factor-evaluations",
                           json={}).status_code == 404
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:other", frozenset({"viewer"}),
        )
        assert client.get(path).json() == []
        assert client.get(f"{path}/{publication}").status_code == 404
        unauthorized = client.post(preview_url, json={"horizon": 1}).json()
        assert unauthorized["state"] == "no_data" and unauthorized["rows"] == []
        assert "parameter_choices" not in unauthorized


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


@pytest.mark.parametrize("bundled", [True], indirect=True)
def test固定报告因子从受管原料生成包含决策日取值的Dataset(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier, features=("return_on_equity",))
    assert frozen["dataset_status"] == "ready_to_build"
    assert "fundamental_metrics" in {r["data_name"] for r in frozen["snapshot"]["input_bindings"]}
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert [r["return_on_equity"] for r in restored["dataset"]["rows"]] == [0.12, 0.12]


@pytest.mark.parametrize("bundled", [True], indirect=True)
def test固定原因子变换通过宿主冻结并由Worker发布可读特征(bundled):
    sessions, root, gateway, service, identifier = bundled
    raw = "return_on_equity"
    transform = FactorTransformSelection("roe_lag_1", raw, "LAG", lookback=1)
    frozen = freeze(service, identifier, features=(raw,), factor_transforms=(transform,))
    assert frozen["snapshot"]["selection"]["factor_transforms"][0]["lookback"] == 1
    assert frozen["dataset_status"] == "ready_to_build"
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert restored["dataset"]["features"] == [raw, transform.name]
    assert [row[transform.name] for row in restored["dataset"]["rows"]] == [None, 0.12]
    report = service.factor_values(ADMIN, frozen["id"], transform.name)
    assert [row["value"] for row in report["rows"]] == [None, 0.12]
    assert report["definition_hash"].startswith("sha256:")
    assert [row["value"] for row in service.factor_values(ADMIN, frozen["id"], raw)["rows"]] == [
        0.12,
        0.12,
    ]


@pytest.mark.parametrize("bundled", ["microstructure"], indirect=True)
def test_F14分钟原始计划通过宿主授权进入固定因子数据集(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier, features=("tail_turnover_share_15m",))
    assert frozen["dataset_status"] == "ready_to_build"
    assert "equity_minute_bars" in {r["data_name"] for r in frozen["snapshot"]["input_bindings"]}
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert [r["tail_turnover_share_15m"] for r in restored["dataset"]["rows"]] == [0.05, 0.05]


@pytest.mark.parametrize("bundled", ["positioning"], indirect=True)
def test_F15大宗成交原始计划通过宿主授权进入固定因子数据集(bundled):
    sessions, root, gateway, service, identifier = bundled
    name = "block_trade_discount_to_close"
    frozen = freeze(service, identifier, features=(name,))
    assert frozen["dataset_status"] == "ready_to_build"
    assets = {row["data_name"] for row in frozen["snapshot"]["input_bindings"]}
    assert "block_trade_totals" in assets
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert [row[name] for row in restored["dataset"]["rows"]] == pytest.approx(
        [10 / 11 - 1, 10 / 11.1 - 1]
    )


@pytest.mark.parametrize("bundled", ["sentiment"], indirect=True)
def test_F16已核验空榜单通过原始准备进入固定因子集(bundled):
    sessions, root, gateway, service, identifier = bundled
    frozen = freeze(service, identifier, features=("listed_on_dragon_list",))
    assert frozen["dataset_status"] == "ready_to_build"
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert [row["listed_on_dragon_list"] for row in restored["dataset"]["rows"]] == [1.0, 0.0]


@pytest.mark.parametrize("bundled", ["relative"], indirect=True)
def test_F17市场范围可准入且A股港股溢价进入固定因子集(bundled):
    sessions, root, gateway, service, identifier = bundled
    name = "ah_close_premium"
    frozen = freeze(service, identifier, features=(name,))
    assert frozen["dataset_status"] == "ready_to_build"
    run = service.materialize(ADMIN, frozen["id"])
    execute_run(
        sessions, run["run_id"], worker="test-dataset", executor=DatasetExecutor(root, gateway)
    )
    restored = service.get(ADMIN, frozen["id"])
    assert restored["dataset_status"] == "saved"
    assert [row[name] for row in restored["dataset"]["rows"]] == pytest.approx([0.1925, 0.2025])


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


@pytest.mark.parametrize(
    ("feature", "asset"),
    [
        ("return_on_equity", "fundamental_metrics"),
        ("forecast_profit_growth_midpoint", "earnings_forecasts"),
        ("parent_earnings_yield", "financial_income_amounts"),
        ("atr_10d", "suspensions"),
    ],
)
def test缺固定数据的因子仍可配置且不会绕过固定依赖(bundled, feature, asset):
    _, _, _, service, identifier = bundled
    item = next(d for d in service.options(ADMIN, identifier)["items"] if d["name"] == feature)
    assert item["declaration_reason"] is None
    assert asset in item["input_assets"]
    frozen = freeze(service, identifier, features=(feature,))
    assert frozen["dataset_status"] == "blocked"
    assert asset in frozen["snapshot"]["missing_inputs"]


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
