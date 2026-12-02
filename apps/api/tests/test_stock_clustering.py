import json
from contextlib import nullcontext
from datetime import date, datetime, timedelta
from math import isclose, sin
from statistics import median
from types import SimpleNamespace
from zlib import compress, decompress

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.providers.tushare.market_monitor import EquityListing

from app.api.dependencies.data_platform import get_data_platform_principal
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import stock_clustering as market
from app.main import create_app
from app.models.stock_clustering import StockClusterSnapshot
from app.schemas.market_industry_directory import MarketIndustryDirectoryRead
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead

_DAY = date(2026, 12, 2)


def test_盘后快照可复查且同日只写一次(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'clusters.sqlite'}")
    StockClusterSnapshot.__table__.create(engine)
    db = sessionmaker(engine)
    monkeypatch.setattr(market, "SessionLocal", db)
    market._read_saved.cache_clear()
    market._read_frozen.cache_clear()
    now = datetime(2026, 12, 2, 21, tzinfo=CHINA_TZ)
    clock = SimpleNamespace(now=now)
    source = SimpleNamespace(key="test-source:1", provider=lambda: None)
    days = tuple(_DAY - timedelta(days=i) for i in reversed(range(40)))
    symbols = [f"60000{i}.SH" for i in range(5)]
    beijing = "920001.BJ"
    returns = {}
    for index, day in enumerate(days):
        move = sin(index * 0.6) * 0.025 + 0.004
        records = {symbol: move * (1 + i / 10) for i, symbol in enumerate(symbols[:4])}
        records["600008.SH"] = -sum(records.values())
        records[beijing] = move
        returns[day] = EquityMarketSession(day, records, 0)
    industry = MarketIndustryDirectoryRead.model_validate(
        {
            "status": "ok",
            "as_of": _DAY,
            "level_one": {"BK": "银行"},
            "stocks": {
                code: {"name": f"银行 {i}", "level_one": "BK"} for i, code in enumerate(symbols)
            },
        }
    )
    theme_dates = {
        "CURRENT": _DAY,
        "ALIAS": _DAY,
        "STALE": _DAY - timedelta(days=46),
        "FUTURE": _DAY + timedelta(days=1),
    }
    themes = MarketStockThemeDirectoryRead.model_validate(
        {
            "status": "partial",
            "as_of": _DAY,
            "directory_date": _DAY,
            "configured_themes": 4,
            "checked_themes": 4,
            "themes": {
                code: {
                    "symbol": code,
                    "name": "当前题材"
                    if code == "CURRENT"
                    else "全收益版本"
                    if code == "ALIAS"
                    else code,
                    "membership_date": stamp,
                    "member_count": 4,
                }
                for code, stamp in theme_dates.items()
            },
            "by_stock": {symbol: list(theme_dates) for symbol in symbols[:4]},
        }
    )
    monkeypatch.setattr(market, "now_china", lambda: clock.now)
    monkeypatch.setattr(market, "refresh_lock", lambda *_a, **_kw: nullcontext(True))
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "read_market_calendar", lambda *_: days)
    monkeypatch.setattr(
        market,
        "read_market_listings",
        lambda *_: tuple(
            EquityListing(symbol, days[0], None, f"股票{i}")
            for i, symbol in enumerate([*symbols, beijing])
        ),
    )
    monkeypatch.setattr(market, "read_cached_equity_sessions", lambda *_: returns)
    monkeypatch.setattr(market, "read_industry_directory", lambda *_: industry)
    monkeypatch.setattr(market, "read_stock_theme_directory", lambda *_: themes)
    cluster_stocks = market.cluster_stocks

    def only_sh_sz(sessions, symbols, *args, **kwargs):
        assert beijing not in symbols
        assert all(beijing not in session.returns for session in sessions)
        return cluster_stocks(sessions, symbols, *args, **kwargs)

    monkeypatch.setattr(market, "cluster_stocks", only_sh_sz)

    clock.now = now.replace(hour=14)
    market.refresh_stock_clustering()
    assert market._saved_days(source.key) == []
    clock.now = now
    market.refresh_stock_clustering()
    clock.now += timedelta(minutes=30)
    market.refresh_stock_clustering()
    assert market._saved_days(source.key) == [_DAY]
    with db() as session:
        snapshot = session.scalar(select(StockClusterSnapshot))
        assert snapshot is not None and snapshot.inputs and snapshot.results
        assert snapshot.generated_at.minute == 0
        earlier = market._Snapshot.model_validate_json(decompress(snapshot.results)).model_copy(
            update={"algorithm_version": market.VERSION - 1}
        )
        archived = json.loads(decompress(snapshot.inputs))
        archived["names"][beijing] = "北交所样本"
        archived["classifications"][beijing] = {"themes": []}
        for prices in archived["returns"].values():
            prices[beijing] = 0.2
        session.add(
            StockClusterSnapshot(
                source_key=source.key,
                trade_date=_DAY,
                algorithm_version=market.VERSION - 1,
                generated_at=snapshot.generated_at,
                input_hash=snapshot.input_hash,
                inputs=compress(json.dumps(archived).encode()),
                results=compress(earlier.model_dump_json().encode()),
            )
        )
        session.delete(snapshot)
        session.commit()
    assert market._saved_days(source.key) == []
    earlier_returns = {
        stamp - timedelta(days=40): EquityMarketSession(stamp - timedelta(days=40), row.returns, 0)
        for stamp, row in returns.items()
    }
    monkeypatch.setattr(market, "read_market_calendar", lambda *_: (*earlier_returns, *days))
    monkeypatch.setattr(
        market,
        "read_cached_equity_sessions",
        lambda *_: earlier_returns,
    )
    market.refresh_stock_clustering()
    assert market._saved_days(source.key) == [_DAY]
    with db() as session:
        replay = session.get(StockClusterSnapshot, (source.key, _DAY, market.VERSION))
        assert replay is not None
        replay_input = json.loads(decompress(replay.inputs))
        assert len(replay_input["returns"]) == 80
        assert replay_input["returns"][_DAY.isoformat()] == {
            symbol: value
            for symbol, value in archived["returns"][_DAY.isoformat()].items()
            if symbol != beijing
        }

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:cluster-viewer", frozenset({"viewer"})
    )
    path = "/api/v1/market-monitor/stock-clusters"
    with TestClient(app) as client:
        payload = client.get(
            path, params={"industry": "BK", "theme": "CURRENT", "q": "股票3"}
        ).json()
        assert payload["status"] == "ok" and payload["total"] == 1
        assert payload["coverage"]["clustered"] == 4
        assert payload["coverage"]["eligible"] == 5
        assert payload["coverage"]["checked_themes"] == 2
        assert payload["algorithm_version"] == market.VERSION
        assert payload["trading_days"] == [_DAY.isoformat()]
        row = payload["items"][0]
        assert row["member_count"] == 4
        closing = replay_input["returns"][_DAY.isoformat()]
        market_return = EquityMarketSession(_DAY, closing, 0).equal_weight().return_ratio
        excess = {code: (1 + closing[code]) / (1 + market_return) - 1 for code in symbols[:4]}
        assert isclose(row["excess1"], median(excess.values()))
        assert row["stable_pair_ratio"] == 1
        assert payload["matches"][0]["symbol"] == symbols[3]
        assert payload["matches"][0]["cluster_id"] == row["id"]
        detail = f"{path}/{_DAY}/{row['id']}"
        result = client.get(detail, params={"focus": symbols[3], "limit": 2}).json()
        assert len(result["members"]) == 2
        assert result["members"][0]["symbol"] == symbols[3]
        assert isclose(result["members"][0]["excess1"], excess[symbols[3]])
        by_daily = client.get(
            detail, params={"sort_by": "excess1", "direction": "desc", "limit": 2}
        ).json()
        assert [member["symbol"] for member in by_daily["members"]] == sorted(
            excess, key=excess.__getitem__, reverse=True
        )[:2]
        assert result["members"][0]["themes"] == ["全收益版本", "当前题材"]
        assert result["members"][0]["peer_support"] == 1
        assert result["members"][0]["recent_correlation"] >= 0.22
        assert result["members"][0]["prior_correlation"] >= 0.12
        assert result["members"][0]["earlier_correlation"] > 0.90
        relationships = client.get(
            f"{detail}/relationships", params={"focus": symbols[3], "limit": 2}
        ).json()
        assert relationships["focus"] == symbols[3]
        assert len(relationships["members"]) == 4
        assert len(relationships["matrix_symbols"]) == 2
        own_links = [
            pair for pair in relationships["links"] if symbols[3] in (pair["left"], pair["right"])
        ]
        assert len(own_links) == 3
        assert all(
            pair["recent_observations"] == 20 and pair["earlier_observations"] == 40
            for pair in own_links
        )
        assert relationships["themes"] == {"ALIAS": "全收益版本"}
        assert len(result["summary"]["themes"]) == 1
        assert client.get(path, params={"theme": "ALIAS"}).json()["total"] == 1
        assert len(result["comparison"]) == 4
        params = {"focus": symbols[3], "sort_by": "name", "direction": "asc", "limit": 2}
        first = client.get(detail, params=params).json()
        second = client.get(detail, params=params | {"offset": 2}).json()
        assert first["total"] == second["total"] == 4
        assert [member["symbol"] for member in first["members"] + second["members"]] == symbols[:4]
        assert first["comparison"] == second["comparison"] == result["comparison"]
        assert client.get(path, params={"theme": "FUTURE"}).json()["total"] == 0
        assert client.get(path, params={"q": beijing}).json()["matches"] == []
        assert (
            client.get(path, params={"q": symbols[-1]}).json()["matches"][0]["status"]
            == "insufficient"
        )
        assert client.get(f"{path}/{_DAY}/unknown").status_code == 404
        monkeypatch.setattr(market, "enabled_tushare_source", lambda: None)
        assert client.get(path).json()["status"] == "unconfigured"
        assert client.get(detail).status_code == 404
        assert client.get(f"{detail}/relationships").status_code == 404
    market._read_saved.cache_clear()
    market._read_frozen.cache_clear()
    engine.dispose()


def test_股票聚类列表和详情需要登录():
    with TestClient(create_app()) as client:
        base = "/api/v1/market-monitor/stock-clusters"
        assert client.get(base).status_code == 401
        assert client.get(f"{base}/{_DAY}/unknown").status_code == 401
        assert client.get(f"{base}/{_DAY}/unknown/relationships").status_code == 401


def test_聚类先全量排序再分页且缺值始终置后(monkeypatch):
    groups = {}
    for key, count, excess in (("甲", 30, None), ("乙", 20, -0.04), ("丙", 10, 0.05)):
        summary = market.StockClusterSummary(
            id=key,
            name=key,
            representative="600000.SH",
            representative_name=key,
            member_count=count,
            correlation=0.5,
            excess1=excess,
            excess5=excess,
            excess20=0,
            strength="mixed",
            industries=[],
            themes=[],
            previous_id=None,
            added_count=0,
            removed_count=0,
        )
        groups[key] = market._Group(summary=summary, members=[], added=[], removed=[])
    snapshot = SimpleNamespace(
        trade_date=_DAY,
        previous_trade_date=None,
        generated_at=None,
        algorithm_version=None,
        input_hash=None,
        coverage=None,
        groups=groups,
        stocks={},
        industries=[],
        themes=[],
    )
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(market, "_saved_days", lambda *_: [_DAY])
    monkeypatch.setattr(market, "_load", lambda *_: snapshot)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:cluster-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/stock-clusters"
        overview = client.get(path, params={"include_overview": True, "limit": 1}).json()
        assert len(overview["items"]) == 1
        assert [row["name"] for row in overview["overview"]] == ["甲", "乙", "丙"]
        assert "industries" not in overview["overview"][0]
        for direction, expected in (("asc", ["乙", "丙", "甲"]), ("desc", ["丙", "乙", "甲"])):
            names = []
            for offset in range(3):
                result = client.get(
                    path,
                    params={
                        "sort_by": "excess1",
                        "direction": direction,
                        "offset": offset,
                        "limit": 1,
                    },
                ).json()
                assert result["total"] == 3
                names.append(result["items"][0]["id"])
            assert names == expected
        assert client.get(path, params={"sort_by": "unknown"}).status_code == 422
