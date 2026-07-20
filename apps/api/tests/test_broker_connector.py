import json

import pytest

from app.core.config import Settings
from app.core.time import now_china
from app.orders.connector import (
    BrokerConnectorError,
    BrokerConnectorSnapshotPuller,
)


class RecordingTransport:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.calls: list[dict[str, object]] = []

    def get(
        self,
        *,
        url: str,
        headers: dict[str, str],
        timeout_seconds: int,
        response_limit_bytes: int,
    ) -> bytes:
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "timeout_seconds": timeout_seconds,
                "response_limit_bytes": response_limit_bytes,
            }
        )
        return self.body


def test_connector_pulls_standard_snapshot_without_exposing_token() -> None:
    connection_id = "connection-1"
    token = "connector-token-at-least-32-characters"
    transport = RecordingTransport(
        json.dumps(
            {
                "as_of": now_china().isoformat(),
                "cash_balance": "100000",
                "available_cash": "88000",
                "currency": "CNY",
                "positions": [],
                "orders": [],
                "raw_payload": {"snapshot_id": "connector-snapshot-1"},
            }
        ).encode()
    )
    settings = Settings(
        broker_connector_endpoints={connection_id: "https://broker-agent.internal"},
        broker_connector_tokens={connection_id: token},
    )
    puller = BrokerConnectorSnapshotPuller(
        settings=settings,
        transport=transport,
    )

    snapshot = puller.pull_snapshot(
        connection_id=connection_id,
        external_account_id="A 股/账户 01",
    )

    assert snapshot.cash_balance == 100000
    assert transport.calls[0]["url"] == (
        "https://broker-agent.internal/v1/accounts/A%20%E8%82%A1%2F%E8%B4%A6%E6%88%B7%2001/snapshot"
    )
    headers = transport.calls[0]["headers"]
    assert isinstance(headers, dict)
    assert headers["Authorization"] == f"Bearer {token}"
    assert token not in repr(settings)


def test_connector_rejects_invalid_snapshot_protocol() -> None:
    puller = BrokerConnectorSnapshotPuller(
        settings=Settings(
            broker_connector_endpoints={"connection-1": "http://localhost:9010"},
            broker_connector_tokens={"connection-1": "connector-token-at-least-32-characters"},
        ),
        transport=RecordingTransport(b'{"cash_balance":"100"}'),
    )

    with pytest.raises(BrokerConnectorError, match="不符合标准协议"):
        puller.pull_snapshot(
            connection_id="connection-1",
            external_account_id="account-1",
        )
