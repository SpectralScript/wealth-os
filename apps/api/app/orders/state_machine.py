PLAN_ALLOWED_TRANSITIONS = {
    "draft": {"risk_checked", "rejected"},
    "risk_checked": {"approved", "rejected"},
    "approved": {"submitted", "rejected"},
    "submitted": {
        "partially_filled",
        "cancel_pending",
        "filled",
        "canceled",
        "rejected",
    },
    "partially_filled": {"cancel_pending", "filled", "canceled"},
    "cancel_pending": {"filled", "canceled", "rejected"},
    "filled": set(),
    "canceled": set(),
    "rejected": set(),
}

ORDER_ALLOWED_TRANSITIONS = {
    "pending_submit": {"submitted", "rejected", "canceled"},
    "submitted": {
        "partially_filled",
        "cancel_pending",
        "filled",
        "rejected",
        "canceled",
    },
    "partially_filled": {"cancel_pending", "filled", "canceled"},
    "cancel_pending": {"filled", "rejected", "canceled"},
    "filled": set(),
    "rejected": set(),
    "canceled": set(),
}


class InvalidOrderStateTransition(ValueError):
    """Raised when an order or order plan status change is not allowed."""


def transition_order_plan(current_status: str, next_status: str) -> str:
    return _transition(
        current_status,
        next_status,
        allowed_transitions=PLAN_ALLOWED_TRANSITIONS,
        entity_name="order_plan",
    )


def transition_order(current_status: str, next_status: str) -> str:
    return _transition(
        current_status,
        next_status,
        allowed_transitions=ORDER_ALLOWED_TRANSITIONS,
        entity_name="order",
    )


def _transition(
    current_status: str,
    next_status: str,
    *,
    allowed_transitions: dict[str, set[str]],
    entity_name: str,
) -> str:
    if current_status not in allowed_transitions:
        raise InvalidOrderStateTransition(f"未知{entity_name}状态：{current_status}")
    if next_status not in allowed_transitions[current_status]:
        raise InvalidOrderStateTransition(
            f"非法{entity_name}状态转换：{current_status} -> {next_status}"
        )
    return next_status
