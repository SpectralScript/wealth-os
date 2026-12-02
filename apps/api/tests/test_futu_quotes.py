from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from wealth_quant.providers.futu_openapi import FutuOpenAPIError

from app.api.dependencies.data_platform import get_data_platform_principal
from app.application.managed_source_catalog import FUTU_CONNECTOR
from app.application.source_control_contracts import CatalogPrincipal, CatalogValidationError
from app.core.config import get_settings
from app.infrastructure import managed_futu
from app.infrastructure.source_credentials import EncryptedSourceCredentialStore
from app.main import create_app
from app.models.source_control import SourceControlConnection

_SAMPLE_MS = 1780382399000


def _credentials():
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()
    return key, {"app_key": "ephemeral-test-key", "private_key": pem}


def _snapshot() -> dict:
    return {
        "code": "HK.00700",
        "update_time": _SAMPLE_MS,
        "data_date": "2026-06-02",
        "last_price": 415.2,
    }


def test_futu_signs_exact_request_and_rejects_unregistered_methods():
    private, credentials = _credentials()
    requests = []

    def reply(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "webapi.futunn.com"
        assert request.headers["X-Api-Key"] == credentials["app_key"]
        path, _, query = request.url.raw_path.partition(b"?")
        digest = hashlib.sha256(request.content).hexdigest().encode() if request.content else b""
        message = b"\n".join(
            (
                request.headers["X-Timestamp"].encode(),
                request.method.encode(),
                path,
                query,
                digest,
            )
        )
        signature = base64.b64decode(request.headers["Authorization"], validate=True)
        private.public_key().verify(signature, message)
        return httpx.Response(200, json={"ret_code": 0, "data": {}})

    authorized = []
    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        call = managed_futu.FutuSignedTransport(
            client, managed_futu.FutuCredentials.parse(credentials), authorized.append
        )
        call("POST", "/api/v1.0/quote/snapshot", body={"code_list": ["HK.00700"]})
        call("GET", "/api/v1.0/quote/US.AAPL/history-kline", params={"z": "a+b", "a": 3})
        with pytest.raises(FutuOpenAPIError, match="未准入"):
            call("POST", "/api/v1.0/trade/place-order")
    assert authorized == ["snapshot", "history_kline"]
    assert requests[1].url.query == b"z=a%2Bb&a=3"
    assert requests[0].headers["X-Nonce"] != requests[1].headers["X-Nonce"]
    assert credentials["private_key"] not in repr(call)


def test_futu_data_routes_pin_source_and_report_partial_permission_and_rate_limits(monkeypatch):
    _, credentials = _credentials()
    db = sa.create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SourceControlConnection.__table__.create(db)
    sessions = sessionmaker(db, expire_on_commit=False)
    monkeypatch.setattr(managed_futu, "SessionLocal", sessions)
    vault = EncryptedSourceCredentialStore("mock-source-key-at-least-thirty-two-characters")
    monkeypatch.setattr(managed_futu, "build_source_credential_resolver", lambda _: vault)
    credential_ref = vault.protect(managed_futu.normalize_futu_credentials(credentials)).value
    source_id = str(uuid4())
    calls = []
    result_code = 0

    def reply(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if result_code:
            return httpx.Response(200, json={"ret_code": result_code, "ret_msg": "do-not-echo"})
        if request.method == "POST":
            assert json.loads(request.content)["code_list"] == ["HK.00700", "US.AAPL"]
            return httpx.Response(
                200, json={"ret_code": 0, "data": {"snapshot_list": [_snapshot()]}}
            )
        assert request.url.params["autype"] == "1"
        bar = {
            "time_key": int(datetime(2026, 6, 1, 4, tzinfo=UTC).timestamp() * 1000),
            "open": 118,
            "high": 125,
            "low": 115,
            "close": 123,
            "volume": 96,
        }
        return httpx.Response(200, json={"ret_code": 0, "data": {"kline_list": [bar]}})

    monkeypatch.setattr(
        managed_futu, "_http_client", lambda _: httpx.Client(transport=httpx.MockTransport(reply))
    )
    app = create_app()
    endpoint = "/api/v1/market-monitor/futu/snapshots"
    params = [("symbol", "hk.00700"), ("symbol", "US.AAPL")]
    roles = frozenset({"viewer"})
    with TestClient(app) as client:
        assert client.get(endpoint, params=params).status_code == 401
        app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
            "test", roles
        )
        assert client.get(endpoint, params=params).status_code == 503
        with sessions() as session:
            session.add(
                SourceControlConnection(
                    id=source_id,
                    connector_code=FUTU_CONNECTOR,
                    connector_revision=1,
                    source_key=FUTU_CONNECTOR,
                    name="测试来源",
                    environment=get_settings().environment,
                    enabled=False,
                    credential_ref=credential_ref,
                    config={},
                    quota_policy={},
                    compliance_policy={},
                    lock_version=1,
                    created_by="user:admin",
                    updated_by="user:admin",
                )
            )
            session.commit()
        assert client.get(endpoint, params=params).status_code == 503
        assert not calls

        with sessions() as session:
            source = session.get_one(SourceControlConnection, source_id)
            source.enabled = True
            source.lock_version = 2
            session.commit()
        roles = frozenset({"guest"})
        assert client.get(endpoint, params=params).status_code == 403
        assert not calls
        roles = frozenset({"viewer"})

        response = client.get(endpoint, params=params)
        assert response.status_code == 200
        assert response.json()["rows"][0]["last"] == 415.2
        assert response.json()["missing_symbols"] == ["US.AAPL"]
        assert response.json()["observation"]["source_id"] == source_id
        assert response.json()["observation"]["source_revision"] == 2
        assert credential_ref not in response.text
        daily = client.get(
            "/api/v1/market-monitor/futu/daily-bars/US.AAPL",
            params={
                "start": "2026-06-01",
                "end": "2026-06-02",
                "adjustment": "forward_adjusted",
            },
        ).json()
        assert daily["rows"][0]["trade_date"] == "2026-06-01"
        assert daily["adjustment"] == "forward_adjusted"
        for upstream_code, status in ((-12009, 403), (-11, 429), (-12006, 503)):
            result_code = upstream_code
            result = client.get(endpoint, params=params)
            assert result.status_code == status
            assert "do-not-echo" not in result.text

        with sessions() as session:
            session.get_one(SourceControlConnection, source_id).quota_policy = {"budget": 10}
            session.commit()
        prior_calls = len(calls)
        assert client.get(endpoint, params=params).status_code == 503
        assert len(calls) == prior_calls


def test_futu_configuration_rejects_wrong_key_without_echoing_it():
    with pytest.raises(CatalogValidationError, match="私钥格式无效") as captured:
        managed_futu.normalize_futu_credentials(
            {"app_key": "abc", "private_key": "fake-sensitive-value"}
        )
    assert "fake-sensitive-value" not in str(captured.value)
