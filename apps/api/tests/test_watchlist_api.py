from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app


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

    assert response.status_code in {401, 403}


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
    assert [item["name"] for item in first_list.json()] == ["核心持仓"]
    assert second_list.json() == []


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
    assert listed.json()[0]["items"] == []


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
    assert listed.json()[0]["items"][0]["note"] == "更新备注"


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
