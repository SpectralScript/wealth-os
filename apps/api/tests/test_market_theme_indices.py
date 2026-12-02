from datetime import date, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
from wealth_quant.providers.instrument_search import SearchInstrument

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant import (
    market_stock_themes,
    market_structure,
    market_theme_indices,
    strategy_observations,
)
from app.infrastructure.wealth_quant.market_directory_cache import DailyDirectory
from app.main import create_app
from app.schemas.market_monitor import MarketMonitorBar, MarketMonitorSeries
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead
from app.schemas.market_structure import MarketStructureRead, SectorGroupRead


def test题材目录来源局部失败时保留其他市场并标记覆盖缺口(monkeypatch):
    source = SimpleNamespace(key="测试数据源")
    day = date(2026, 11, 27)
    seen = []

    def directory(configured, market, as_of, *, category):
        assert (configured, as_of, category) == (source, day, "主题指数")
        seen.append(market)
        if market == "CSI":
            return None
        if market == "CNI":
            return DailyDirectory(day, (SearchInstrument("index", "980001.CNI", "国证主题样本"),))
        return DailyDirectory(day, ())

    monkeypatch.setattr(market_theme_indices, "read_index_directory", directory)
    monkeypatch.setattr(market_theme_indices, "market_directory_day", lambda: day)
    monkeypatch.setattr(market_theme_indices, "_enabled_source", lambda: source)
    assert market_theme_indices.read_theme_index_catalog(source, day) == (
        {"980001.CNI": "国证主题样本"},
        False,
    )
    assert seen == list(market_theme_indices.INDEX_SEARCH_MARKETS)
    assert market_theme_indices.is_theme_index("980001.CNI", day)
    assert not market_theme_indices.is_theme_index("600000.SH", day)


def test分批补齐主题时未读取的指数仍可展示并保留数据缺口(monkeypatch):
    source = SimpleNamespace(key="测试数据源")
    day = date(2026, 11, 27)
    earlier = day - timedelta(days=7)
    bars = MarketMonitorBar(
        trade_date=day, open=10, high=11, low=9, close=10, previous_close=10, volume=1
    )
    stored = {}
    calls = []
    monkeypatch.setattr(market_theme_indices, "_THEME_REFRESH_BATCH", 1)
    monkeypatch.setattr(
        market_theme_indices,
        "read_cache_batch",
        lambda keys, schema: {
            key: schema.validate_json(stored[key]) for key in keys if key in stored
        },
    )
    monkeypatch.setattr(
        market_theme_indices, "_write_cache", lambda key, value, ttl: stored.update({key: value})
    )

    def series(code, kind, _start, _end, _source):
        calls.append(code)
        return MarketMonitorSeries(
            symbol=code, kind=kind, source="TuShare", status="ok", rows=[bars]
        )

    monkeypatch.setattr(market_theme_indices, "_market_series", series)
    monkeypatch.setattr(
        market_theme_indices,
        "theme_membership_snapshot",
        lambda _source, code, _day: (
            (earlier, {"600000.SH": 100}) if code.endswith(".CNI") else None
        ),
    )
    codes = ("H30184.CSI", "980001.CNI")
    first, pending = market_theme_indices.refresh_theme_observations(
        source, codes, earlier, day, earlier
    )
    assert pending
    assert list(first) == ["H30184.CSI"]
    assert first["H30184.CSI"].membership_date is None

    group = market_structure.project_sector_group(
        (earlier, day),
        dict(zip(codes, ("主题甲", "主题乙"), strict=True)),
        {},
        {code: {} for code in codes},
        {code: {} for code in codes},
        dict.fromkeys(codes),
        {},
        {},
        2,
        len(codes),
    )
    assert [row.symbol for row in group.rows] == list(codes)
    assert all(row.comparison is None for row in group.rows)

    second, pending = market_theme_indices.refresh_theme_observations(
        source, codes, earlier, day, earlier
    )
    assert not pending
    assert calls == list(codes)
    assert second["980001.CNI"].closes == {day: 10}
    assert second["980001.CNI"].prior_members == {"600000.SH"}
    assert list(market_theme_indices.read_theme_observations(source, day, codes)) == list(codes)


def test策略看板按同日期已核对的主题成分关联个股(monkeypatch):
    day = date(2026, 11, 27)
    earlier = day - timedelta(days=1)
    code = "980001.CNI"
    group = SectorGroupRead.model_validate(
        {
            "top_k": 1,
            "catalog_complete": True,
            "rows": [
                {
                    "symbol": code,
                    "name": "国证主题样本",
                    "trade_date": None,
                    "strengths": {},
                    "persistence": {"ranks": [], "ratio": None},
                    "internals": None,
                    "membership_date": earlier,
                },
            ],
        }
    )
    snapshot = MarketStructureRead(
        status="incomplete",
        trade_date=day,
        reference_returns={},
        rank_dates=[],
        industries=SectorGroupRead(top_k=5, rows=[]),
        themes=group,
        styles=[],
    )
    monkeypatch.setattr(
        strategy_observations, "_enabled_source", lambda: SimpleNamespace(key="测试数据源")
    )
    monkeypatch.setattr(
        strategy_observations, "cached_projection", lambda *_args, **_kwargs: ([], "empty")
    )
    monkeypatch.setattr(strategy_observations, "read_market_structure", lambda: (snapshot, False))
    monkeypatch.setattr(
        strategy_observations,
        "read_stock_theme_directory",
        lambda _source: MarketStockThemeDirectoryRead(status="loading"),
    )
    observation = market_theme_indices.ThemeIndexObservation(
        closes={},
        membership_date=earlier,
        members={"600000.SH"},
        prior_members=set(),
    )
    monkeypatch.setattr(
        strategy_observations,
        "read_theme_observations",
        lambda _source, _day, _codes: {code: observation},
    )

    result = strategy_observations.read_event_board("600000.SH")
    assert result.theme_status == "ok"
    assert result.scanned_themes == result.configured_themes == 1
    assert [row.theme.symbol for row in result.themes] == [code]

    observation.membership_date = day
    result = strategy_observations.read_event_board("600000.SH")
    assert result.theme_status == "partial"
    assert result.scanned_themes == 0
    assert result.themes == []


def test同一股票可关联多个题材且屏蔽无效快照():
    day = date(2026, 11, 27)
    prior = day - timedelta(days=3)
    one, two, future = "H30184.CSI", "980001.CNI", "980002.CNI"
    dates = {one: day, two: prior, future: day + timedelta(days=1)}
    group = SectorGroupRead.model_validate(
        {
            "top_k": 2,
            "catalog_complete": True,
            "rows": [
                {
                    "symbol": code,
                    "name": f"题材{code}",
                    "trade_date": None,
                    "strengths": {},
                    "persistence": {"ranks": [], "ratio": None},
                    "internals": None,
                    "membership_date": dates[code],
                }
                for code in (one, future, two)
            ],
        }
    )
    memberships = {
        code: market_theme_indices.ThemeIndexObservation(
            closes={},
            membership_date=dates[code],
            members={"600000.SH", "00700.HK"},
            prior_members={"600001.SH"},
        )
        for code in dates
    }
    directory = market_stock_themes.build_stock_theme_directory(
        day, group, memberships, stock_codes={"600000.SH", "600001.SH"}
    )
    assert directory.status == "partial"
    assert directory.checked_themes == 2
    assert directory.configured_themes == 3
    assert directory.by_stock == {"600000.SH": [two, one]}
    selected = market_stock_themes.stock_theme_memberships(directory, "600000.SH")
    assert [(row.symbol, row.membership_date) for row in selected.items] == [
        (two, prior),
        (one, day),
    ]
    assert market_stock_themes.stock_theme_memberships(directory, "600001.SH").items == []


def test个股题材目录按来源隔离且过期目录标记待核对(monkeypatch):
    day = date(2026, 11, 27)
    source = SimpleNamespace(key="来源一")
    other = SimpleNamespace(key="来源二")
    cache = {}
    monkeypatch.setattr(
        market_stock_themes, "_write_cache", lambda key, data, ttl: cache.update({key: data})
    )
    monkeypatch.setattr(
        market_stock_themes,
        "_read_cache",
        lambda key, schema: schema.validate_json(cache[key]) if key in cache else None,
    )
    monkeypatch.setattr(market_stock_themes, "market_directory_day", lambda: day)
    group = SectorGroupRead(top_k=1, rows=[], catalog_complete=True)
    market_stock_themes.publish_stock_theme_directory(source, day, group, {}, stock_codes=set())
    assert market_stock_themes.read_stock_theme_directory(source).status == "ok"
    assert market_stock_themes.read_stock_theme_directory(other).status == "loading"
    monkeypatch.setattr(
        market_stock_themes, "market_directory_day", lambda: day + timedelta(days=1)
    )
    assert market_stock_themes.read_stock_theme_directory(source).status == "partial"


def test股票题材目录需要行情查看权限并推进未完成的关联(monkeypatch):
    directory = MarketStockThemeDirectoryRead(status="partial", as_of=date(2026, 11, 27))
    calls = []
    monkeypatch.setattr(market_monitor, "read_market_stock_theme_directory", lambda: directory)
    monkeypatch.setattr(market_monitor, "refresh_market_structure", lambda: calls.append(True))
    app = create_app()
    route = "/api/v1/market-monitor/stock-theme-directory"
    with TestClient(app) as client:
        assert client.get(route).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "user:theme-test", frozenset({"viewer"})
        )
        assert client.get(route).json()["status"] == "partial"
    assert calls == [True]
