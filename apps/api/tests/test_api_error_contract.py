from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.connectors.ibkr_agent import app as ibkr_connector_app
from app.connectors.ptrade_agent import app as ptrade_connector_app
from app.connectors.qmt_agent import app as qmt_connector_app
from app.main import create_app
from app.sandbox.gateway import app as sandbox_gateway_app


class SecretPayload(BaseModel):
    access_token: str = Field(min_length=20)


@pytest.mark.parametrize(
    "service_app",
    (ibkr_connector_app, qmt_connector_app, ptrade_connector_app, sandbox_gateway_app),
)
def test_internal_fastapi_services_use_same_error_envelope(service_app: FastAPI) -> None:
    response = TestClient(service_app).get("/_test/not-found")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "resource_not_found"
    assert response.headers["X-Request-ID"] == response.json()["error"]["request_id"]


def test_all_http_errors_include_canonical_error_envelope_and_request_id() -> None:
    client = TestClient(create_app())

    response = client.get(
        "/api/v1/not-a-real-route",
        headers={"X-Request-ID": "web-request-123"},
    )

    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "web-request-123"
    assert response.json() == {
        "detail": "Not Found",
        "error": {
            "category": "not_found",
            "code": "resource_not_found",
            "diagnostics": {},
            "message": "Not Found",
            "request_id": "web-request-123",
            "retryable": False,
            "suggestion": "请刷新列表并确认资源地址或标识是否正确。",
            "title": "资源不存在",
        },
    }


def test_request_validation_uses_same_error_envelope() -> None:
    client = TestClient(create_app())

    response = client.post("/api/v1/auth/register", json={})

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "validation_error"
    assert payload["error"]["title"] == "请求参数有误"
    assert payload["error"]["retryable"] is False
    assert payload["error"]["diagnostics"]["issues"] == payload["detail"]
    assert response.headers["X-Request-ID"] == payload["error"]["request_id"]


def test_unhandled_errors_do_not_expose_original_exception() -> None:
    app = create_app()

    @app.get("/_test/unhandled", include_in_schema=False)
    def unhandled() -> None:
        raise RuntimeError("数据库密码 password=should-not-leak")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/_test/unhandled")

    assert response.status_code == 500
    body = response.text
    assert "should-not-leak" not in body
    assert response.json()["error"]["code"] == "internal_error"
    assert response.json()["error"]["diagnostics"] == {}


def test_string_http_detail_remains_available_during_error_contract_migration() -> None:
    app = create_app()

    @app.get("/_test/conflict", include_in_schema=False)
    def conflict() -> None:
        raise HTTPException(status_code=409, detail="资源已经被其他操作更新。")

    response = TestClient(app).get("/_test/conflict")

    assert response.status_code == 409
    assert response.json()["detail"] == "资源已经被其他操作更新。"
    assert response.json()["error"]["code"] == "conflict"


def test_error_messages_and_validation_inputs_hide_credentials() -> None:
    app = create_app()

    @app.post("/_test/secret-validation", include_in_schema=False)
    def secret_validation(_payload: SecretPayload) -> None:
        return None

    @app.get("/_test/secret-http-error", include_in_schema=False)
    def secret_http_error() -> None:
        raise HTTPException(status_code=503, detail="上游 token=should-not-leak 请求失败")

    client = TestClient(app)
    validation_response = client.post(
        "/_test/secret-validation",
        json={"access_token": "short-secret"},
    )
    http_response = client.get("/_test/secret-http-error")

    assert validation_response.status_code == 422
    assert validation_response.json()["detail"][0]["input"] == "<已隐藏>"
    assert "short-secret" not in validation_response.text
    assert http_response.status_code == 503
    assert "should-not-leak" not in http_response.text
    assert "token=<已隐藏>" in http_response.json()["detail"]
