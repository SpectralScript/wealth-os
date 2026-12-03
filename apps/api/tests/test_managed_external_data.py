import ast
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session
from wealth_quant.providers.tushare import TushareProviderError

from app.infrastructure import managed_data
from app.infrastructure.wealth_quant import global_macro, market_monitor
from tests.managed_data_fixtures import seed_managed_source

pytest_plugins = ["tests.test_program_run_execution"]


def test_来源禁用或配置变化后旧缓存不可继续使用(database, monkeypatch):
    schema_read = Mock(return_value=())
    fetch = Mock(side_effect=AssertionError("不应执行公开网站采集"))
    monkeypatch.setattr(managed_data, "SessionLocal", lambda: Session(database))
    monkeypatch.setattr(global_macro, "_read_cache", schema_read)
    monkeypatch.setattr(global_macro, "read_global_quotes", fetch)
    with Session(database) as db:
        source = seed_managed_source(db, "sina_finance", enabled=False)
        db.commit()
        assert global_macro._quotes()[1].status == "unconfigured"
        schema_read.assert_not_called()
        source.enabled = True
        source.lock_version += 1
        db.commit()
        assert global_macro._quotes() == ((), None)
        old_cache_key = schema_read.call_args.args[0]
        source.lock_version += 1
        db.commit()
        assert global_macro._quotes() == ((), None)
        assert schema_read.call_args.args[0] != old_cache_key
        source.enabled = False
        db.commit()
        schema_read.reset_mock()
        assert global_macro._quotes()[1].status == "unconfigured"
        schema_read.assert_not_called()
    fetch.assert_not_called()


def test_TuShare未绑定标准数据的接口在发起调用前被拦截(monkeypatch):
    forwarded = Mock(side_effect=AssertionError("未登记接口不得请求远端"))
    from wealth_quant.providers.tushare import _transport

    monkeypatch.setattr(_transport._OfficialHttpsTushareTransport, "call", forwarded)
    source = market_monitor._Source("fixture", "unused-token", 1)
    provider = source.provider(candidate_endpoints=("unregistered_probe",))
    with pytest.raises(TushareProviderError, match="尚未绑定标准数据"):
        provider.fetch_native("unregistered_probe")
    forwarded.assert_not_called()


def test_Wind未启用时不会回退到其他来源(database, monkeypatch):
    from datetime import date

    from wealth_quant.providers import wind_index

    fetch = Mock(side_effect=AssertionError("不应访问外部来源"))
    monkeypatch.setattr(managed_data, "SessionLocal", lambda: Session(database))
    monkeypatch.setattr(wind_index, "wind_all_a_daily_bars", fetch)
    monkeypatch.setattr(market_monitor, "_market_series", fetch)
    day = date(2026, 11, 27)
    result = market_monitor._wind_series(day, day)
    assert result.status == "unconfigured" and not result.rows
    fetch.assert_not_called()


def test_网站采集只允许从声明的数据适配器接入():
    root = Path(__file__).resolve().parents[1] / "app"
    allowed = {
        "wealth_quant.providers.global_macro": {"infrastructure/wealth_quant/global_macro.py"},
        "wealth_quant.providers.macro_energy": {"infrastructure/wealth_quant/global_macro.py"},
        "wealth_quant.providers.wind_index": {"infrastructure/wealth_quant/market_monitor.py"},
        "wealth_quant.providers.sse_reference": {"infrastructure/wealth_quant/market_monitor.py"},
        "httpx": {"infrastructure/vault_credentials.py", "infrastructure/managed_futu.py"},
        "requests": set(),
        "aiohttp": set(),
        "urllib.request": set(),
        "playwright": set(),
        "selenium": set(),
    }
    tushare_provider_factories = {
        "infrastructure/managed_tushare.py",
        "infrastructure/wealth_quant/gateway.py",
        "infrastructure/wealth_quant/input_configuration.py",
    }
    violations = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "create_provider"
                and relative not in tushare_provider_factories
            ):
                violations.append(f"{relative}:{node.lineno} 来源实例必须通过受管入口装配")
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{item.name}" for item in node.names)]
            elif isinstance(node, ast.Import):
                names = [item.name for item in node.names]
            else:
                continue
            for name in names:
                for prefix, paths in allowed.items():
                    if (name == prefix or name.startswith(prefix + ".")) and relative not in paths:
                        violations.append(f"{relative}:{node.lineno} {name}")
    assert not violations, "请从受管来源适配器接入外部数据：" + "、".join(violations)


def test_固定标准数据不能通过公开观察入口读取(database):
    with (
        Session(database) as db,
        pytest.raises(
            managed_data.DataSourceNotAdmittedError,
            match="固定快照",
        ),
    ):
        managed_data.standard_data_admission("cn_a_daily_bars", db=db)


def test_标准数据导入回执迁移可往返(database):
    import runpy

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    from app.models.source_control import StandardDataImportReceipt

    revision_path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions/20261129_0177_standard_data_imports.py"
    )
    revision = runpy.run_path(str(revision_path))
    table = StandardDataImportReceipt.__table__
    with database.begin() as connection:
        table.drop(connection)
        with Operations.context(MigrationContext.configure(connection)):
            revision["upgrade"]()
            foreign_keys = inspect(connection).get_foreign_keys(table.name)
            assert foreign_keys[0]["referred_table"] == "source_control_connections"
            revision["downgrade"]()
            assert not inspect(connection).has_table(table.name)
            revision["upgrade"]()


@pytest.mark.parametrize(
    "endpoint",
    [
        "stk_mins",
        "stk_auction_o",
        "block_trade",
        "stk_holdertrade",
        "top10_holders",
        "fund_portfolio",
        "etf_basic",
        "etf_share_size",
        "rt_etf_sz_iopv",
        "hk_hold",
        "index_global",
        "us_tradecal",
        "fx_midrate",
        "repo_daily",
    ],
)
def test_固定研究接口须经TuShare来源授权(endpoint):
    managed_data.require_registered_endpoint("tushare", endpoint)
    with pytest.raises(managed_data.DataSourceNotAdmittedError, match="尚未绑定"):
        managed_data.require_registered_endpoint("futu", endpoint)
