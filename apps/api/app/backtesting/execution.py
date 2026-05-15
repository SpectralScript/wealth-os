from decimal import ROUND_DOWN, Decimal

MONEY_QUANT = Decimal("0.0001")


def to_decimal(value: object, default: str = "0") -> Decimal:
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT)


def calculate_fee(gross_amount: Decimal, fee_model: dict[str, object]) -> Decimal:
    commission_bps = to_decimal(fee_model.get("commission_bps"), "0")
    min_fee = to_decimal(fee_model.get("min_fee"), "0")
    fee = gross_amount * commission_bps / Decimal("10000")
    return quantize_money(max(fee, min_fee))


def apply_slippage(price: Decimal, direction: str, slippage_model: dict[str, object]) -> Decimal:
    slippage_bps = to_decimal(slippage_model.get("slippage_bps"), "0")
    ratio = slippage_bps / Decimal("10000")
    if direction == "buy":
        return quantize_money(price * (Decimal("1") + ratio))
    if direction == "sell":
        return quantize_money(price * (Decimal("1") - ratio))
    return quantize_money(price)


def calculate_slippage(gross_amount: Decimal, slippage_model: dict[str, object]) -> Decimal:
    slippage_bps = to_decimal(slippage_model.get("slippage_bps"), "0")
    return quantize_money(gross_amount * slippage_bps / Decimal("10000"))


def quantity_for_cash(
    cash: Decimal,
    price: Decimal,
    lot_size: int,
    fee_model: dict[str, object],
    slippage_model: dict[str, object] | None = None,
) -> int:
    slippage_model = slippage_model or {}
    if lot_size <= 0 or price <= 0 or cash <= 0:
        return 0

    max_quantity = int((cash / price).to_integral_value(rounding=ROUND_DOWN))
    quantity = max_quantity - (max_quantity % lot_size)
    while quantity >= lot_size:
        gross_amount = quantize_money(price * quantity)
        fee = calculate_fee(gross_amount, fee_model)
        slippage = calculate_slippage(gross_amount, slippage_model)
        if gross_amount + fee + slippage <= cash:
            return quantity
        quantity -= lot_size
    return 0
