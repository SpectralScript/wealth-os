from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor
from app.application.source_control_contracts import CatalogPrincipal
from app.main import create_app
from app.schemas.instrument_market_details import InstrumentMarketDetailRead
from app.schemas.market_activity import MarketActivityRead
from app.schemas.market_breadth import MarketBreadthHistoryRead, MarketBreadthRead
from app.schemas.market_direction import MarketDirectionRead
from app.schemas.market_environment import MarketEnvironmentRead
from app.schemas.market_monitor import MarketMonitorSeries
from app.schemas.market_risk import MarketRiskRead
from app.schemas.market_sentiment import MarketSentimentRead
from app.schemas.market_structure import MarketStructureRead, SectorGroupRead


def test_market_series_requires_authentication():
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/market-monitor/environment/examples").status_code == 401
        assert client.get("/api/v1/market-monitor/environment/simulation").status_code == 401
        assert client.get("/api/v1/market-monitor/environment/intraday").status_code == 401
        assert client.get("/api/v1/market-monitor/environment").status_code == 401
        assert client.get("/api/v1/market-monitor/risk").status_code == 401
        assert client.get("/api/v1/market-monitor/sentiment").status_code == 401
        assert client.get("/api/v1/market-monitor/structure").status_code == 401
        assert client.get("/api/v1/market-monitor/activity").status_code == 401
        assert client.get("/api/v1/market-monitor/breadth").status_code == 401
        assert client.get("/api/v1/market-monitor/breadth/history").status_code == 401
        assert client.get("/api/v1/market-monitor/direction").status_code == 401
        assert client.get("/api/v1/market-monitor/series/stock/600000.SH").status_code == 401
        assert (
            client.get("/api/v1/market-monitor/details/stock/600000.SH/profile").status_code == 401
        )


def test教育实例接口独立读取固定案例并保留未知状态(monkeypatch):
    def forbidden():
        raise AssertionError("案例不应读取收盘快照")

    monkeypatch.setattr(market_monitor, "read_market_environment", forbidden)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/environment/examples")

    assert response.status_code == 200
    cases = response.json()
    assert [case["id"] for case in cases] == [
        "defensive_divergence",
        "technology_rebound",
        "communication_leadership",
    ]
    assert [case["hypothesis"] for case in cases] == [None, "M4", "M2"]
    assert all(case["market"] == "M0" for case in cases)
    assert all(case["opportunities"]["source"] == "simulation" for case in cases)
    assert all(case["opportunities"]["priorities"] == [] for case in cases)


def test策略路由模拟使用独立场景并校验选项(monkeypatch):
    def forbidden():
        raise AssertionError("模拟器不应读取收盘快照")

    monkeypatch.setattr(market_monitor, "read_market_environment", forbidden)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        path = "/api/v1/market-monitor/environment/simulation"
        initial = client.get(path)
        veto = client.get(path, params={"risk": "extreme"})
        invalid = client.get(path, params={"market": "M8"})

    assert initial.status_code == veto.status_code == 200
    assert invalid.status_code == 422
    assert initial.json()["priorities"] == ["A", "B", "E"]
    assert initial.json()["source"] == "simulation"
    assert veto.json()["summary"] == "veto"
    assert veto.json()["priorities"] == []
    assert [row["score"] for row in veto.json()["rows"]] == [
        row["score"] for row in initial.json()["rows"]
    ]


def test市场环境分类从快照返回并在后台更新(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_environment",
        lambda: (MarketEnvironmentRead(status="loading"), True),
    )
    monkeypatch.setattr(
        market_monitor, "refresh_market_environment", lambda: calls.append("refresh")
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/environment")
    assert response.status_code == 200
    assert response.json() == {
        "status": "loading",
        "trade_date": None,
        "model_version": None,
        "engine_version": None,
        "state": None,
    }
    assert calls == ["refresh"]


def test市场风险异步刷新并单独返回快照(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_risk",
        lambda: (MarketRiskRead(status="loading", rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_risk", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/risk")
    assert response.status_code == 200
    assert response.json() == {
        "status": "loading",
        "target_date": None,
        "benchmark_symbol": "000985.CSI",
        "rules": None,
        "rows": [],
    }
    assert calls == ["refresh"]


def test市场情绪从快照读取并在后台补齐(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_sentiment",
        lambda: (MarketSentimentRead(status="loading", trading_days=[], rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_sentiment", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/sentiment")
    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert calls == ["refresh"]


def test市场活跃度从快照返回并后台更新(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_activity",
        lambda: (
            MarketActivityRead(
                status="loading", industry_status="loading", trading_days=[], rows=[]
            ),
            True,
        ),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_activity", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/activity")
    assert response.status_code == 200
    assert response.json()["industry_status"] == "loading"
    assert calls == ["refresh"]


def test板块结构保留独立排名分组并后台更新(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_structure",
        lambda: (
            MarketStructureRead(
                status="loading",
                reference_returns={},
                rank_dates=[],
                industries=SectorGroupRead(top_k=5, rows=[]),
                themes=SectorGroupRead(top_k=2, rows=[]),
                styles=[],
            ),
            True,
        ),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_structure", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/structure")
    assert response.status_code == 200
    assert response.json()["industries"]["top_k"] == 5
    assert response.json()["themes"]["top_k"] == 2
    assert calls == ["refresh"]


def test市场广度返回已有状态并在后台补历史(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_breadth",
        lambda: (MarketBreadthRead(status="loading", rows=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_breadth", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/breadth")
    assert response.status_code == 200
    assert response.json()["status"] == "loading" and response.json()["rows"] == []
    assert calls == ["refresh"]


def test市场趋势支持异步刷新和空快照(monkeypatch):
    calls = []
    monkeypatch.setattr(
        market_monitor,
        "read_market_direction",
        lambda: (MarketDirectionRead(status="loading", rows=[], comparisons=[]), True),
    )
    monkeypatch.setattr(market_monitor, "refresh_market_direction", lambda: calls.append("refresh"))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/direction")
    assert response.status_code == 200
    assert response.json()["comparisons"] == []
    assert calls == ["refresh"]


def test市场广度历史限定对照基准并保留空数据(monkeypatch):
    monkeypatch.setattr(
        market_monitor,
        "read_market_breadth_history",
        lambda symbol: (
            MarketBreadthHistoryRead(
                status="loading",
                target_date=None,
                benchmark_symbol=symbol,
                trading_days=[],
                rows=[],
                benchmark=[],
            ),
            False,
        ),
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        url = "/api/v1/market-monitor/breadth/history"
        assert client.get(url, params={"symbol": "bad"}).status_code == 422
        response = client.get(url, params={"symbol": "000300.SH"})
    assert response.status_code == 200
    assert response.json()["benchmark_symbol"] == "000300.SH"
    assert response.json()["trading_days"] == []


def test_market_series_passes_a_bounded_range_to_the_provider(monkeypatch):
    def fake_series(symbol, kind, days):
        assert (symbol, kind, days) == ("510300.SH", "fund", 30)
        return MarketMonitorSeries(
            symbol=symbol, kind=kind, source="TuShare", status="empty", rows=[]
        )

    monkeypatch.setattr(market_monitor, "market_series", fake_series)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/market-monitor/series/fund/510300.SH?days=30")
        assert response.status_code == 200
        assert response.json()["status"] == "empty"
        assert (
            client.get("/api/v1/market-monitor/series/fund/510300.SH?days=366").status_code == 422
        )
        assert (
            client.get("/api/v1/market-monitor/series/stock/881001.WI?days=30").status_code == 422
        )


def test详情接口只允许已声明的数据分区(monkeypatch):
    def detail(symbol, kind, section):
        assert (symbol, kind, section) == ("000300.SH", "index", "reports")
        return InstrumentMarketDetailRead(status="empty")

    monkeypatch.setattr(market_monitor, "market_instrument_detail", detail)
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-viewer", frozenset({"viewer"})
    )
    with TestClient(app) as client:
        base = "/api/v1/market-monitor/details"
        assert client.get(f"{base}/index/000300.SH/reports").json()["status"] == "empty"
        assert client.get(f"{base}/index/000300.SH/other").status_code == 422
        assert client.get(f"{base}/fund/881001.WI/profile").status_code == 422
