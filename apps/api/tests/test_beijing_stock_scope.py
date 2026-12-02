from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient
from wealth_quant.providers.instrument_search import SearchInstrument

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant import market_instrument_search
from app.infrastructure.wealth_quant.market_board_scope import beijing_only_themes
from app.infrastructure.wealth_quant.market_directory_cache import DailyDirectory
from app.main import create_app
from app.schemas.instrument_market_details import (
    BoardConstituentsRead,
    InstrumentMarketDetailRead,
)
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead

_SH = "600000.SH"
_BJ = "920001.BJ"
_MIXED = "930101.CSI"
_PURE = "930102.CSI"
_DAY = date(2026, 12, 2)


def test_只按完整核验成分认定纯北交所板块():
    directory = MarketStockThemeDirectoryRead.model_validate(
        {
            "status": "partial",
            "themes": {
                symbol: {
                    "symbol": symbol,
                    "name": symbol,
                    "membership_date": _DAY,
                    "member_count": size,
                }
                for symbol, size in [(_PURE, 1), (_MIXED, 2), ("930103.CSI", 2), ("930104.CSI", 0)]
            },
            "by_stock": {_SH: [_MIXED], _BJ: [_PURE, _MIXED, "930103.CSI"]},
        }
    )
    assert beijing_only_themes(directory) == {_PURE}


def test_搜索仅显示沪深股票与保留的指数(monkeypatch):
    monkeypatch.setattr(
        market_instrument_search, "_enabled_source", lambda: SimpleNamespace(key="test")
    )
    monkeypatch.setattr(market_instrument_search, "beijing_only_boards", lambda *_: {_PURE})
    monkeypatch.setattr(
        market_instrument_search,
        "_stock_search_section",
        lambda *_: DailyDirectory(
            _DAY,
            (
                SearchInstrument("stock", _SH, "股票样本"),
                SearchInstrument("stock", _BJ, "股票样本"),
            ),
        ),
    )
    monkeypatch.setattr(
        market_instrument_search,
        "read_index_directory",
        lambda *_: DailyDirectory(
            _DAY,
            (
                SearchInstrument("index", _MIXED, "板块样本"),
                SearchInstrument("index", _PURE, "板块样本"),
                SearchInstrument("index", "899050.BJ", "北证 50"),
            ),
        ),
    )
    assert [
        item.symbol
        for item in market_instrument_search.search_market_instruments("样本", "stock").items
    ] == [_SH]
    assert [
        item.symbol
        for item in market_instrument_search.search_market_instruments("样本", "index").items
    ] == [_MIXED]
    assert not market_instrument_search.search_market_instruments("899050", "index").items


def test_混合指数完整显示北交所成分而个股详情和纯北交所指数受限(monkeypatch):
    selected = [
        {"symbol": _SH, "name": "沪市样本", "weight": 0.8},
        {"symbol": _BJ, "name": "北交所样本", "weight": 0.2},
    ]
    monkeypatch.setattr(
        market_monitor, "enabled_tushare_source", lambda: SimpleNamespace(key="test")
    )
    monkeypatch.setattr(market_monitor, "beijing_only_boards", lambda *_: {_PURE})

    def detail(symbol, kind, section, **_kwargs):
        assert (symbol, kind, section) == (_MIXED, "index", "reports")
        return InstrumentMarketDetailRead(status="ok", constituents=selected, constituent_count=2)

    monkeypatch.setattr(market_monitor, "market_instrument_detail", detail)
    monkeypatch.setattr(
        market_monitor,
        "read_sector_board",
        lambda kind, symbol: BoardConstituentsRead(
            status="ok",
            constituent_count=2,
            constituents=selected,
        ),
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:scope-check", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        base = "/api/v1/market-monitor"
        result = client.get(f"{base}/constituents/{_MIXED}").json()
        assert [(row["symbol"], row["weight"]) for row in result["constituents"]] == [
            (_SH, 0.8),
            (_BJ, 0.2),
        ]
        assert (
            client.get(f"{base}/boards/theme/{_MIXED}/constituents").json()["constituents"][1][
                "symbol"
            ]
            == _BJ
        )
        for path in (
            f"/details/stock/{_BJ}/profile",
            f"/series/stock/{_BJ}/history",
            f"/environment/local/{_BJ}",
            f"/strategy-observations/{_BJ}/peers",
            f"/futu/minute-availability/{_BJ}?kind=stock",
        ):
            response = client.get(f"{base}{path}")
            assert response.status_code == 422 and response.json()["detail"] == "暂不支持北交所股票"
        for path in (
            "/constituents/899050.BJ",
            "/series/index/899050.BJ/history",
            f"/boards/theme/{_PURE}/constituents",
            f"/series/index/{_PURE}/history",
            "/listing-boards/beijing",
        ):
            assert client.get(f"{base}{path}").status_code == 404
