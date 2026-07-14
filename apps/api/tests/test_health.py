from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def test_root_identifies_service() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "service": "WealthQuant API",
        "version": "0.1.0",
        "status": "ok",
        "status_text": "正常",
    }


def test_health_returns_stable_shape() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "WealthQuant API"
    assert payload["environment"] == get_settings().environment
    assert payload["status"] == "OK"
    assert payload["status_text"] == "正常"
    assert payload["version"] == "0.1.0"
    assert "checked_at" in payload
    assert {component["name"] for component in payload["components"]} == {
        "api",
        "database",
        "cache",
        "object_storage",
    }
    assert payload["components"][0]["display_name"] == "API 服务"
    assert payload["components"][0]["status_text"] == "正常"
    assert payload["components"][0]["message"] == "FastAPI 应用正在处理请求。"


def test_health_checked_at_uses_china_timezone() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["checked_at"].endswith("+08:00")


def test_versioned_health_matches_unversioned_health() -> None:
    unversioned = client.get("/health").json()
    versioned = client.get("/api/v1/health").json()

    assert versioned["service"] == unversioned["service"]
    assert versioned["status"] == unversioned["status"]
    assert versioned["version"] == unversioned["version"]


def test_openapi_uses_chinese_developer_metadata() -> None:
    payload = client.get("/openapi.json").json()

    assert payload["info"]["title"] == "WealthQuant API"
    assert "个人量化交易系统后端 API" in payload["info"]["description"]
    assert payload["paths"]["/api/v1/auth/register"]["post"]["summary"] == "注册用户"
