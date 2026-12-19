"""真实账户的期初余额和已知成本批次契约。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Currency = Literal["CNY", "HKD", "USD"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Memo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Amount = Annotated[Decimal, Field(ge=0, le=10**12, decimal_places=4)]
Quantity = Annotated[Decimal, Field(ge=0, le=10**8, decimal_places=4)]
PositiveQuantity = Annotated[Decimal, Field(gt=0, le=10**8, decimal_places=4)]
MONEY_STEP = Decimal("0.0001")
UNIT_COST_STEP = Decimal("0.00000001")


class OpeningFields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ExternalAccountCreate(OpeningFields):
    name: Name
    currency: Currency


class ExternalPortfolioCreate(OpeningFields):
    name: Name
    base_currency: Currency
    account: ExternalAccountCreate


class OpeningLot(OpeningFields):
    opened_on: date
    quantity: PositiveQuantity
    cost_basis: Amount

    def validate_unit_cost(self) -> None:
        if self.cost_basis / self.quantity > 10**12:
            raise ValueError("批次单位成本超出账本支持范围。")


class OpeningHolding(OpeningFields):
    market: Annotated[
        str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=16)
    ]
    symbol: Annotated[
        str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=40)
    ]
    quantity: PositiveQuantity
    available_quantity: Quantity
    reference_price: Annotated[Decimal, Field(gt=0, le=10**10, decimal_places=4)]
    lots: Annotated[list[OpeningLot], Field(min_length=1, max_length=20)]

    def validate_quantities(self) -> None:
        if self.available_quantity > self.quantity:
            raise ValueError("可用数量不能超过持仓数量。")
        if sum(lot.quantity for lot in self.lots) != self.quantity:
            raise ValueError("成本批次数量合计必须等于持仓数量。")


class OpeningFactCreate(OpeningFields):
    expected_version: Annotated[int, Field(ge=0)]
    effective_on: date
    cash_balance: Amount
    available_cash: Amount
    source_reference: Name
    reason: Memo
    holdings: Annotated[list[OpeningHolding], Field(max_length=100)]

    def validate_statement(self) -> None:
        if self.available_cash > self.cash_balance:
            raise ValueError("可用现金不能超过现金余额。")
        if any(lot.opened_on > self.effective_on for item in self.holdings for lot in item.lots):
            raise ValueError("成本批次的取得日期不能晚于期初日期。")
        for item in self.holdings:
            item.validate_quantities()
            for lot in item.lots:
                lot.validate_unit_cost()


class OpeningHoldingRead(OpeningHolding):
    instrument_id: str
    instrument_name: str


class OpeningFactRead(OpeningFields):
    id: str
    account_id: str
    version: int
    previous_id: str | None
    currency: str
    effective_on: date
    recorded_at: datetime
    cash_balance: Decimal
    available_cash: Decimal
    source_reference: str
    reason: str
    holdings: list[OpeningHoldingRead]


class OpeningHistory(OpeningFields):
    items: list[OpeningFactRead]
    next_before: int | None
