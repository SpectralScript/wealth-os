import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/brokers/connections/connection-1/credentials"),
        ("POST", "/api/v1/brokers/connections/connection-1/credentials"),
        ("POST", "/api/v1/brokers/connections/connection-1/credentials/rewrap"),
        ("DELETE", "/api/v1/brokers/connections/connection-1/credentials/credential-1"),
    ],
)
def test_broker_credential_api_is_unmounted(method: str, path: str) -> None:
    with TestClient(create_app()) as client:
        response = client.request(method, path)

    assert response.status_code == 404
