import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/brokers/status"),
        ("GET", "/api/v1/brokers/live-admissions"),
        ("POST", "/api/v1/brokers/live-admissions"),
        ("POST", "/api/v1/brokers/safety-switches"),
        ("POST", "/api/v1/brokers/reconciliations"),
        ("POST", "/api/v1/brokers/account-bindings"),
        (
            "POST",
            "/api/v1/brokers/webhooks/connections/connection-1/accounts/account-1/snapshot",
        ),
    ],
)
def test_broker_public_api_is_unmounted(method: str, path: str) -> None:
    with TestClient(create_app()) as client:
        response = client.request(method, path)

    assert response.status_code == 404
