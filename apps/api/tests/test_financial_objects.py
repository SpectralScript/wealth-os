"""证券目录与历史分类只使用登记和相应可知时点。"""

from datetime import UTC, date, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.markets import router
from app.db.session import get_db
from app.domain.financial_objects import study_product_matches
from app.models.market import Exchange, Instrument, InstrumentClassification, Market

pytest_plugins = ["tests.test_program_run_execution"]


def test_按类型区分交易证券及取用同一规则(database):
    app = FastAPI()
    app.include_router(router)

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with Session(database) as db, db.begin():
        market = Market(code="CN", name="中国 A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        for name, raw in (
            ("股票", "stock"),
            ("ETF", " exchange_traded_fund "),
            ("指数", "index"),
            ("基金", "fund"),
            ("未分类样本", "unknown_from_import"),
        ):
            stock = Instrument(
                market=market,
                exchange=exchange,
                symbol=f"{len(raw)}.{raw.strip()}",
                name=name,
                instrument_type=raw,
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(2020, 1, 1),
            )
            db.add(stock)
        beijing = Exchange(market=market, code="BSE", name="北京证券交易所")
        for code, name, kind in (("920001", "北交所样本", "stock"), ("899050", "北证 50", "index")):
            db.add(
                Instrument(
                    market=market,
                    exchange=beijing,
                    symbol=code,
                    name=name,
                    instrument_type=kind,
                    lot_size=100,
                    tick_size="0.01",
                    listing_status="listed",
                    listed_on=date(2021, 11, 15),
                )
            )
    client = TestClient(app)
    items = {
        row["name"]: row["research_object"] for row in client.get("/instruments").json()["items"]
    }
    assert (
        items["ETF"]["trading_access"] == "direct"
        and "constituents" in items["ETF"]["capabilities"]
    )
    assert (
        items["指数"]["trading_access"] == "none"
        and "market_series" in items["指数"]["capabilities"]
    )
    assert items["基金"]["trading_access"] == "unverified"
    assert items["股票"]["role"] == items["ETF"]["role"] == items["基金"]["role"] == "security"
    assert items["指数"]["role"] == "index"
    assert {"北交所样本", "北证 50"}.isdisjoint(items)
    assert client.get("/instruments/CN/920001/profile").json()["detail"] == "暂不支持北交所股票"
    assert client.get("/instruments/CN/920001.BJ/profile").json()["detail"] == "暂不支持北交所股票"
    assert client.get("/instruments/CN/899050").status_code == 404
    securities = client.get("/instruments", params={"role": "security", "limit": 1}).json()
    assert securities["total"] == 3 and securities["has_next"]
    assert securities["items"][0]["research_object"]["role"] == "security"
    assert client.get("/instruments", params={"kind": "etf", "role": "index"}).json()["total"] == 0
    assert client.get("/instruments", params={"role": "unclassified"}).json()["total"] == 1
    result = client.get("/instruments", params={"kind": "etf"}).json()
    assert result["total"] == 1 and result["items"][0]["name"] == "ETF"
    assert client.get("/instruments", params={"kind": "company"}).json()["total"] == 0
    assert study_product_matches(" exchange_traded_fund ", "sector_etf")
    assert not study_product_matches("fund", "sector_etf")
    assert not study_product_matches("index", "sector_etf")


def test_行业归属按生效时间及当时可知的修订读取(database):
    app = FastAPI()
    app.include_router(router)

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with Session(database) as db, db.begin():
        market = Market(code="CN", name="中国 A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        stock = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000",
            name="测试股票",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
            listed_on=date(2020, 1, 1),
        )
        db.add(stock)
        db.flush()
        identifier = stock.id
        for month, name in ((1, "原分类"), (3, "事后更正")):
            db.add(
                InstrumentClassification(
                    instrument=stock,
                    scheme="申万",
                    level=1,
                    name=name,
                    provider_code="fixture",
                    source_hash=str(month) * 64,
                    valid_from=date(2024, 1, 1),
                    known_at=datetime(2024, month, 1, tzinfo=UTC),
                    ingested_at=datetime(2025, 1, 1, tzinfo=UTC),
                )
            )
    client = TestClient(app)
    path = f"/financial-objects/instruments/{identifier}"
    old = client.get(path, params={"as_of": "2024-02-01"}).json()
    assert old["object"]["kind"] == "stock"
    assert [row["object"]["name"] for row in old["memberships"]] == ["原分类"]
    revised = client.get(
        path, params={"as_of": "2024-02-01", "known_at": "2024-04-01T00:00:00Z"}
    ).json()
    assert [row["object"]["name"] for row in revised["memberships"]] == ["事后更正"]
    assert client.get(path, params={"as_of": "2023-09-01"}).json()["memberships"] == []
    assert client.get(path, params={"as_of": "2019-12-31"}).status_code == 404
    assert (
        client.get(path, params={"as_of": "2024-02-01", "known_at": "2024-02-01"}).status_code
        == 422
    )
