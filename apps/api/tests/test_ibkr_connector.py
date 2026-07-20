from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.connectors.ibkr_client_portal import (
    IbkrClientPortalFxProvider,
    IbkrClientPortalSnapshotProvider,
    IbkrConnectorError,
    IbkrConnectorSettings,
)
from app.schemas.broker_fx import BrokerFxConversionCreate


class FixtureTransport:
    def __init__(
        self,
        responses: dict[tuple[str, str], object | Callable[[], object]],
    ) -> None:
        self.responses = responses
        self.calls: list[dict[str, object]] = []

    def request_json(
        self,
        *,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: dict[str, object] | None = None,
    ) -> object:
        self.calls.append(
            {
                "method": method,
                "path": path,
                "query": query,
                "body": body,
            }
        )
        response = self.responses[(method, path)]
        return response() if callable(response) else response


def settings(*, brokerage: bool = False) -> IbkrConnectorSettings:
    return IbkrConnectorSettings(
        internal_token="connector-token-at-least-32-characters",
        allowed_accounts=frozenset({"DU1234567"}),
        include_brokerage_data=brokerage,
    )


def base_responses() -> dict[tuple[str, str], object]:
    return {
        ("GET", "/portfolio/accounts"): [
            {
                "id": "DU1234567",
                "accountId": "DU1234567",
                "currency": "USD",
            }
        ],
        ("GET", "/portfolio/DU1234567/ledger"): {
            "BASE": {
                "currency": "USD",
                "cashbalance": 10000.25,
                "settledcash": 9000.25,
            }
        },
        ("GET", "/portfolio2/DU1234567/positions"): [
            {
                "acctId": "DU1234567",
                "conid": 265598,
                "position": 12,
                "currency": "USD",
                "description": "AAPL",
                "assetClass": "STK",
            }
        ],
        ("GET", "/trsrv/secdef"): {
            "secdef": [
                {
                    "conid": 265598,
                    "currency": "USD",
                    "countryCode": "US",
                    "assetClass": "STK",
                    "ticker": "AAPL",
                    "listingExchange": "NASDAQ",
                }
            ]
        },
    }


def test_ibkr_portfolio_only_snapshot_declares_partial_coverage() -> None:
    transport = FixtureTransport(base_responses())
    provider = IbkrClientPortalSnapshotProvider(
        settings=settings(),
        transport=transport,
    )

    snapshot = provider.get_snapshot("DU1234567")

    assert snapshot.currency == "USD"
    assert snapshot.cash_balance == 10000.25
    assert snapshot.available_cash == 9000.25
    assert snapshot.positions[0].market == "US"
    assert snapshot.positions[0].symbol == "AAPL"
    assert snapshot.positions[0].quantity == 12
    assert snapshot.coverage.cash is True
    assert snapshot.coverage.positions is True
    assert snapshot.coverage.orders is False
    assert snapshot.coverage.executions is False
    assert snapshot.execution_window_start is None
    assert snapshot.raw_payload["provider"] == "ibkr-client-portal-v1"
    assert not any("/iserver/" in str(call["path"]) for call in transport.calls)


def test_ibkr_brokerage_snapshot_normalizes_orders_and_executions() -> None:
    responses = base_responses()
    responses.update(
        {
            ("POST", "/iserver/auth/status"): {
                "authenticated": True,
                "connected": True,
            },
            ("GET", "/iserver/accounts"): {
                "accounts": ["DU1234567"],
                "selectedAccount": "DU1234567",
                "isPaper": True,
            },
            ("GET", "/iserver/account/orders"): {
                "orders": [
                    {
                        "acct": "DU1234567",
                        "orderId": 987654,
                        "status": "Submitted",
                        "filledQuantity": 2,
                        "remainingQuantity": 3,
                        "order_ref": "wealthquant-order-1",
                    }
                ],
                "snapshot": True,
            },
            ("GET", "/iserver/account/trades"): [
                {
                    "account": "DU1234567",
                    "execution_id": "0000e0d5.6576fd38.01.01",
                    "order_ref": "wealthquant-order-1",
                    "trade_time_r": 1702317649000,
                    "size": 2,
                    "price": "192.26",
                    "commission": "-1.01",
                }
            ],
        }
    )
    transport = FixtureTransport(responses)
    provider = IbkrClientPortalSnapshotProvider(
        settings=settings(brokerage=True),
        transport=transport,
    )

    snapshot = provider.get_snapshot("DU1234567")

    assert snapshot.coverage.complete is True
    assert snapshot.execution_window_start is not None
    assert snapshot.orders[0].broker_order_id == "987654"
    assert snapshot.orders[0].status == "submitted"
    assert snapshot.orders[0].filled_quantity == 2
    assert snapshot.executions[0].broker_order_id == "987654"
    assert snapshot.executions[0].commission == Decimal("1.01")
    assert snapshot.executions[0].tax == Decimal("0")
    trades_call = next(
        call for call in transport.calls if call["path"] == "/iserver/account/trades"
    )
    assert trades_call["query"] == {"days": "7"}


def test_ibkr_full_coverage_requires_authenticated_brokerage_session() -> None:
    responses = base_responses()
    responses[("POST", "/iserver/auth/status")] = {
        "authenticated": False,
        "connected": True,
    }
    provider = IbkrClientPortalSnapshotProvider(
        settings=settings(brokerage=True),
        transport=FixtureTransport(responses),
    )

    with pytest.raises(IbkrConnectorError, match="未认证"):
        provider.get_snapshot("DU1234567")


def test_ibkr_fx_provider_submits_currency_conversion_and_normalizes_settlement() -> None:
    timestamp = 1784512800
    responses = {
        ("POST", "/iserver/auth/status"): {
            "authenticated": True,
            "connected": True,
        },
        ("GET", "/iserver/accounts"): {
            "accounts": ["DU1234567"],
            "selectedAccount": "DU1234567",
            "isPaper": True,
        },
        ("GET", "/portfolio/DU1234567/ledger"): {
            "CNY": {
                "currency": "CNY",
                "settledcash": 100000,
                "cashbalance": 100000,
                "timestamp": timestamp,
            },
            "USD": {
                "currency": "USD",
                "settledcash": 0,
                "cashbalance": 0,
                "timestamp": timestamp,
            },
        },
        ("GET", "/iserver/currency/pairs"): {
            "USD": [
                {
                    "symbol": "USD.CNY",
                    "conid": 123456,
                    "ccyPair": "CNY",
                }
            ]
        },
        ("POST", "/iserver/account/DU1234567/orders"): [
            {
                "order_id": "998877",
                "order_status": "Submitted",
                "local_order_id": "wqfx-test-001",
            }
        ],
        ("GET", "/iserver/account/orders"): {
            "orders": [
                {
                    "acct": "DU1234567",
                    "orderId": "998877",
                    "status": "Filled",
                    "order_ref": "wqfx-test-001",
                }
            ]
        },
        ("GET", "/iserver/account/trades"): [
            {
                "account": "DU1234567",
                "execution_id": "exec-fx-001",
                "order_ref": "wqfx-test-001",
                "trade_time_r": 1784512800000,
                "size": 1400,
                "price": "7.1428571429",
                "commission": "5",
                "side": "B",
                "sec_type": "CASH",
                "symbol": "USD.CNY",
            }
        ],
    }
    transport = FixtureTransport(responses)
    provider = IbkrClientPortalFxProvider(
        settings=settings(brokerage=True),
        transport=transport,
    )

    submitted = provider.submit(
        "DU1234567",
        BrokerFxConversionCreate(
            source_currency="CNY",
            destination_currency="USD",
            sell_amount=Decimal("10000"),
            expected_source_settled_cash=Decimal("100000"),
            expected_destination_settled_cash=Decimal("0"),
            client_order_id="wqfx-test-001",
        ),
    )

    assert submitted.status == "accepted"
    assert submitted.broker_order_id == "998877"
    order_call = next(
        call
        for call in transport.calls
        if call["path"] == "/iserver/account/DU1234567/orders"
    )
    order_payload = order_call["body"]
    assert isinstance(order_payload, dict)
    order = order_payload["orders"][0]
    assert order == {
        "acctId": "DU1234567",
        "cOID": "wqfx-test-001",
        "conid": 123456,
        "fxQty": 10000.0,
        "isCcyConv": True,
        "orderType": "MKT",
        "side": "BUY",
        "ticker": "USD.CNY",
        "tif": "DAY",
        "referrer": "WealthQuantFx",
    }

    responses[("GET", "/portfolio/DU1234567/ledger")] = {
        "CNY": {
            "currency": "CNY",
            "settledcash": 89995,
            "cashbalance": 89995,
            "timestamp": timestamp + 10,
        },
        "USD": {
            "currency": "USD",
            "settledcash": 1400,
            "cashbalance": 1400,
            "timestamp": timestamp + 10,
        },
    }
    status_result = provider.status(
        "DU1234567",
        client_order_id="wqfx-test-001",
        broker_order_id="998877",
        source_currency="CNY",
        destination_currency="USD",
    )
    assert status_result.status == "filled"
    assert status_result.executions[0].execution_id == "exec-fx-001"
    assert status_result.ledger["CNY"].settled_cash == Decimal("89995")
    assert status_result.ledger["USD"].settled_cash == Decimal("1400")


def test_ibkr_fx_provider_checks_internal_cash_before_sending_order() -> None:
    responses = {
        ("POST", "/iserver/auth/status"): {"authenticated": True},
        ("GET", "/iserver/accounts"): {
            "accounts": ["DU1234567"],
            "selectedAccount": "DU1234567",
        },
        ("GET", "/portfolio/DU1234567/ledger"): {
            "CNY": {
                "settledcash": 99900,
                "cashbalance": 99900,
                "timestamp": 1784512800,
            },
            "USD": {
                "settledcash": 0,
                "cashbalance": 0,
                "timestamp": 1784512800,
            },
        },
    }
    transport = FixtureTransport(responses)
    provider = IbkrClientPortalFxProvider(
        settings=settings(brokerage=True),
        transport=transport,
    )

    with pytest.raises(IbkrConnectorError, match="订单未发送"):
        provider.submit(
            "DU1234567",
            BrokerFxConversionCreate(
                source_currency="CNY",
                destination_currency="USD",
                sell_amount=Decimal("10000"),
                expected_source_settled_cash=Decimal("100000"),
                expected_destination_settled_cash=Decimal("0"),
                client_order_id="wqfx-test-002",
            ),
        )

    assert not any(
        call["path"] == "/iserver/account/DU1234567/orders"
        for call in transport.calls
    )


def test_ibkr_connector_rejects_unlisted_account_and_unsafe_tls() -> None:
    provider = IbkrClientPortalSnapshotProvider(
        settings=settings(),
        transport=FixtureTransport(base_responses()),
    )
    with pytest.raises(IbkrConnectorError, match="白名单"):
        provider.get_snapshot("DU7654321")

    unsafe = IbkrConnectorSettings(
        internal_token="connector-token-at-least-32-characters",
        allowed_accounts=frozenset({"DU1234567"}),
        upstream_base_url="https://ibkr-gateway.internal/v1/api",
        verify_upstream_tls=False,
    )
    with pytest.raises(IbkrConnectorError, match="只有本机"):
        unsafe.validate()
    replace(
        unsafe,
        upstream_base_url="https://host.docker.internal:5000/v1/api",
    ).validate()


def test_ibkr_connector_fails_closed_for_short_or_unsupported_positions() -> None:
    short_responses = base_responses()
    short_responses[("GET", "/portfolio2/DU1234567/positions")] = [
        {
            "acctId": "DU1234567",
            "conid": 265598,
            "position": -1,
            "currency": "USD",
            "description": "AAPL",
            "assetClass": "STK",
        }
    ]
    with pytest.raises(IbkrConnectorError, match="空头"):
        IbkrClientPortalSnapshotProvider(
            settings=settings(),
            transport=FixtureTransport(short_responses),
        ).get_snapshot("DU1234567")

    option_responses = base_responses()
    option_responses[("GET", "/trsrv/secdef")] = {
        "secdef": [
            {
                "conid": 265598,
                "currency": "USD",
                "countryCode": "US",
                "assetClass": "OPT",
                "ticker": "AAPL",
            }
        ]
    }
    with pytest.raises(IbkrConnectorError, match="仅支持股票"):
        IbkrClientPortalSnapshotProvider(
            settings=settings(),
            transport=FixtureTransport(option_responses),
        ).get_snapshot("DU1234567")


def test_ibkr_agent_health_and_snapshot_endpoint_fail_closed(monkeypatch) -> None:
    from app.connectors.ibkr_agent import (
        app,
        get_connector_settings,
        get_snapshot_provider,
    )

    monkeypatch.delenv("IBKR_CONNECTOR_INTERNAL_TOKEN", raising=False)
    monkeypatch.delenv("IBKR_CONNECTOR_ALLOWED_ACCOUNTS", raising=False)
    get_connector_settings.cache_clear()
    get_snapshot_provider.cache_clear()
    client = TestClient(app)
    assert client.get("/health").status_code == 503

    monkeypatch.setenv(
        "IBKR_CONNECTOR_INTERNAL_TOKEN",
        "connector-token-at-least-32-characters",
    )
    monkeypatch.setenv(
        "IBKR_CONNECTOR_ALLOWED_ACCOUNTS",
        '["DU1234567"]',
    )
    get_connector_settings.cache_clear()
    get_snapshot_provider.cache_clear()
    try:
        assert client.get("/health").json()["status"] == "OK"
        unauthenticated = client.get(
            "/v1/accounts/DU1234567/snapshot",
        )
        assert unauthenticated.status_code == 401
        assert unauthenticated.json()["detail"] == "IBKR connector 认证失败。"
    finally:
        get_connector_settings.cache_clear()
        get_snapshot_provider.cache_clear()
