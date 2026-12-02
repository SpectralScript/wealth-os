from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
from wealth_quant.providers.tushare.market_industries import ShenwanStockMembership
from wealth_quant.providers.tushare.market_monitor import EquityListing

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant import market_industry_directory
from app.infrastructure.wealth_quant.market_industry_directory import (
    _build_directory,
    directory_members,
    stock_industry,
)
from app.main import create_app
from app.schemas.market_industry_directory import IndustryLevelTwoRead, MarketIndustryDirectoryRead


def test股票目录按生效日关联两级并保留缺失和冲突():
    day = date(2026, 11, 27)
    old = date(2020, 1, 1)
    first, second, other = "801010.SI", "801016.SI", "801015.SI"
    third = "801030.SI"
    nodes = {
        second: IndustryLevelTwoRead(
            code=second, name="种植业", parent_code=first, index_published=True
        ),
        other: IndustryLevelTwoRead(
            code=other, name="渔业", parent_code=first, index_published=False
        ),
    }
    listings = tuple(
        EquityListing(symbol, old, None, symbol)
        for symbol in ("600001.SH", "600002.SH", "600003.SH", "600004.SH", "900901.SH")
    ) + (EquityListing("600005.SH", old, day),)
    history = (
        ShenwanStockMembership("600001.SH", first, other, old, day),
        ShenwanStockMembership("600001.SH", first, second, day, None),
        ShenwanStockMembership("600002.SH", first, second, old, None),
        ShenwanStockMembership("600002.SH", first, other, old, None),
        ShenwanStockMembership("600003.SH", first, second, old, None),
        ShenwanStockMembership("600003.SH", third, None, old, None),
    )
    snapshot = _build_directory(
        day, {first: "农林牧渔", third: "基础化工"}, nodes, history, listings, complete=True
    )
    assert set(snapshot.stocks) == {"600001.SH", "600002.SH", "600003.SH", "600004.SH"}
    assert directory_members(snapshot, level=2) == {second: {"600001.SH"}}
    assert stock_industry(snapshot, "600001.SH").level_two_name == "种植业"
    assert stock_industry(snapshot, "600002.SH").level_one_name == "农林牧渔"
    assert stock_industry(snapshot, "600002.SH").level_two is None
    assert stock_industry(snapshot, "600003.SH").status == "unclassified"
    assert snapshot.stocks["600004.SH"].level_one is None


def test股票行业目录仅供有权限账户读取(monkeypatch):
    directory = MarketIndustryDirectoryRead(status="partial", as_of=date(2026, 11, 27))
    batches = []
    monkeypatch.setattr(market_monitor, "read_market_industry_directory", lambda: directory)
    monkeypatch.setattr(
        market_monitor, "refresh_market_industry_directory", lambda: batches.append(True)
    )
    app = create_app()
    path = "/api/v1/market-monitor/industry-directory"
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:industry", frozenset({"viewer"})
        )
        assert client.get(path).json()["as_of"] == "2026-11-27"
    assert batches == [True]


def test禁用或无权限的行业来源保留明确状态(monkeypatch):
    source = SimpleNamespace(key="行业来源验收")
    day = date(2026, 11, 27)
    storage = {}
    monkeypatch.setattr(market_industry_directory, "enabled_tushare_source", lambda: None)
    assert market_industry_directory.read_market_industry_directory().status == "unconfigured"

    def deny(*_args):
        raise TushareProviderError(
            kind=TushareErrorKind.PERMISSION,
            endpoint="index_classify",
            parameters={},
            action="缺少申万行业权限。",
            retryable=False,
        )

    monkeypatch.setattr(market_industry_directory, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market_industry_directory, "read_subindustries", deny)
    monkeypatch.setattr(
        market_industry_directory,
        "_write_cache",
        lambda key, value, _ttl: storage.update({key: value}),
    )
    monkeypatch.setattr(
        market_industry_directory,
        "_read_cache",
        lambda key, schema: schema.validate_json(storage[key]) if key in storage else None,
    )
    with pytest.raises(TushareProviderError):
        market_industry_directory.refresh_industry_directories(source, day, day, {})
    directory = market_industry_directory.read_market_industry_directory()
    assert directory.status == "permission"
    assert directory.stocks == {}
