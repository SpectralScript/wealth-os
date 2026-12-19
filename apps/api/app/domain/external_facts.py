"""离线账单复核和已确认账本记录的契约。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints, ValidationInfo, model_validator

from app.domain.portfolio_opening import Amount, Memo, OpeningFields, PositiveQuantity, Quantity

FactStatus = Literal["review", "blocked", "confirmed", "reversed"]
FactSource = Literal["statement", "manual"]
Reason = Memo
PAGE_SIZE = 20
MAX_STATEMENT_ROWS = 250


class StatementUpload(OpeningFields):
    portfolio_id: str
    account_id: str
    source_file_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
    ]
    csv_content: Annotated[str, Field(min_length=1, max_length=200_000)]


ManualPositiveAmount = Annotated[Decimal, Field(gt=0, le=10**12, decimal_places=4)]
ManualText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ManualEntry(OpeningFields):
    external_id: ManualText


class ManualSecurityEntry(ManualEntry):
    market: ManualText
    symbol: ManualText


class ManualTrade(ManualSecurityEntry):
    kind: Literal["trade"]
    side: Literal["buy", "sell"]
    traded_at: AwareDatetime
    quantity: PositiveQuantity
    price: Annotated[Decimal, Field(gt=0, le=10**10, decimal_places=4)]
    commission: Amount = Decimal(0)
    tax: Amount = Decimal(0)
    transfer_fee: Amount = Field(default=Decimal(0), exclude_if=lambda value: value == 0)
    other_fee: Amount = Decimal(0)
    available_quantity: Quantity | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description="境内股票及国债 ETF 可省略，由账本按成交批次计算可卖数量。",
    )
    financing_amount: Amount | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description="买入仅限零或整笔成交本金，卖出为归还本金。单位为账户货币。",
    )


class ManualDividend(ManualSecurityEntry):
    kind: Literal["dividend"]
    gross_cash_amount: ManualPositiveAmount
    tax: Amount = Decimal(0)
    entitlement_id: ManualText | None = None
    share_quantity_delta: (
        Annotated[int, Field(gt=0, le=10**8, exclude_if=lambda v: v is None)] | None
    ) = None

    @model_validator(mode="after")
    def require_entitlement(self) -> "ManualDividend":
        if self.share_quantity_delta and not self.entitlement_id:
            raise ValueError("送转到账须指定已匹配的账户权益。")
        return self


class ManualCashFlow(ManualEntry):
    kind: Literal["cash_flow"]
    cash_flow_type: Literal["deposit", "withdrawal"]
    occurred_at: AwareDatetime
    amount: ManualPositiveAmount


class ManualBalances(OpeningFields):
    cash_balance: Amount
    available_cash: Amount


class FinancingContract(OpeningFields):
    contract_id: ManualText
    symbol: Annotated[str, Field(pattern=r"^[0-9]{6}([.](SH|SZ|BJ))?$")]
    opened: date
    maturity: date
    principal: ManualPositiveAmount
    status: Literal["active", "pending", "extended", "rejected"]


class BrokerCheck(OpeningFields):
    contracts: list[FinancingContract] | None = Field(default=None, max_length=250)
    unpaid_interest: Amount | None = None
    baseline: str | None
    debt: Amount
    credit: Amount
    financing_limit: Amount | None = None
    borrowed: Amount = Decimal(0)
    repaid: Amount = Decimal(0)
    interest_paid: Amount = Decimal(0)
    cash_adjustment: Decimal = Field(
        default=Decimal(0), ge=-(10**12), le=10**12, decimal_places=4, exclude_if=lambda v: not v
    )
    adjustment_reason: Memo | None = Field(default=None, exclude_if=lambda v: v is None)

    sellable: Annotated[
        dict[ManualText, Annotated[int, Field(ge=0, le=10**8)]], Field(max_length=250)
    ]

    @model_validator(mode="after")
    def check_adjustment(self) -> "BrokerCheck":
        if bool(self.cash_adjustment) != bool(self.adjustment_reason):
            raise ValueError("现金对账差额与原因须一并填写")
        return self


class ManualFactBatch(ManualBalances):
    replaces_trade: ManualText | None = Field(default=None, exclude_if=lambda value: value is None)
    broker: BrokerCheck | None = None
    portfolio_id: str
    account_id: str
    record_date: date
    entries: Annotated[
        list[Annotated[ManualTrade | ManualDividend | ManualCashFlow, Field(discriminator="kind")]],
        Field(max_length=MAX_STATEMENT_ROWS),
    ]

    @model_validator(mode="after")
    def require_activity(self, info: ValidationInfo) -> "ManualFactBatch":
        if self.replaces_trade and (
            not self.broker
            or len(self.entries) != 1
            or not isinstance(self.entries[0], ManualTrade)
        ):
            raise ValueError("更正须逐笔提交并核对当前券商账户")
        if not self.entries and self.broker is None:
            raise ValueError("请填写逐笔流水或券商对账数据")
        trades = [e for e in self.entries if isinstance(e, ManualTrade)]
        if info.context and info.context.get("archived_source"):
            return self
        if any(t.available_quantity is None and t.market.upper() != "CN" for t in trades):
            raise ValueError("境外交易请填写券商可卖数量")
        if self.broker:
            check = self.broker
            if check.contracts is not None:
                if len({v.contract_id for v in check.contracts}) != len(check.contracts):
                    raise ValueError("同批融资合约编号不得重复")
                # 补录成交或出入金时，随附合约属于当前核对日，应用层再核实原合约和账本日期。
                append = bool(self.entries) and all(
                    isinstance(e, (ManualCashFlow, ManualTrade)) for e in self.entries
                )
                if any(
                    (not append and v.opened > self.record_date) or v.maturity <= v.opened
                    for v in check.contracts
                ):
                    raise ValueError("融资买入日不能晚于记账日，到期日须晚于买入日")
                if (
                    sum(v.principal for v in check.contracts)
                    + (check.unpaid_interest or Decimal(0))
                    != check.debt
                ):
                    raise ValueError("未清本金与未付利息之和必须等于券商总负债")
            elif check.unpaid_interest is not None:
                raise ValueError("填写未付利息时请同时提供未清合约")
        if any(t.financing_amount is not None for t in trades) or (
            trades and self.broker and self.broker.borrowed
        ):
            if not self.broker or any(t.financing_amount is None for t in trades):
                raise ValueError("请逐笔选择资金方式并提供券商对账信息")
            borrowed = repaid = Decimal(0)
            for trade in trades:
                amount = trade.financing_amount or Decimal(0)
                gross = trade.quantity * trade.price
                fees = trade.commission + trade.tax + trade.transfer_fee + trade.other_fee
                if trade.side == "buy":
                    if amount not in (0, gross):
                        raise ValueError("每笔买入只能全额现金或全额融资，费用另计")
                    borrowed += amount
                else:
                    if amount > max(Decimal(0), gross - fees):
                        raise ValueError("卖券还本不能超过该笔卖出净收入")
                    repaid += amount
            if borrowed != self.broker.borrowed or repaid != self.broker.repaid:
                raise ValueError("逐笔借还本金与对账合计不符")
        return self


class FactReviewVersion(OpeningFields):
    expected_version: Annotated[int, Field(ge=0)]


class FactDecision(FactReviewVersion):
    reason: Reason
    acknowledge_differences: bool = False


class FactFinding(OpeningFields):
    code: str
    severity: Literal["blocking", "warning"]
    row_number: int | None = None
    message: str


class FactRow(OpeningFields):
    row_number: int
    record_type: str
    record_date: date
    source_row_hash: str
    normalized_data: dict[str, object]


class LedgerPosition(OpeningFields):
    instrument_id: str
    market: str
    symbol: str
    quantity: Decimal
    available_quantity: Decimal
    average_cost: Decimal
    last_price: Decimal
    market_value: Decimal
    industry: str | None = None


class LedgerLot(OpeningFields):
    id: str
    instrument_id: str
    opened_at: datetime
    created_at: datetime
    original_quantity: Decimal
    original_cost_basis: Decimal
    remaining_quantity: Decimal
    remaining_cost_basis: Decimal


class LedgerImage(OpeningFields):
    cash_balance: Decimal
    available_cash: Decimal
    positions: list[LedgerPosition]
    lots: list[LedgerLot]


class FactPostingRead(OpeningFields):
    id: str
    action: Literal["confirm", "reverse"]
    recorded_at: datetime
    reason: Reason
    reverses_id: str | None
    currency: str
    cash_delta: Decimal
    available_cash_delta: Decimal
    allocations: list[dict[str, object]]


class FactImportRead(OpeningFields):
    id: str
    portfolio_id: str
    account_id: str
    currency: str
    source_file_name: str
    source_kind: FactSource = "statement"
    source_sha256: str
    status: FactStatus
    review_version: int
    period_start: date | None
    period_end: date | None
    created_at: datetime
    row_count: int
    blocking_count: int
    warning_count: int


class FactImportDetail(FactImportRead):
    baseline_id: str | None
    baseline_kind: Literal["opening", "external"] | None
    findings: list[FactFinding]
    rows: list[FactRow]
    postings: list[FactPostingRead]
    manual_balances: ManualBalances | None = None


class FactImportPage(OpeningFields):
    items: list[FactImportRead]
    next_cursor: str | None
