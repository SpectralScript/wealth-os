from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

MONEY_QUANT = Decimal("0.0001")
PRICE_QUANT = Decimal("0.0001")
ZERO = Decimal("0")
BPS_DENOMINATOR = Decimal("10000")
LEGACY_TRANSACTION_COST_MODEL_VERSION = "transaction-cost-v1"
TRANSACTION_COST_MODEL_VERSION = "transaction-cost-v2"


def _component(
    code: str,
    name: str,
    *,
    sides: tuple[str, ...],
    basis: str,
    rate: str,
    rounding_increment: str = "0.01",
    rounding_mode: str = "half_up",
    maximum: str = "0",
) -> dict[str, object]:
    return {
        "code": code,
        "name": name,
        "category": "tax",
        "sides": list(sides),
        "basis": basis,
        "rate": rate,
        "minimum": "0",
        "maximum": maximum,
        "rounding_increment": rounding_increment,
        "rounding_mode": rounding_mode,
    }


DEFAULT_TRANSACTION_COSTS: list[dict[str, object]] = [
    {
        "market": "CN",
        "model_version": TRANSACTION_COST_MODEL_VERSION,
        "currency": "CNY",
        "commission_bps": "2.5",
        "min_commission": "5",
        "commission_per_unit": "0",
        "max_commission": "0",
        "commission_rounding_increment": "0.01",
        "buy_tax_bps": "0.1",
        "sell_tax_bps": "5.1",
        "slippage_bps": "5",
        "effective_from": "2023-08-28",
        "source_as_of": "2026-07-19",
        "source_urls": [
            "https://one.sse.com.cn/onething/gptz/",
            "https://www.sse.com.cn/services/tradingservice/charge/ssecharge/",
        ],
        "fee_components": [
            _component(
                "cn_transfer_fee",
                "证券过户费",
                sides=("buy", "sell"),
                basis="notional",
                rate="0.1",
            ),
            _component(
                "cn_stamp_duty",
                "证券交易印花税",
                sides=("sell",),
                basis="notional",
                rate="5",
            ),
        ],
    },
    {
        "market": "HK",
        "model_version": TRANSACTION_COST_MODEL_VERSION,
        "currency": "HKD",
        "commission_bps": "3",
        "min_commission": "0",
        "commission_per_unit": "0",
        "max_commission": "0",
        "commission_rounding_increment": "0.01",
        "buy_tax_bps": "11.27",
        "sell_tax_bps": "11.27",
        "slippage_bps": "8",
        "effective_from": "2023-11-17",
        "source_as_of": "2026-07-19",
        "source_urls": [
            "https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/"
            "Securities-%28Hong-Kong%29/Trading/Transaction?sc_lang=en",
            "https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/"
            "Securities-%28Hong-Kong%29/Clearing-and-Settlement/Operational?sc_lang=en",
        ],
        "fee_components": [
            _component(
                "hk_stamp_duty",
                "股票印花税",
                sides=("buy", "sell"),
                basis="notional",
                rate="10",
                rounding_increment="1",
                rounding_mode="ceiling",
            ),
            _component(
                "hk_sfc_levy",
                "证监会交易征费",
                sides=("buy", "sell"),
                basis="notional",
                rate="0.27",
            ),
            _component(
                "hk_afrc_levy",
                "财汇局交易征费",
                sides=("buy", "sell"),
                basis="notional",
                rate="0.015",
            ),
            _component(
                "hk_trading_fee",
                "交易费",
                sides=("buy", "sell"),
                basis="notional",
                rate="0.565",
            ),
            _component(
                "hk_settlement_fee",
                "股份交收费",
                sides=("buy", "sell"),
                basis="notional",
                rate="0.42",
            ),
        ],
    },
    {
        "market": "US",
        "model_version": TRANSACTION_COST_MODEL_VERSION,
        "currency": "USD",
        "commission_bps": "0",
        "min_commission": "0",
        "commission_per_unit": "0",
        "max_commission": "0",
        "commission_rounding_increment": "0.01",
        "buy_tax_bps": "0",
        "sell_tax_bps": "0.206",
        "slippage_bps": "5",
        "effective_from": "2026-04-04",
        "source_as_of": "2026-07-19",
        "source_urls": [
            "https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2",
            "https://www.finra.org/rules-guidance/rule-filings/"
            "sr-finra-2024-019/fee-adjustment-schedule",
        ],
        "fee_components": [
            _component(
                "us_sec_section_31",
                "SEC Section 31 规费",
                sides=("sell",),
                basis="notional",
                rate="0.206",
            ),
            _component(
                "us_finra_taf",
                "FINRA 交易活动费",
                sides=("sell",),
                basis="quantity",
                rate="0.000195",
                maximum="9.79",
            ),
        ],
    },
]


@dataclass(frozen=True)
class TransactionCostEstimate:
    execution_price: Decimal
    commission: Decimal
    tax: Decimal
    fee: Decimal
    slippage: Decimal
    net_cash_effect: Decimal
    fee_breakdown: tuple[dict[str, object], ...] = ()


def estimate_transaction_cost(
    *,
    side: str,
    quantity: Decimal,
    reference_price: Decimal,
    profile: dict[str, object] | None,
) -> TransactionCostEstimate:
    if side not in {"buy", "sell"} or quantity <= ZERO or reference_price <= ZERO:
        return TransactionCostEstimate(
            execution_price=reference_price.quantize(
                PRICE_QUANT,
                rounding=ROUND_HALF_UP,
            ),
            commission=ZERO.quantize(MONEY_QUANT),
            tax=ZERO.quantize(MONEY_QUANT),
            fee=ZERO.quantize(MONEY_QUANT),
            slippage=ZERO.quantize(MONEY_QUANT),
            net_cash_effect=ZERO.quantize(MONEY_QUANT),
        )
    profile = profile or {}
    commission_bps = _decimal(profile.get("commission_bps"))
    minimum_commission = _decimal(profile.get("min_commission"))
    slippage_bps = _decimal(profile.get("slippage_bps"))
    reference_amount = quantity * reference_price
    direction = Decimal("1") if side == "buy" else Decimal("-1")
    execution_price = (
        reference_price * (Decimal("1") + direction * slippage_bps / BPS_DENOMINATOR)
    ).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
    gross_amount = quantity * execution_price

    if transaction_cost_model_version(profile) == LEGACY_TRANSACTION_COST_MODEL_VERSION:
        return _estimate_legacy_cost(
            side=side,
            quantity=quantity,
            reference_amount=reference_amount,
            execution_price=execution_price,
            gross_amount=gross_amount,
            profile=profile,
        )

    commission = _calculate_commission(
        quantity=quantity,
        gross_amount=gross_amount,
        commission_bps=commission_bps,
        minimum_commission=minimum_commission,
        profile=profile,
    )
    breakdown: list[dict[str, object]] = [
        {
            "code": "broker_commission",
            "name": "券商佣金",
            "category": "commission",
            "basis": "notional_and_quantity",
            "amount": str(commission),
        }
    ]
    tax = ZERO
    components = profile.get("fee_components", [])
    if isinstance(components, Sequence) and not isinstance(components, (str, bytes)):
        for raw_component in components:
            if not isinstance(raw_component, Mapping):
                continue
            sides = raw_component.get("sides", [])
            if not isinstance(sides, Sequence) or side not in sides:
                continue
            amount = _calculate_component_fee(
                quantity=quantity,
                gross_amount=gross_amount,
                component=raw_component,
            )
            category = str(raw_component.get("category", "tax"))
            if category == "commission":
                commission += amount
            else:
                tax += amount
            breakdown.append(
                {
                    "code": str(raw_component.get("code", "other_fee")),
                    "name": str(raw_component.get("name", "其他费用")),
                    "category": category,
                    "basis": str(raw_component.get("basis", "notional")),
                    "amount": str(amount),
                }
            )
    commission = commission.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    tax = tax.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    fee = (commission + tax).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    slippage = abs(gross_amount - reference_amount).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    net_cash_effect = (-(gross_amount + fee) if side == "buy" else gross_amount - fee).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    return TransactionCostEstimate(
        execution_price=execution_price,
        commission=commission,
        tax=tax,
        fee=fee,
        slippage=slippage,
        net_cash_effect=net_cash_effect,
        fee_breakdown=tuple(breakdown),
    )


def transaction_cost_model_version(profile: Mapping[str, object] | None) -> str:
    if profile and profile.get("model_version") == TRANSACTION_COST_MODEL_VERSION:
        return TRANSACTION_COST_MODEL_VERSION
    return LEGACY_TRANSACTION_COST_MODEL_VERSION


def transaction_cost_profile_by_market(
    transaction_costs: Sequence[Mapping[str, object]],
) -> dict[str, dict[str, object]]:
    return {
        str(profile.get("market", "")).upper(): dict(profile)
        for profile in transaction_costs
        if profile.get("market")
    }


def _estimate_legacy_cost(
    *,
    side: str,
    quantity: Decimal,
    reference_amount: Decimal,
    execution_price: Decimal,
    gross_amount: Decimal,
    profile: Mapping[str, object],
) -> TransactionCostEstimate:
    commission = max(
        gross_amount * _decimal(profile.get("commission_bps")) / BPS_DENOMINATOR,
        _decimal(profile.get("min_commission")),
    ).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    tax = (gross_amount * _decimal(profile.get(f"{side}_tax_bps")) / BPS_DENOMINATOR).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    fee = (commission + tax).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    slippage = abs(gross_amount - reference_amount).quantize(
        MONEY_QUANT,
        rounding=ROUND_HALF_UP,
    )
    net_cash_effect = (-(gross_amount + fee) if side == "buy" else gross_amount - fee).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )
    return TransactionCostEstimate(
        execution_price=execution_price,
        commission=commission,
        tax=tax,
        fee=fee,
        slippage=slippage,
        net_cash_effect=net_cash_effect,
        fee_breakdown=(
            {
                "code": "broker_commission",
                "name": "券商佣金",
                "category": "commission",
                "basis": "notional",
                "amount": str(commission),
            },
            {
                "code": "legacy_combined_tax",
                "name": "合并税费",
                "category": "tax",
                "basis": "notional",
                "amount": str(tax),
            },
        ),
    )


def _calculate_commission(
    *,
    quantity: Decimal,
    gross_amount: Decimal,
    commission_bps: Decimal,
    minimum_commission: Decimal,
    profile: Mapping[str, object],
) -> Decimal:
    commission = gross_amount * commission_bps / BPS_DENOMINATOR + quantity * _decimal(
        profile.get("commission_per_unit")
    )
    commission = max(commission, minimum_commission)
    maximum = _decimal(profile.get("max_commission"))
    if maximum > ZERO:
        commission = min(commission, maximum)
    return _round_fee(
        commission,
        increment=_decimal(profile.get("commission_rounding_increment")) or MONEY_QUANT,
        mode=str(profile.get("commission_rounding_mode", "half_up")),
    )


def _calculate_component_fee(
    *,
    quantity: Decimal,
    gross_amount: Decimal,
    component: Mapping[str, object],
) -> Decimal:
    basis = str(component.get("basis", "notional"))
    rate = _decimal(component.get("rate"))
    raw_amount = quantity * rate if basis == "quantity" else gross_amount * rate / BPS_DENOMINATOR
    minimum = _decimal(component.get("minimum"))
    maximum = _decimal(component.get("maximum"))
    amount = max(raw_amount, minimum)
    if maximum > ZERO:
        amount = min(amount, maximum)
    return _round_fee(
        amount,
        increment=_decimal(component.get("rounding_increment")) or MONEY_QUANT,
        mode=str(component.get("rounding_mode", "half_up")),
    )


def _round_fee(value: Decimal, *, increment: Decimal, mode: str) -> Decimal:
    rounding = ROUND_CEILING if mode == "ceiling" else ROUND_HALF_UP
    units = (value / increment).quantize(Decimal("1"), rounding=rounding)
    return (units * increment).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _decimal(value: object) -> Decimal:
    if value is None:
        return ZERO
    return Decimal(str(value))
