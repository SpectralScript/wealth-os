from decimal import Decimal


def build_order_request():
    from app.orders.broker import BrokerOrderRequest

    return BrokerOrderRequest(
        user_id="user-1",
        portfolio_id="portfolio-1",
        account_id="account-1",
        order_id="order-1",
        broker_type="paper",
        environment="sandbox",
        client_order_id="paper-idem-001",
        market="CN",
        symbol="600000.SS",
        side="buy",
        order_type="limit",
        quantity=Decimal("1000"),
        limit_price=Decimal("10.5000"),
        currency="CNY",
    )


def test_paper_broker_submit_order_returns_standard_result() -> None:
    from app.orders.paper import PaperBrokerAdapter

    adapter = PaperBrokerAdapter()
    request = build_order_request()

    result = adapter.submit_order(request)

    assert result.broker_type == "paper"
    assert result.environment == "sandbox"
    assert result.client_order_id == "paper-idem-001"
    assert result.broker_order_id == "paper-paper-idem-001"
    assert result.status == "accepted"
    assert result.raw_response["simulated"] is True


def test_paper_broker_submit_order_is_idempotent_by_client_order_id() -> None:
    from app.orders.paper import PaperBrokerAdapter

    adapter = PaperBrokerAdapter()
    request = build_order_request()

    first = adapter.submit_order(request)
    second = adapter.submit_order(request)

    assert second == first
    assert adapter.submitted_count == 1


def test_paper_broker_submit_order_does_not_create_fill() -> None:
    from app.orders.paper import PaperBrokerAdapter

    adapter = PaperBrokerAdapter()
    request = build_order_request()

    result = adapter.submit_order(request)

    assert result.status == "accepted"
    assert result.raw_response["filled_quantity"] == "0"


def test_paper_broker_account_snapshot_uses_configured_cash() -> None:
    from app.orders.paper import PaperBrokerAdapter

    adapter = PaperBrokerAdapter(cash_balance=Decimal("50000.00"), currency="CNY")

    snapshot = adapter.get_account_snapshot("account-1")

    assert snapshot.account_id == "account-1"
    assert snapshot.cash_balance == Decimal("50000.00")
    assert snapshot.available_cash == Decimal("50000.00")
    assert snapshot.currency == "CNY"
