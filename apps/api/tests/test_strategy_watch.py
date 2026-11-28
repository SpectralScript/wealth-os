"""策略看板跟踪清单与项目来源的 HTTP 契约。"""

from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.research_projects import router as projects
from app.api.v1.watchlists import router as watchlists
from app.db.session import get_db
from app.models import Exchange, Instrument, Market, Role, User, Watchlist

pytest_plugins = ["tests.test_program_run_execution"]
WATCH = "/api/v1/watchlists"
PROJECTS = "/api/v1/research-projects"


def test_策略证券独立跟踪并形成永久项目来源(database):
    app = FastAPI()
    app.include_router(watchlists, prefix="/api/v1")
    app.include_router(projects, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="researcher")])
    app.dependency_overrides[get_current_user] = lambda: actor

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with Session(database) as db, db.begin():
        market = Market(code="CN", name="中国 A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        assets = [
            Instrument(
                market=market,
                exchange=exchange,
                symbol=symbol,
                name=name,
                instrument_type=kind,
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(2020, 1, 1),
            )
            for symbol, name, kind in [
                ("600000.SH", "测试股票", "stock"),
                ("510300", "测试 ETF", "etf"),
            ]
        ]
        db.add_all(assets)
        db.flush()
        stock, etf = (asset.id for asset in assets)

    def add(client, strategy, instrument):
        return client.post(
            f"{WATCH}/strategies/{strategy}/items", json={"instrument_id": instrument}
        )

    with TestClient(app) as client:
        assert client.get(f"{WATCH}/strategies/C1").json()["targets"] == []
        with Session(database) as db:
            assert db.scalar(select(Watchlist.id)) is None
        assert add(client, "C1", etf).status_code == 422
        assert add(client, "B1", stock).status_code == 422
        added = add(client, "C1", stock)
        assert added.status_code == 200, added.json()
        assert added.json()["targets"][0]["quote_symbol"] == "600000.SH"
        assert add(client, "C1", stock).json() == added.json()
        assert add(client, "B1", etf).json()["targets"][0]["quote_symbol"] == "510300.SH"
        assert client.get(f"{WATCH}/strategies/B2").json()["targets"] == []
        with Session(database) as db, db.begin():
            group_id = db.scalar(select(Watchlist.id).where(Watchlist.strategy_code == "C1"))
            db.get(Instrument, stock).symbol = "600001.SH"
        assert group_id not in {group["id"] for group in client.get(WATCH).json()}
        assert client.patch(f"{WATCH}/{group_id}", json={"name": "其他清单"}).status_code == 404
        assert (
            client.get(f"{WATCH}/strategies/C1").json()["targets"][0]["quote_symbol"] == "600001.SH"
        )

        origin = {"strategy": "C1", "instrument_id": stock}
        command = {
            "title": "突破条件研究",
            "focus": "600001.SH",
            "question": "超额收益能否延续？",
            "strategy_origin": origin,
        }
        headers = {"Idempotency-Key": "board-project"}
        actor.id = "bob"
        assert client.get(f"{WATCH}/strategies/C1").json()["targets"] == []
        assert client.post(PROJECTS, headers=headers, json=command).status_code == 404
        actor.id = "alice"
        created = client.post(PROJECTS, headers=headers, json=command)
        assert created.status_code == 200, created.json()
        record = created.json()
        assert record["strategy_origin"] == origin
        assert client.get(PROJECTS, params={"strategy": "C1"}).json()["items"] == [record]
        assert client.get(PROJECTS, params={"strategy": "B1"}).json()["items"] == []

        path = f"{WATCH}/strategies/C1/items/{stock}"
        assert client.delete(path).json()["targets"] == []
        assert client.delete(path).json()["targets"] == []
        assert client.get(f"{PROJECTS}/{record['id']}").json()["strategy_origin"] == origin
        assert client.post(PROJECTS, headers=headers, json=command).json() == record
        assert (
            client.post(PROJECTS, headers={"Idempotency-Key": "new"}, json=command).status_code
            == 404
        )
