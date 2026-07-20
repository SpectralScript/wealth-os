from decimal import Decimal

from app.services.transaction_costs import (
    DEFAULT_TRANSACTION_COSTS,
    LEGACY_TRANSACTION_COST_MODEL_VERSION,
    TRANSACTION_COST_MODEL_VERSION,
    TransactionCostEstimate,
    estimate_transaction_cost,
    transaction_cost_model_version,
    transaction_cost_profile_by_market,
)


def _profile(market: str) -> dict[str, object]:
    return transaction_cost_profile_by_market(DEFAULT_TRANSACTION_COSTS)[market]


def _breakdown(estimate: TransactionCostEstimate) -> dict[str, Decimal]:
    return {
        str(item["code"]): Decimal(str(item["amount"]))
        for item in estimate.fee_breakdown
    }


def test_legacy_profile_keeps_v1_calculation_for_frozen_orders() -> None:
    profile = {
        "market": "CN",
        "commission_bps": "2.5",
        "min_commission": "5",
        "buy_tax_bps": "0.1",
        "sell_tax_bps": "5.1",
        "slippage_bps": "5",
    }

    estimate = estimate_transaction_cost(
        side="buy",
        quantity=Decimal("1000"),
        reference_price=Decimal("10.5"),
        profile=profile,
    )

    assert transaction_cost_model_version(profile) == LEGACY_TRANSACTION_COST_MODEL_VERSION
    assert estimate.execution_price == Decimal("10.5053")
    assert estimate.commission == Decimal("5.0000")
    assert estimate.tax == Decimal("0.1051")
    assert estimate.fee == Decimal("5.1051")


def test_hk_stamp_duty_rounds_each_order_up_to_whole_dollar() -> None:
    estimate = estimate_transaction_cost(
        side="buy",
        quantity=Decimal("100"),
        reference_price=Decimal("10"),
        profile={**_profile("HK"), "slippage_bps": "0"},
    )

    components = _breakdown(estimate)
    assert transaction_cost_model_version(_profile("HK")) == TRANSACTION_COST_MODEL_VERSION
    assert components["hk_stamp_duty"] == Decimal("1.0000")
    assert components["hk_sfc_levy"] == Decimal("0.0300")
    assert components["hk_afrc_levy"] == Decimal("0.0000")
    assert components["hk_trading_fee"] == Decimal("0.0600")
    assert components["hk_settlement_fee"] == Decimal("0.0400")
    assert estimate.tax == Decimal("1.1300")


def test_us_finra_taf_is_per_share_sell_only_and_capped_per_order() -> None:
    profile = {**_profile("US"), "slippage_bps": "0"}

    small_sell = estimate_transaction_cost(
        side="sell",
        quantity=Decimal("1000"),
        reference_price=Decimal("20"),
        profile=profile,
    )
    large_sell = estimate_transaction_cost(
        side="sell",
        quantity=Decimal("100000"),
        reference_price=Decimal("20"),
        profile=profile,
    )
    buy = estimate_transaction_cost(
        side="buy",
        quantity=Decimal("100000"),
        reference_price=Decimal("20"),
        profile=profile,
    )

    assert _breakdown(small_sell)["us_finra_taf"] == Decimal("0.2000")
    assert _breakdown(large_sell)["us_finra_taf"] == Decimal("9.7900")
    assert "us_finra_taf" not in _breakdown(buy)


def test_v2_commission_supports_per_unit_minimum_maximum_and_rounding() -> None:
    profile = {
        **_profile("US"),
        "commission_bps": "0",
        "commission_per_unit": "0.005",
        "min_commission": "1",
        "max_commission": "8",
        "slippage_bps": "0",
        "fee_components": [],
    }

    minimum = estimate_transaction_cost(
        side="buy",
        quantity=Decimal("100"),
        reference_price=Decimal("10"),
        profile=profile,
    )
    maximum = estimate_transaction_cost(
        side="buy",
        quantity=Decimal("10000"),
        reference_price=Decimal("10"),
        profile=profile,
    )

    assert minimum.commission == Decimal("1.0000")
    assert maximum.commission == Decimal("8.0000")
