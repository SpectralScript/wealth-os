from decimal import Decimal

import pytest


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
        instrument_id="instrument-1",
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


def test_paper_broker_cancel_only_accepts_request() -> None:
    from app.orders.broker import BrokerCancelRequest
    from app.orders.paper import PaperBrokerAdapter

    adapter = PaperBrokerAdapter()
    result = adapter.cancel_order(
        BrokerCancelRequest(
            user_id="user-1",
            account_id="account-1",
            order_id="order-1",
            broker_type="paper",
            environment="sandbox",
            client_order_id="paper-idem-001",
            broker_order_id="paper-paper-idem-001",
            reason="价格条件变化。",
        )
    )

    assert result.status == "accepted"
    assert result.broker_order_id == "paper-paper-idem-001"
    assert result.cancel_request_id == "cancel-paper-paper-idem-001"
    assert result.raw_response["reason"] == "价格条件变化。"


def test_fault_injection_distinguishes_before_and_after_submit() -> None:
    from app.orders.broker import BrokerAdapterError
    from app.orders.faults import BrokerFaultPlan, FaultInjectingBrokerAdapter
    from app.orders.paper import PaperBrokerAdapter

    request = build_order_request()
    before_adapter = PaperBrokerAdapter()
    before_fault = FaultInjectingBrokerAdapter(
        before_adapter,
        plan=BrokerFaultPlan(
            operation="submit_order",
            phase="before",
        ),
    )
    with pytest.raises(BrokerAdapterError, match="before"):
        before_fault.submit_order(request)
    assert before_adapter.submitted_count == 0

    after_adapter = PaperBrokerAdapter()
    after_fault = FaultInjectingBrokerAdapter(
        after_adapter,
        plan=BrokerFaultPlan(
            operation="submit_order",
            phase="after",
        ),
    )
    with pytest.raises(BrokerAdapterError, match="after"):
        after_fault.submit_order(request)
    recovered = after_fault.submit_order(request)

    assert after_adapter.submitted_count == 1
    assert recovered.broker_order_id == "paper-paper-idem-001"


def test_fault_injection_is_forbidden_in_production() -> None:
    from app.orders.faults import BrokerFaultPlan, FaultInjectingBrokerAdapter
    from app.orders.paper import PaperBrokerAdapter

    with pytest.raises(ValueError, match="production 禁止"):
        FaultInjectingBrokerAdapter(
            PaperBrokerAdapter(environment="production"),
            plan=BrokerFaultPlan(
                operation="submit_order",
                phase="before",
            ),
        )
