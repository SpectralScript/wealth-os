from datetime import UTC, datetime
from decimal import Decimal

from app.services.xirr import TimedCashFlow, solve_xirr, xirr_npv


def test_xirr_solves_irregular_intraday_cash_flows() -> None:
    cash_flows = [
        TimedCashFlow(
            occurred_at=datetime(2025, 1, 1, 9, 30, tzinfo=UTC),
            amount=Decimal("-10000"),
        ),
        TimedCashFlow(
            occurred_at=datetime(2025, 4, 18, 13, 15, tzinfo=UTC),
            amount=Decimal("-2500"),
        ),
        TimedCashFlow(
            occurred_at=datetime(2025, 10, 2, 11, 5, tzinfo=UTC),
            amount=Decimal("1800"),
        ),
        TimedCashFlow(
            occurred_at=datetime(2026, 1, 1, 15, 0, tzinfo=UTC),
            amount=Decimal("12500"),
        ),
    ]

    solution = solve_xirr(cash_flows)

    assert solution.root_count == 1
    assert solution.rate is not None
    assert abs(xirr_npv(cash_flows, rate=solution.rate)) < Decimal("0.0001")


def test_xirr_returns_no_solution_without_opposite_signs() -> None:
    solution = solve_xirr(
        [
            TimedCashFlow(
                occurred_at=datetime(2025, 1, 1, tzinfo=UTC),
                amount=Decimal("-100"),
            ),
            TimedCashFlow(
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
                amount=Decimal("-10"),
            ),
        ]
    )

    assert solution.rate is None
    assert solution.root_count == 0


def test_xirr_rejects_multiple_roots() -> None:
    solution = solve_xirr(
        [
            TimedCashFlow(
                occurred_at=datetime(2024, 1, 1, tzinfo=UTC),
                amount=Decimal("-100"),
            ),
            TimedCashFlow(
                occurred_at=datetime(2025, 1, 1, tzinfo=UTC),
                amount=Decimal("230"),
            ),
            TimedCashFlow(
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
                amount=Decimal("-132"),
            ),
        ]
    )

    assert solution.rate is None
    assert solution.root_count == 2
