"""S04：输入选择、不可变冻结、授权回读与公共 Dataset 桥接边界。"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.dependencies.data_platform import get_data_platform_principal, get_input_configurations
from app.api.v1.data_platform import router
from app.application.fixed_data import FixedDataBrowser, FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.quant_gateway import QuantFixedDataQuery, QuantGatewayArtifactError
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.domain.input_configuration import InputConfigurationRequest
from app.infrastructure.program_runs.worker import execute_run
from app.infrastructure.wealth_quant.fixed_data_fixture import create_fixed_data_fixture
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import AuditLog, Role, User
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputConfiguration
from app.models.program_run import ProgramRunRecord
from app.models.source_control import SourceControlConnection
from tests.test_data_preparation import PublicExecutor, submit

pytest_plugins = ["tests.test_data_preparation"]
ADMIN = CatalogPrincipal("user:alice", frozenset({"admin"}))
VIEWER = CatalogPrincipal("user:bob", frozenset({"viewer"}))


@pytest.fixture
def configured(prepared):
    sessions, root, _, _, gateway, _ = prepared
    run = submit(prepared)
    execute_run(
        sessions, run.run.run_id, worker="s04-test-worker", executor=PublicExecutor(gateway)
    )
    with sessions() as db:
        ref = db.scalar(select(FixedDataAccessReference))
        assert ref.preparation_run_id == run.run.run_id
        identifier = ref.id
    return InputConfigurations(sessions, gateway), identifier, sessions, root, gateway


def command(reference, **changes):
    return replace(
        InputConfigurationRequest(
            name="daily_input",
            reference_id=reference,
            symbols=("600000.SH", "000001.SZ"),
            start=date(2026, 9, 1),
            end=date(2026, 9, 4),
            features=("total_return_1d",),
            labels=("forward_adjusted_return_1d",),
        ),
        **changes,
    )


def client(service, principal=ADMIN):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_input_configurations] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal
    return TestClient(app)


def test公共定义与直接Python及固定黄金身份相同且不解析凭证(tmp_path, monkeypatch):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.providers.tushare import TushareConfig

    from app.infrastructure.wealth_quant.source import verify_source_runtime

    monkeypatch.setattr(
        TushareConfig, "resolve", Mock(side_effect=AssertionError("元数据不得读取凭证"))
    )
    catalog = WealthQuantGateway().describe_input_definitions()
    expected = json.loads(
        (Path(__file__).parent / "fixtures/wealth_os/input_configuration/expected.json").read_text()
    )
    assert catalog.source_identity == verify_source_runtime()["execution_environment_id"]
    hashes = {f"{item.kind}.{item.name}": item.definition_hash for item in catalog.items}
    assert {name: hashes[name] for name in expected["definitions"]} == expected["definitions"]
    features = {item.name: item for item in catalog.items if item.kind == "features"}
    for name in ("sma_20d", "rsi_20d", "adjusted_close_price", "return_on_equity"):
        assert features[name].declaration_reason is None
    assert features["return_on_equity"].evaluation_reason is None
    assert features["conservative_asset_growth"].declaration_reason is None
    assert features["express_core_profit_growth"].declaration_reason is None
    assert features["forecast_profit_growth_midpoint"].declaration_reason is None
    assert all(
        features[name].declaration_reason is None
        for name in (
            "parent_earnings_yield",
            "nopat_to_average_invested_capital_ttm",
            "atr_10d",
        )
    )
    for name, assets in (
        (
            "net_operating_asset_growth_yoy",
            {"financial_balance_amounts", "financial_source_fields", "industry_memberships"},
        ),
        (
            "incremental_return_on_invested_capital_ttm",
            {"financial_income_amounts", "financial_source_fields", "industry_memberships"},
        ),
        (
            "total_research_investment_to_revenue_annual",
            {"financial_income_amounts", "financial_source_fields"},
        ),
    ):
        assert features[name].declaration_reason is None
        assert set(features[name].input_assets) == assets
    assert features["announced_holder_contraction"].declaration_reason is None
    assert "宿主尚未接入固定来源" in features["text_sentiment_change_5d"].declaration_reason
    assert features["text_sentiment_change_5d"].evaluation_reason is None
    with open_workspace(WorkspaceConfig(root=tmp_path / "direct-metadata")) as opened:
        for item in catalog.items:
            namespace = getattr(opened, item.kind)
            assert str(namespace.definition(item.name).definition_hash) == item.definition_hash
            assert [(field.name, field.type, field.unit) for field in item.fields] == [
                (
                    field.name,
                    str(field.type),
                    (field.metadata or {}).get(b"unit", b"").decode() or None,
                )
                for field in namespace.schema(item.name)
            ]


def test冻结与重放不改变技术事实且不创建研究或计算任务(configured):
    service, ref, sessions, root, gateway = configured
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    result = service.freeze(ADMIN, command(ref))
    replay = service.freeze(ADMIN, command(ref, symbols=("000001.SZ", "600000.SH")))
    loaded = service.get(ADMIN, result["id"])
    assert (
        result["configuration_hash"] == replay["configuration_hash"] == loaded["configuration_hash"]
    )
    assert result["snapshot"] == replay["snapshot"] == loaded["snapshot"]
    assert result["dataset_id"] is None and result["dataset_status"] == "blocked"
    assert [b["code"] for b in result["blockers"]] == ["INPUT-BINDINGS", "INPUT-G02", "INPUT-G03"]
    assert result["snapshot"]["history_mode"] == "current_restated"
    assert result["snapshot"]["data_name"] == "daily_prices"
    assert result["snapshot"]["item_code"] == "cn_a_daily_bars"
    assert len(result["snapshot"]["definitions"]) == 3
    direct = asdict(gateway.describe_input_definitions())
    for definition in result["snapshot"]["definitions"]:
        assert definition == json.loads(
            json.dumps(
                next(
                    d
                    for d in direct["items"]
                    if d["name"] == definition["name"] and d["kind"] == definition["kind"]
                )
            )
        )
    assert not result["reused"] and replay["reused"]
    assert before == {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(InputConfiguration)) == 1
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "input_configuration.frozen")
            )
            == 1
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"symbols": ()},
        {"symbols": ("000001.SZ", "000001.SZ")},
        {"symbols": ("bad",)},
        {"symbols": ("430001.BJ",)},
        {"end": date(2026, 10, 4)},
        {"end": date(2026, 9, 1)},
        {"features": ("total_return_1d", "total_return_1d")},
        {"labels": ("a", "b")},
        {"universe": "arbitrary"},
        {"name": "../data"},
        {"required_history_mode": "unknown"},
        {"revision_view": "physical_history"},
        {"as_of": datetime(2026, 9, 1, tzinfo=UTC)},
        {"revision_view": "point_in_time", "required_history_mode": "complete"},
        {
            "revision_view": "point_in_time",
            "required_history_mode": "complete",
            "as_of": datetime(2026, 9, 1),
        },
    ],
)
def test非法或无界选择在触达库前拒绝(changes):
    with pytest.raises(ValueError):
        command("reference", **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"required_history_mode": "complete"},
        {"features": ("unknown_feature",)},
        {"symbols": ("000002.SZ",)},
        {"start": date(2026, 8, 31), "end": date(2026, 9, 1)},
    ],
)
def test历史不满足与缺失证券定义范围拒绝(configured, changes):
    service, ref, sessions, _, _ = configured
    with pytest.raises((CatalogValidationError, ValueError)):
        service.freeze(ADMIN, command(ref, **changes))
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(InputConfiguration)) == 0


def test只读跨账号与授权撤销均失败关闭(configured):
    service, ref, sessions, _, gateway = configured
    denied = Mock(side_effect=AssertionError("越权不能触达量化库"))
    original = gateway.describe_data_version
    gateway.describe_data_version = denied
    with pytest.raises(CatalogPermissionDeniedError):
        service.freeze(VIEWER, command(ref))
    with sessions() as db, db.begin():
        db.get(User, "bob").roles = [Role(code="researcher", name="研究员")]
    with pytest.raises(CatalogNotFoundError):
        service.freeze(CatalogPrincipal("user:bob", frozenset({"researcher"})), command(ref))
    denied.assert_not_called()
    gateway.describe_data_version = original
    result = service.freeze(ADMIN, command(ref))
    with pytest.raises(CatalogNotFoundError):
        service.get(VIEWER, result["id"])
    assert service.list(VIEWER)["items"] == []
    with pytest.raises(CatalogPermissionDeniedError):
        service.materialize(VIEWER, result["id"])


def test共享来源撤销后已有配置不再可读(configured):
    service, ref, sessions, _, _ = configured
    researcher = CatalogPrincipal("user:bob", frozenset({"researcher"}))
    with sessions() as db, db.begin():
        db.get(User, "bob").roles = [Role(code="researcher", name="研究员")]
        db.get(FixedDataAccessReference, ref).shared = True
    saved = service.freeze(researcher, command(ref))
    with sessions() as db, db.begin():
        db.get(FixedDataAccessReference, ref).shared = False
    with pytest.raises(CatalogNotFoundError):
        service.get(researcher, saved["id"])


def test重复登记与真实PostgreSQL并发只创建一个配置和审计(configured):
    service, ref, sessions, _, _ = configured
    with sessions() as db:
        is_postgres = db.get_bind().dialect.name == "postgresql"
    if is_postgres:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: service.freeze(ADMIN, command(ref)), range(2)))
    else:
        results = [service.freeze(ADMIN, command(ref)) for _ in range(2)]
    assert results[0]["id"] == results[1]["id"]
    assert sum(not result["reused"] for result in results) == 1
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(InputConfiguration)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "input_configuration.frozen")
            )
            == 1
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": False},
        {"lock_version": 2},
        {"quota_policy": {"requests": 1}},
        {"compliance_policy": {"usage": "private"}},
    ],
)
def test来源变更及未支持的使用限制不被忽略(configured, changes):
    service, ref, sessions, _, _ = configured
    saved = service.freeze(ADMIN, command(ref))
    with sessions() as db, db.begin():
        source = db.get(SourceControlConnection, "fixture-source")
        for key, value in changes.items():
            setattr(source, key, value)
    with pytest.raises(InputConfigurationConflictError):
        service.get(ADMIN, saved["id"])
    with pytest.raises(InputConfigurationConflictError):
        service.freeze(ADMIN, command(ref, name="new_input"))
    with sessions() as db:
        assert (
            json.loads(db.get(InputConfiguration, saved["id"]).snapshot_json) == saved["snapshot"]
        )


def test冻结内容损坏和公共版本读取失败均有明确错误(configured, monkeypatch):
    service, ref, sessions, _, gateway = configured
    saved = service.freeze(ADMIN, command(ref))
    monkeypatch.setattr(
        gateway, "query_data_version", Mock(side_effect=QuantGatewayArtifactError("缺少分区"))
    )
    with pytest.raises(FixedDataCorruptionError):
        service.get(ADMIN, saved["id"])
    with sessions() as db, db.begin():
        row = db.get(InputConfiguration, saved["id"])
        row.snapshot_json = row.snapshot_json.replace("daily_input", "bad_input")
    with pytest.raises(FixedDataCorruptionError, match="宿主冻结配置损坏"):
        service.get(ADMIN, saved["id"])


def test源码漂移阻止旧配置进入当前执行(configured, monkeypatch):
    service, ref, _, _, gateway = configured
    saved = service.freeze(ADMIN, command(ref))
    old = gateway.describe_data_version
    monkeypatch.setattr(
        gateway,
        "describe_data_version",
        lambda *a, **k: replace(old(*a, **k), source_identity="sha256:" + "1" * 64),
    )
    with pytest.raises(InputConfigurationConflictError, match="源码环境"):
        service.get(ADMIN, saved["id"])


def test新选择创建新配置及分页不改旧快照(configured):
    service, ref, _, _, _ = configured
    first = service.freeze(ADMIN, command(ref))
    second = service.freeze(ADMIN, command(ref, symbols=("000001.SZ",)))
    assert first["configuration_hash"] != second["configuration_hash"]
    page = service.list(ADMIN, limit=1)
    assert len(page["items"]) == 1 and page["next_cursor"]
    assert len(service.list(ADMIN, after=page["next_cursor"], limit=1)["items"]) == 1
    assert service.get(ADMIN, first["id"])["snapshot"] == first["snapshot"]


def test主体容量上限拒绝新配置并允许已有内容重放(configured):
    service, ref, sessions, _, _ = configured
    first = service.freeze(ADMIN, command(ref))
    with sessions() as db, db.begin():
        for number in range(99):
            db.add(
                InputConfiguration(
                    id=f"capacity-{number}",
                    owner_subject=ADMIN.subject,
                    name=f"capacity_{number}",
                    configuration_hash="sha256:" + f"{number:064x}",
                    snapshot_json='{"fixture":"capacity-only"}',
                )
            )
    with pytest.raises(CatalogValidationError, match="100 个"):
        service.freeze(ADMIN, command(ref, name="over_capacity"))
    assert service.freeze(ADMIN, command(ref))["id"] == first["id"]


def testHTTP冻结回读及构建桥接错误不派发任务(configured):
    service, ref, sessions, _, _ = configured
    payload = json.loads(json.dumps(asdict(command(ref)), default=str))
    with client(service) as http:
        options = http.get("/api/v1/data/input-configurations/options")
        assert options.status_code == 200
        available = {
            item["name"] for item in options.json()["items"] if item["declaration_reason"] is None
        }
        assert {"book_to_price", "sma_20d", "rsi_20d", "return_on_equity"} <= available
        response = http.post("/api/v1/data/input-configurations", json=payload)
        assert response.status_code == 200, response.text
        saved = response.json()
        assert http.post("/api/v1/data/input-configurations", json=payload).json()["reused"]
        assert (
            http.get(f"/api/v1/data/input-configurations/{saved['id']}").json()["snapshot"]
            == saved["snapshot"]
        )
        blocked = http.post(f"/api/v1/data/input-configurations/{saved['id']}/materialize")
        assert (
            blocked.status_code == 409
            and blocked.json()["detail"]["code"] == "input_configuration_blocked"
        )
        assert (
            http.post(
                "/api/v1/data/input-configurations", json={**payload, "root": "/tmp"}
            ).status_code
            == 422
        )
        assert (
            http.post(
                "/api/v1/data/input-configurations",
                json={**payload, "required_history_mode": "complete"},
            ).status_code
            == 422
        )
        assert http.get("/api/v1/data/input-configurations?limit=21").status_code == 422
    with client(service, VIEWER) as http:
        assert not http.get("/api/v1/data/input-configurations/options").json()["can_freeze"]
        assert http.post("/api/v1/data/input-configurations", json=payload).status_code == 403
        assert http.get(f"/api/v1/data/input-configurations/{saved['id']}").status_code == 404
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1


def test独立合成complete浏览样本仅冻结配置不获得研究准入(configured):
    service, _, sessions, root, gateway = configured
    versions = create_fixed_data_fixture(root)
    ref = FixedDataBrowser(sessions, gateway, "fixture").register(
        ADMIN,
        item_code="cn_a_daily_bars",
        version_id=versions["complete"],
        label="S02 合成完整历史",
        shared=True,
    )
    result = service.freeze(
        ADMIN,
        command(
            ref,
            start=date(2026, 10, 1),
            end=date(2026, 10, 4),
            required_history_mode="complete",
            revision_view="point_in_time",
            as_of=datetime(2026, 10, 20, 9, tzinfo=UTC),
        ),
    )
    assert result["snapshot"]["data_name"] == "os_fixture_daily_prices"
    assert result["dataset_id"] is None
    with sessions() as db, db.begin():
        db.get(FixedDataAccessReference, ref).shared = False
    with pytest.raises(InputConfigurationConflictError):
        service.materialize(ADMIN, result["id"])


def test固定版本不存在时Dataset失败关闭且不回退自动装配(prepared, record_testsuite_property):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import RawDataRequest
    from wealth_quant.providers.tushare import TushareProvider, tushare_market_layouts

    _, _, _, _, _, ids = prepared
    calls = []

    class Token:
        def resolve(self):
            return "synthetic-no-network"

    class Transport:
        def call(self, endpoint, parameters, **kwargs):
            assert endpoint == "trade_cal"
            calls.append(endpoint)
            first = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
            last = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
            return pa.Table.from_pylist(
                [
                    {
                        "exchange": "SSE",
                        "cal_date": (first + timedelta(days=i)).strftime("%Y%m%d"),
                        "is_open": 1,
                        "pretrade_date": (first + timedelta(days=i - 1)).strftime("%Y%m%d"),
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
    fake_binding = "sha256:" + "0" * 64
    with open_workspace(
        WorkspaceConfig(
            root=ids["root"],
            raw_maximum_age=None,
            data_versions={"daily_prices": fake_binding, "trading_calendar": fake_binding},
        ),
        providers={"tushare": provider},
    ) as opened:
        opened.raw.prepare(
            RawDataRequest("trading_calendar", ("SSE",), date(2026, 9, 1), date(2026, 9, 4))
        )
        count = len(calls)
        from wealth_quant.data import FixedDataInputError

        with pytest.raises(FixedDataInputError) as caught:
            opened.datasets.create(
                "s04_public_probe",
                symbols=["000001.SZ", "600000.SH"],
                start="2026-09-01",
                end="2026-09-04",
                data=["daily_prices"],
                universe="explicit",
                as_of=datetime(2026, 10, 20, 16, tzinfo=UTC),
            )
        assert caught.value.code == "fixed_data_version_unavailable"
        assert len(calls) == count
        record_testsuite_property(
            "wealth_quant_public_dataset_probe",
            json.dumps(
                {
                    "synthetic_only": True,
                    "configured_binding": fake_binding,
                    "missing_version_fails_closed": True,
                    "fallback_source_calls": 0,
                    "data_versions_constrains_automatic_inputs": True,
                }
            ),
        )


def test存在修订B时固定A的Query与Dataset创建恢复选择保持一致(tmp_path, record_testsuite_property):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import Query, RawDataRequest
    from wealth_quant.providers.tushare import TushareProvider, tushare_market_layouts

    root = tmp_path / "synthetic-a-b-contract"
    revision = {"close": 11.0, "at": datetime(2026, 10, 20, 8, tzinfo=UTC)}
    calls = []

    class Token:
        def resolve(self):
            return "synthetic-no-network"

    class Transport:
        def call(self, endpoint, parameters, **kwargs):
            calls.append(endpoint)
            first = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
            last = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
            days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
            if endpoint == "trade_cal":
                return pa.Table.from_pylist(
                    [
                        {
                            "exchange": "SSE",
                            "cal_date": day.strftime("%Y%m%d"),
                            "is_open": 1,
                            "pretrade_date": (day - timedelta(days=1)).strftime("%Y%m%d"),
                        }
                        for day in days
                    ]
                )
            assert endpoint == "daily"
            return pa.Table.from_pylist(
                [
                    {
                        "ts_code": parameters["ts_code"],
                        "trade_date": day.strftime("%Y%m%d"),
                        "open": 10.0,
                        "high": 30.0,
                        "low": 9.0,
                        "close": revision["close"],
                        "pre_close": 10.0,
                        "vol": 2.0,
                        "amount": 3.0,
                    }
                    for day in days
                ]
            )

    provider = TushareProvider(
        token=Token(),
        layouts=tushare_market_layouts(),
        transport=Transport(),
        clock=lambda: revision["at"],
    )
    request = RawDataRequest("daily_prices", ("000001.SZ",), date(2026, 9, 1), date(2026, 9, 4))
    with open_workspace(
        WorkspaceConfig(root=root, raw_maximum_age=None), providers={"tushare": provider}
    ) as opened:
        plan_a = opened.raw.prepare(request)
        version_a = opened.data.publish_raw_plan(plan_a).version.version_id
        calendar = opened.raw.prepare(
            RawDataRequest("trading_calendar", ("SSE",), request.start, request.end)
        )
        calendar_version = opened.data.publish_raw_plan(calendar).version.version_id
        revision.update(close=22.0, at=datetime(2026, 10, 21, 8, tzinfo=UTC))
        plan_b = opened.raw.prepare(request, mode="refresh")
        version_b = opened.data.publish_raw_plan(plan_b).version.version_id
    assert version_a != version_b and plan_a.plan_id != plan_b.plan_id

    gateway = WealthQuantGateway(runtime_root=root)
    query = QuantFixedDataQuery(
        version_id=str(version_a),
        range_field="trade_date",
        range_start=request.start,
        range_end=request.end,
        columns=("symbol", "trade_date", "close", "known_at"),
    )
    fixed_a = gateway.query_data_version(query)
    fixed_b = gateway.query_data_version(replace(query, version_id=str(version_b)))
    assert {row["close"] for row in fixed_a.rows} == {11.0}
    assert {row["close"] for row in fixed_b.rows} == {22.0}
    assert fixed_a.source_identity == fixed_b.source_identity
    count = len(calls)
    with open_workspace(
        WorkspaceConfig(
            root=root,
            raw_maximum_age=None,
            data_versions={"daily_prices": version_a, "trading_calendar": calendar_version},
        ),
        providers={"tushare": provider},
    ) as opened:
        direct = opened.data.query(
            Query(
                data_version_id=version_a,
                revision_view="latest_within_version",
                range_field="trade_date",
                range_start=request.start,
                range_end=request.end,
                columns=query.columns,
                streaming=True,
                batch_rows=256,
                maximum_rows=2000,
            ),
            maximum_scan_bytes=8 * 1024 * 1024,
        )
        with direct.batches as reader:
            direct_rows = pa.Table.from_batches(list(reader), schema=direct.schema).to_pylist()
        assert str(direct.version_id) == fixed_a.version_id
        assert str(direct.query_hash) == fixed_a.query_hash
        assert [
            {
                key: value.isoformat() if isinstance(value, date | datetime) else value
                for key, value in row.items()
            }
            for row in direct_rows
        ] == [dict(row) for row in fixed_a.rows]
        dataset = opened.datasets.create(
            "s06_synthetic_a_b_probe",
            symbols=request.entities,
            start=request.start,
            end=request.end,
            data=("daily_prices",),
            universe="explicit",
            as_of=datetime(2026, 10, 22, 16, tzinfo=UTC),
        )
        dataset.verify()
        actual_versions = {str(v.version_id) for v in dataset.source_versions}
        source_a = {str(s.record.snapshot_id) for s in plan_a.slices}
        source_b = {str(s.record.snapshot_id) for s in plan_b.slices}
        actual_sources = {str(s.snapshot_id) for s in dataset.manifest.sources}
        assert str(version_a) in actual_versions and str(version_b) not in actual_versions
        assert source_a <= actual_sources and not source_b & actual_sources
        assert set(dataset.read("data.daily_prices")["close"].to_pylist()) == {11.0}
        restored = opened.datasets.load(str(dataset.dataset_id))
        selected = restored.select(symbols=request.entities, end=date(2026, 9, 3))
        restored_selected = opened.datasets.load(str(selected.dataset_id))
        assert set(restored_selected.read("data.daily_prices")["close"].to_pylist()) == {11.0}
        assert len(calls) == count
    assert gateway.query_data_version(query) == fixed_a
    record_testsuite_property(
        "wealth_quant_fixed_a_revision_b_probe",
        json.dumps(
            {
                "synthetic_only": True,
                "real_data_acceptance": False,
                "configured_daily_version": str(version_a),
                "revised_daily_version": str(version_b),
                "actual_dataset_versions": sorted(actual_versions),
                "configured_a_sources": sorted(source_a),
                "revised_b_sources": sorted(source_b),
                "actual_dataset_sources": sorted(actual_sources),
                "direct_gateway_query_equal": True,
                "fixed_a_preserved_after_revision": True,
                "fixed_a_close": 11.0,
                "automatic_dataset_close": 11.0,
                "provider_calls_during_dataset": len(calls) - count,
                "dataset_id": str(dataset.dataset_id),
                "selected_dataset_id": str(selected.dataset_id),
                "source_identity": fixed_a.source_identity,
                "data_versions_constrains_automatic_inputs": True,
                "blocked_rounds": [],
            }
        ),
    )
