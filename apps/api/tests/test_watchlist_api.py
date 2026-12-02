from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import watchlists
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Watchlist, WatchlistItem
from app.schemas.market_stock_group import (
    StockGroupMarketRead,
    StockGroupMemberRead,
    StockGroupPointRead,
    StockGroupStructureRead,
)
from app.schemas.market_structure import SectorGroupRead


@contextmanager
def build_api_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "长期投资者",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_watchlists_require_authentication() -> None:
    with build_api_client() as client:
        response = client.get("/api/v1/watchlists")
        assert client.get("/api/v1/watchlists/market-favorites").status_code in {401, 403}

    assert response.status_code in {401, 403}


def test_行情对象按类型与账号独立收藏且分组变更同步() -> None:
    with build_api_client() as client:
        owner = auth_headers(register_user(client, "favorite-owner@example.com"))
        visitor = auth_headers(register_user(client, "favorite-visitor@example.com"))
        groups = "/api/v1/watchlists"
        base = f"{groups}/market-favorites"
        default = client.get(groups, headers=owner).json()[0]
        saved_stock = client.patch(
            f"{groups}/{default['id']}", headers=owner,
            json={
                "add_stock_symbols": ["600000.SH"],
                "stock_display_names": {"600000.SH": "浦发银行"},
            },
        )
        assert saved_stock.json()["items"][0]["display_name"] == "浦发银行"
        group = client.post(groups, headers=owner, json={"name": "研究分组"}).json()
        group_url = f"{base}/stock-group/{group['id']}"
        assert client.put(group_url, headers=visitor, json={"name": "研究分组"}).status_code == 404
        assert client.put(
            f"{base}/stock-group/{default['id']}", headers=owner, json={"name": "自选股"},
        ).status_code == 422
        saved_group = client.put(group_url, headers=owner, json={"name": "客户端名称"})
        assert saved_group.json()["name"] == "研究分组"
        market_board = f"{base}/market-board"
        saved_board = client.put(f"{market_board}/STAR", headers=owner, json={"name": "科创板"})
        assert saved_board.json()["symbol"] == "star"
        unknown_board = client.put(f"{market_board}/other", headers=owner, json={"name": "不存在"})
        assert unknown_board.status_code == 422

        index_url = f"{base}/index/801780.si"
        index = client.put(index_url, headers=owner, json={"name": "银行指数"}).json()
        assert index["symbol"] == "801780.SI"
        assert client.put(index_url, headers=owner, json={"name": "重复收藏"}).json() == index
        assert client.put(
            f"{base}/industry/801780.SI", headers=owner, json={"name": "银行板块"},
        ).status_code == 200
        assert client.get(base, headers=visitor).json() == []
        assert client.delete(index_url, headers=visitor).status_code == 204
        assert {row["kind"] for row in client.get(base, headers=owner).json()} == {
            "industry", "index", "stock-group", "market-board",
        }
        group_path = f"{groups}/{group['id']}"
        assert client.patch(group_path, headers=owner, json={"name": "新分组名"}).status_code == 200
        assert any(row["name"] == "新分组名" for row in client.get(base, headers=owner).json())
        assert client.delete(group_path, headers=owner).status_code == 204
        assert client.delete(index_url, headers=owner).status_code == 204
        assert {row["kind"] for row in client.get(base, headers=owner).json()} == {
            "industry", "market-board",
        }


def test_watchlists_are_scoped_to_current_user() -> None:
    with build_api_client() as client:
        first_user = register_user(client, "first-watchlist@example.com")
        second_user = register_user(client, "second-watchlist@example.com")

        created = client.post(
            "/api/v1/watchlists",
            headers=auth_headers(first_user),
            json={"name": "核心持仓", "description": "长期跟踪"},
        )
        first_list = client.get("/api/v1/watchlists", headers=auth_headers(first_user))
        second_list = client.get("/api/v1/watchlists", headers=auth_headers(second_user))

    assert created.status_code == 201
    assert first_list.status_code == 200
    assert second_list.status_code == 200
    assert [item["name"] for item in first_list.json()] == ["自选股", "核心持仓"]
    assert [item["name"] for item in second_list.json()] == ["自选股"]
    assert first_list.json()[0]["id"] != second_list.json()[0]["id"]


def test默认自选股自动补建并且只能编辑成分() -> None:
    with build_api_client() as client:
        account = register_user(client, "default-watchlist@example.com")
        headers = auth_headers(account)
        endpoint = "/api/v1/watchlists"
        with contextmanager(app.dependency_overrides[get_db])() as db:
            db.execute(delete(Watchlist).where(Watchlist.user_id == account["user"]["id"]))
            db.add(Watchlist(user_id=account["user"]["id"], name="旧股组"))
            db.commit()

        default, custom = client.get(endpoint, headers=headers).json()
        assert default["name"] == "自选股"
        assert default["is_default"] is True
        assert custom["is_default"] is False
        path = f"{endpoint}/{default['id']}"
        assert client.delete(path, headers=headers).status_code == 409
        assert client.patch(path, headers=headers, json={"name": "更名"}).status_code == 422
        assert client.post(endpoint, headers=headers, json={"name": " 自选股 "}).status_code == 422
        assert client.patch(
            f"{endpoint}/{custom['id']}", headers=headers, json={"name": "自选股"}
        ).status_code == 422
        updated = client.patch(path, headers=headers, json={"add_stock_symbols": ["920001.BJ"]})
        assert updated.status_code == 422
        assert updated.json()["detail"] == "暂不支持北交所股票"
        updated = client.patch(path, headers=headers, json={"add_stock_symbols": ["600000.SH"]})
        assert updated.status_code == 200
        refreshed = client.get(endpoint, headers=headers).json()[0]
        assert refreshed["id"] == default["id"]
        assert [item["symbol"] for item in refreshed["items"]] == ["600000.SH"]


def test_旧自选保留记录并依板块成分范围展示() -> None:
    with build_api_client() as client:
        account = register_user(client, "beijing-watchlist@example.com")
        headers = auth_headers(account)
        endpoint = "/api/v1/watchlists"
        default = client.get(endpoint, headers=headers).json()[0]
        owner = account["user"]["id"]
        with contextmanager(app.dependency_overrides[get_db])() as db:
            db.add(WatchlistItem(watchlist_id=default["id"], market="CN", symbol="920001.BJ"))
            db.add_all([
                Watchlist(
                    user_id=owner, name=name,
                    items=[WatchlistItem(market="CN", symbol=code) for code in symbols],
                )
                for name, symbols in (
                    ("旧北交板块", ["920001.BJ"]), ("旧混合板块", ["600000.SH", "920001.BJ"]),
                )
            ])
            db.commit()
        rows = {row["name"]: row["items"] for row in client.get(endpoint, headers=headers).json()}
        assert rows["自选股"] == []
        assert "旧北交板块" not in rows
        assert {row["symbol"] for row in rows["旧混合板块"]} == {"600000.SH", "920001.BJ"}
        assert client.post(endpoint, headers=headers, json={
            "name": "新北交板块", "stock_symbols": ["920001.BJ"],
        }).status_code == 404
        with contextmanager(app.dependency_overrides[get_db])() as db:
            assert db.get(Watchlist, default["id"]).items[0].symbol == "920001.BJ"


def test多股组独立保存并允许原子编辑成分() -> None:
    with build_api_client() as client:
        headers = auth_headers(register_user(client, "group-editor@example.com"))
        original = client.post(
            "/api/v1/watchlists",
            headers=headers,
            json={
                "name": "趋势观察",
                "stock_symbols": ["600000.SH", "000001.SZ", "000001.SZ"],
            },
        ).json()
        second = client.post(
            "/api/v1/watchlists", headers=headers, json={"name": "防御观察"}
        ).json()
        group_path = f"/api/v1/watchlists/{original['id']}"
        legacy = client.post(
            f"{group_path}/items",
            headers=headers,
            json={
                "market": "CN",
                "symbol": "600519.SS",
                "note": "已有研究备注",
            },
        ).json()
        removed = next(item for item in original["items"] if item["symbol"] == "000001.SZ")
        updated = client.patch(
            group_path,
            headers=headers,
            json={
                "name": "趋势清单",
                "add_stock_symbols": ["600519.SH", "300750.SZ"],
                "remove_item_ids": [removed["id"]],
            },
        )
        assert updated.status_code == 200
        assert {item["symbol"] for item in updated.json()["items"]} == {
            "600000.SH",
            "600519.SS",
            "300750.SZ",
        }
        assert (
            next(item for item in updated.json()["items"] if item["id"] == legacy["id"])["note"]
            == "已有研究备注"
        )
        assert (
            client.delete(f"/api/v1/watchlists/{second['id']}", headers=headers).status_code == 204
        )
        listed = client.get("/api/v1/watchlists", headers=headers)
        assert [group["name"] for group in listed.json()] == ["自选股", "趋势清单"]


def test股组行情保留北交所成分并兼容沪市旧代码(monkeypatch) -> None:
    calls = []

    def read_group(symbols, period):
        calls.append((symbols, period))
        return StockGroupMarketRead(status="empty")

    monkeypatch.setattr(watchlists, "read_stock_group_market", read_group)
    with build_api_client() as client:
        owner = auth_headers(register_user(client, "group-owner@example.com"))
        visitor = auth_headers(register_user(client, "group-visitor@example.com"))
        created = client.post("/api/v1/watchlists", headers=owner, json={"name": "沪市"}).json()
        group_path = f"/api/v1/watchlists/{created['id']}"
        for market, symbol in (
            ("CN", "600000.SS"), ("CN_A", "600000.SH"), ("US", "AMZN"),
        ):
            assert (
                client.post(
                    f"{group_path}/items", headers=owner, json={"market": market, "symbol": symbol}
                ).status_code
                == 201
            )
        assert client.get(f"{group_path}/market?period=20", headers=visitor).status_code == 404
        assert (
            client.patch(group_path, headers=visitor, json={"name": "越权修改"}).status_code == 404
        )
        assert client.delete(group_path, headers=visitor).status_code == 404
        assert client.patch(
            group_path, headers=owner, json={"add_stock_symbols": ["920001.BJ"]},
        ).status_code == 200
        assert client.get(f"{group_path}/market?period=20", headers=owner).status_code == 200
        assert calls == [(("600000.SH", "920001.BJ"), 20)]


def test等权股组返回可见区间及使用历史预热的指标(monkeypatch) -> None:
    today = date(2025, 1, 1)
    calls = []

    def read_group(symbols, period):
        calls.append((symbols, period))
        return StockGroupMarketRead(status="ok", rows=[
            StockGroupPointRead(
                trade_date=today + timedelta(days=offset),
                close=1000 + offset,
                return_ratio=1 / (999 + offset) if offset else None,
                constituents=1,
            )
            for offset in range(period + 1)
        ])

    monkeypatch.setattr(watchlists, "read_stock_group_market", read_group)
    with build_api_client() as client:
        headers = auth_headers(register_user(client, "watchlist-indicators@example.com"))
        group = client.post(
            "/api/v1/watchlists", headers=headers,
            json={"name": "样本组", "stock_symbols": ["600000.SH"]},
        ).json()
        response = client.get(
            f"/api/v1/watchlists/{group['id']}/market",
            headers=headers,
            params={"period": 20, "trend_ma": "5,20,250"},
        )
        assert response.status_code == 200
        data = response.json()
        assert calls == [(("600000.SH",), 270)]
        assert len(data["rows"]) == 21
        assert data["rows"][0]["trend"]["moving_averages"]["250"] is not None
        assert data["analytics"]["momentum_20"] > 0
        assert data["next_before"] == data["rows"][0]["trade_date"]
        previous = client.get(
            f"/api/v1/watchlists/{group['id']}/market",
            headers=headers,
            params={
                "period": 20,
                "trend_ma": "5,20,250",
                "before": data["next_before"],
            },
        ).json()
        assert len(previous["rows"]) == 21
        assert previous["rows"][-1]["trade_date"] < data["rows"][0]["trade_date"]


def test股票分组分析和自定义成分仅向所属账户提供(monkeypatch) -> None:
    calls = []

    def read_structure(groups):
        calls.append(groups)
        return StockGroupStructureRead(status="ok", group=SectorGroupRead(top_k=2, rows=[]))

    monkeypatch.setattr(watchlists, "read_stock_group_structure", read_structure)
    monkeypatch.setattr(
        watchlists,
        "read_stock_group_market",
        lambda symbols, period: StockGroupMarketRead(
            status="ok",
            trade_date=date(2025, 1, 1),
            valid_members=1,
            members=[
                StockGroupMemberRead(
                    symbol="600000.SH", name="浦发银行", eligible=True, return_ratio=0.02
                )
            ],
        ),
    )
    with build_api_client() as client:
        owner = auth_headers(register_user(client, "group-structure-owner@example.com"))
        visitor = auth_headers(register_user(client, "group-structure-visitor@example.com"))
        group = client.post(
            "/api/v1/watchlists",
            headers=owner,
            json={
                "name": "银行观察",
                "stock_symbols": ["600000.SH", "600036.SH"],
            },
        ).json()
        url = f"/api/v1/watchlists/{group['id']}/constituents"
        assert client.get(url, headers=visitor).status_code == 404
        data = client.get(url, headers=owner).json()
        assert data["constituent_basis"] == "stock_group"
        assert [(row["symbol"], row["weight"]) for row in data["constituents"]] == [
            ("600000.SH", 1),
            ("600036.SH", None),
        ]
        for headers in (visitor, owner):
            assert (
                client.get("/api/v1/watchlists/market-structure", headers=headers).status_code
                == 200
            )
        assert calls[0] == ()
        assert len(calls[1]) == 1
        assert (group["id"], "银行观察", ("600000.SH", "600036.SH")) in calls[1]
        assert (
            client.patch(
                f"/api/v1/watchlists/{group['id']}",
                headers=owner,
                json={
                    "add_stock_symbols": ["600519.SH"],
                },
            ).status_code
            == 200
        )
        assert client.get("/api/v1/watchlists/market-structure", headers=owner).status_code == 200
        assert (group["id"], "银行观察", ("600000.SH", "600036.SH", "600519.SH")) in calls[-1]


def test_add_duplicate_watchlist_item_returns_conflict() -> None:
    with build_api_client() as client:
        tokens = register_user(client, "duplicate-item@example.com")
        created = client.post(
            "/api/v1/watchlists",
            headers=auth_headers(tokens),
            json={"name": "核心持仓"},
        )
        watchlist_id = created.json()["id"]

        first_item = client.post(
            f"/api/v1/watchlists/{watchlist_id}/items",
            headers=auth_headers(tokens),
            json={"market": "CN", "symbol": "600000.SS", "note": "银行样本"},
        )
        duplicate_item = client.post(
            f"/api/v1/watchlists/{watchlist_id}/items",
            headers=auth_headers(tokens),
            json={"market": "CN", "symbol": "600000.SS", "note": "重复样本"},
        )

    assert first_item.status_code == 201
    assert duplicate_item.status_code == 409
    assert duplicate_item.json()["detail"] == "该证券已在自选股列表中。"


def test_delete_watchlist_item_removes_it_from_list_response() -> None:
    with build_api_client() as client:
        tokens = register_user(client, "delete-item@example.com")
        created = client.post(
            "/api/v1/watchlists",
            headers=auth_headers(tokens),
            json={"name": "核心持仓"},
        )
        watchlist_id = created.json()["id"]
        item = client.post(
            f"/api/v1/watchlists/{watchlist_id}/items",
            headers=auth_headers(tokens),
            json={"market": "CN", "symbol": "600000.SS"},
        )
        item_id = item.json()["id"]

        deleted = client.delete(
            f"/api/v1/watchlists/{watchlist_id}/items/{item_id}",
            headers=auth_headers(tokens),
        )
        listed = client.get("/api/v1/watchlists", headers=auth_headers(tokens))

    assert deleted.status_code == 204
    assert listed.status_code == 200
    assert next(group for group in listed.json() if group["id"] == watchlist_id)["items"] == []


def test_update_watchlist_item_changes_editable_fields() -> None:
    with build_api_client() as client:
        tokens = register_user(client, "update-item@example.com")
        created = client.post(
            "/api/v1/watchlists",
            headers=auth_headers(tokens),
            json={"name": "核心持仓"},
        )
        watchlist_id = created.json()["id"]
        item = client.post(
            f"/api/v1/watchlists/{watchlist_id}/items",
            headers=auth_headers(tokens),
            json={"market": "CN", "symbol": "600000.SS", "note": "旧备注"},
        )
        item_id = item.json()["id"]

        updated = client.patch(
            f"/api/v1/watchlists/{watchlist_id}/items/{item_id}",
            headers=auth_headers(tokens),
            json={
                "note": "更新备注",
                "priority": 3,
                "target_price": "13.2500",
                "stop_loss_price": "9.7500",
            },
        )
        listed = client.get("/api/v1/watchlists", headers=auth_headers(tokens))

    assert updated.status_code == 200
    assert updated.json()["note"] == "更新备注"
    assert updated.json()["priority"] == 3
    assert updated.json()["target_price"] == "13.2500"
    assert updated.json()["stop_loss_price"] == "9.7500"
    group = next(group for group in listed.json() if group["id"] == watchlist_id)
    assert group["items"][0]["note"] == "更新备注"


def test_update_watchlist_item_is_scoped_to_current_user() -> None:
    with build_api_client() as client:
        first_user = register_user(client, "update-owner@example.com")
        second_user = register_user(client, "update-stranger@example.com")
        created = client.post(
            "/api/v1/watchlists",
            headers=auth_headers(first_user),
            json={"name": "核心持仓"},
        )
        watchlist_id = created.json()["id"]
        item = client.post(
            f"/api/v1/watchlists/{watchlist_id}/items",
            headers=auth_headers(first_user),
            json={"market": "CN", "symbol": "600000.SS"},
        )
        item_id = item.json()["id"]

        updated = client.patch(
            f"/api/v1/watchlists/{watchlist_id}/items/{item_id}",
            headers=auth_headers(second_user),
            json={"note": "越权编辑"},
        )

    assert updated.status_code == 404
    assert updated.json()["detail"] == "未找到该自选股列表。"
