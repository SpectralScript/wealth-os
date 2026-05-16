import pytest


def test_order_plan_rejects_illegal_transition() -> None:
    from app.orders.state_machine import InvalidOrderStateTransition, transition_order_plan

    with pytest.raises(InvalidOrderStateTransition, match="draft -> approved"):
        transition_order_plan("draft", "approved")


def test_order_plan_allows_risk_checked_to_approved_transition() -> None:
    from app.orders.state_machine import transition_order_plan

    assert transition_order_plan("risk_checked", "approved") == "approved"


def test_order_rejects_illegal_transition() -> None:
    from app.orders.state_machine import InvalidOrderStateTransition, transition_order

    with pytest.raises(InvalidOrderStateTransition, match="filled -> submitted"):
        transition_order("filled", "submitted")


def test_order_allows_submitted_to_filled_transition() -> None:
    from app.orders.state_machine import transition_order

    assert transition_order("submitted", "filled") == "filled"
