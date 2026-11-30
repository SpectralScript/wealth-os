from __future__ import annotations

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.main import create_app


class SecretPayload(BaseModel):
    access_token: str = Field(min_length=20)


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
            "suggestion": "请刷新列表，或检查链接和编号是否正确。",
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


def test_服务端日志可以用请求编号定位且隐藏请求详情() -> None:
    import json
    import logging
    from io import StringIO

    from app.observability.structured_logging import SafeJsonFormatter

    app = create_app()

    @app.get("/_test/unhandled/{identifier}", include_in_schema=False)
    def unhandled(identifier: str) -> None:
        raise RuntimeError(identifier)

    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SafeJsonFormatter())
    logger = logging.getLogger("app.api.error_handlers")
    logger.addHandler(handler)
    try:
        response = TestClient(app, raise_server_exceptions=False).get(
            "/_test/unhandled/private-value?token=private-query",
            headers={"X-Request-ID": "route-regression"},
        )
    finally:
        logger.removeHandler(handler)

    data = json.loads(stream.getvalue())
    assert data["request_id"] == response.headers["X-Request-ID"] == "route-regression"
    assert data["method"] == "GET"
    assert data["route"] == "/_test/unhandled/{identifier}"
    assert data["exception_type"] == "RuntimeError"
    assert "private-value" not in stream.getvalue()
    assert "private-query" not in stream.getvalue()
